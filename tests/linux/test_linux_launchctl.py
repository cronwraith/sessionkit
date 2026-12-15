"""linux/bin/launchctl: the launchd stand-in, client and supervisor.

Each test gets a scratch home folder and its own supervisor, started by the
client as an installer would start it, and stopped when the test ends. What
the stand-in prints is read back with the parsers that read the real
launchctl: the kit's own (`sessionkit.launchd`) and sessionvoice's.
"""

from __future__ import annotations

import os
import plistlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest
from conftest import LINUX, linux_only, run_python

from sessionkit import launchd as kit_launchd

pytestmark = linux_only

LAUNCHCTL = LINUX / "bin" / "launchctl"
UID = os.getuid()


class Box:
    """A scratch home folder with the stand-in pointed at it."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.agents = home / "Library" / "LaunchAgents"
        self.agents.mkdir(parents=True)
        self.env = {
            "HOME": str(home),
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "LANG": "C.UTF-8",
            # What a job must never be handed: the caller's own session.
            "CLAUDE_CODE_SESSION_ID": "the-callers-session",
        }

    def lc(self, *args: str, env: dict | None = None,
           timeout: float = 90) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(LAUNCHCTL), *args],
            capture_output=True, text=True, timeout=timeout, check=False,
            env={**self.env, **(env or {})}, cwd=str(self.home),
        )

    def plist(self, label: str, argv: list, folder: Path | None = None, **keys) -> Path:
        path = (folder or self.agents) / f"{label}.plist"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            plistlib.dump({"Label": label, "ProgramArguments": argv, **keys}, f)
        return path

    def sh(self, label: str, script: str, **keys) -> Path:
        return self.plist(label, ["/bin/sh", "-c", script], **keys)

    def bootstrap(self, path: Path) -> subprocess.CompletedProcess:
        return self.lc("bootstrap", f"gui/{UID}", str(path))

    def target(self, label: str) -> str:
        return f"gui/{UID}/{label}"

    def printed(self, label: str) -> kit_launchd.Printed:
        run = self.lc("print", self.target(label))
        assert run.returncode == 0, run.stderr
        return kit_launchd.parse_print(run.stdout)

    def listed(self) -> dict:
        run = self.lc("list")
        assert run.returncode == 0, run.stderr
        return kit_launchd.parse_list(run.stdout)


def until(test, seconds: float = 15.0, every: float = 0.05):
    """Call TEST until it gives something true; that value, or fail."""
    deadline = time.monotonic() + seconds
    while True:
        value = test()
        if value:
            return value
        if time.monotonic() >= deadline:
            pytest.fail(f"still not true after {seconds}s")
        time.sleep(every)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # A zombie still answers a signal 0; it is not running.
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


@pytest.fixture
def box():
    # Under /tmp, not pytest's long tmp_path: a unix socket's path holds 107 bytes.
    home = Path(tempfile.mkdtemp(prefix="sk-lc-", dir="/tmp"))
    made = Box(home)
    try:
        yield made
    finally:
        made.lc("supervisor", "stop")
        shutil.rmtree(home, ignore_errors=True)


# --- with no supervisor ---------------------------------------------------------------


def test_asking_starts_nothing(box):
    """list, print and bootout only ask: with no supervisor they answer as
    launchctl answers for a job that is not loaded, and start none."""
    listed = box.lc("list")
    assert (listed.returncode, listed.stdout) == (0, "PID\tStatus\tLabel\n")
    printed = box.lc("print", box.target("dev.sessionkit.none"))
    assert printed.returncode == 113
    assert "Could not find service" in printed.stderr
    out = box.lc("bootout", box.target("dev.sessionkit.none"))
    assert out.returncode == 3
    assert "Boot-out failed: 3: No such process" in out.stderr
    status = box.lc("supervisor", "status")
    assert (status.returncode, status.stdout.strip()) == (1, "supervisor: not running")
    assert box.lc("supervisor", "stop").returncode == 0


@pytest.mark.parametrize("verb", ["load", "unload", "enable", "disable", "start", "setenv"])
def test_other_verbs_are_refused(box, verb):
    """A verb the family does not use is not guessed at."""
    run = box.lc(verb, "x")
    assert run.returncode == 64
    assert "Unrecognized subcommand" in run.stderr


def test_bad_arguments_are_usage_errors(box):
    assert box.lc().returncode == 64
    assert box.lc("bootstrap", f"gui/{UID}").returncode == 64
    assert box.lc("kickstart", "-z", box.target("a")).returncode == 64
    assert box.lc("supervisor", "dance").returncode == 64
    assert box.lc("help").returncode == 0


# --- loading, and what the parsers read -------------------------------------------------


def test_bootstrap_starts_a_job_the_kit_can_read(box):
    path = box.sh("dev.sessionkit.test.a", "exec sleep 300", RunAtLoad=True)
    run = box.bootstrap(path)
    assert run.returncode == 0, run.stderr
    row = until(lambda: box.listed().get("dev.sessionkit.test.a"))
    assert row.pid and alive(row.pid)
    printed = box.printed("dev.sessionkit.test.a")
    assert printed.state == "running"
    assert printed.pid == row.pid
    assert printed.runs == 1
    assert printed.never_exited is True
    assert printed.exit_code is None and printed.signal is None
    status = box.lc("supervisor", "status")
    assert status.returncode == 0
    assert "1 job(s) loaded, 1 running" in status.stdout


def test_print_lists_the_environment_as_sessionvoice_reads_it(box, patched):
    """`ears services install` tells its own job from a hand one by a marker
    in the environment `launchctl print` lists; `list` gives it the pid."""
    label = "dev.sessionkit.voice.ears-test"
    path = box.sh(label, "exec sleep 300", RunAtLoad=True,
                  EnvironmentVariables={"SESSIONKIT_INSTALLED_BY": "ears services install"})
    assert box.bootstrap(path).returncode == 0
    code = (
        "import sys\n"
        "from ears import services as s\n"
        "s._launchctl = lambda *a: __import__('subprocess').run("
        "[sys.executable, sys.argv[1], *a], capture_output=True, text=True)\n"
        "label = sys.argv[2]\n"
        "listed = s._listed(s._launchctl('list').stdout.splitlines())\n"
        "print(s._job_ours(int(sys.argv[3]), label), s._job_ours(int(sys.argv[3]), 'dev.none'),"
        " listed[label].isdigit(), s._loaded(int(sys.argv[3]), label))\n"
    )
    run = run_python(patched["sessionvoice"], code, str(LAUNCHCTL), label, str(UID), env=box.env)
    assert run.returncode == 0, run.stderr
    assert run.stdout.split() == ["True", "None", "True", "True"]


def test_a_job_gets_its_plists_environment_not_the_callers(box):
    out = box.home / "env.txt"
    (box.home / ".config" / "sessionkit-linux").mkdir(parents=True)
    (box.home / ".config" / "sessionkit-linux" / "environment").write_text(
        "# every job gets these\nFROM_THE_FILE=yes\nexport QUOTED='two words'\nnot a line\n"
    )
    path = box.sh("dev.sessionkit.test.env", f"env > {out}.tmp && mv {out}.tmp {out}",
                  RunAtLoad=True, EnvironmentVariables={"FROM_THE_PLIST": "1", "LANG": "xx"})
    assert box.bootstrap(path).returncode == 0
    until(out.exists)
    env = dict(line.split("=", 1) for line in out.read_text().splitlines() if "=" in line)
    assert "CLAUDE_CODE_SESSION_ID" not in env
    assert env["HOME"] == str(box.home)
    assert env["FROM_THE_PLIST"] == "1"
    assert env["LANG"] == "xx"                      # the plist wins over the base
    assert env["FROM_THE_FILE"] == "yes"
    assert env["QUOTED"] == "two words"
    assert env["XPC_SERVICE_NAME"] == "dev.sessionkit.test.env"
    assert env["PATH"].split(":")[0] == str(box.home / ".local" / "bin")
    # The family finds the stand-in again from inside a job.
    assert env["SESSIONKIT_LAUNCHCTL"] == str(LAUNCHCTL)
    assert env["SESSIONMAIL_LAUNCHCTL"] == str(LAUNCHCTL)


def test_output_goes_where_the_plist_says(box):
    out, err = box.home / "logs" / "out.log", box.home / "logs" / "err.log"
    path = box.sh("dev.sessionkit.test.out", "pwd; echo oops >&2", RunAtLoad=True,
                  StandardOutPath=str(out), StandardErrorPath=str(err),
                  WorkingDirectory=str(box.home))
    assert box.bootstrap(path).returncode == 0
    until(lambda: err.exists() and err.read_text() == "oops\n")
    assert out.read_text() == f"{box.home}\n"


def test_not_run_at_load_waits_for_a_kickstart(box):
    path = box.sh("dev.sessionkit.test.idle", "exec sleep 300")
    assert box.bootstrap(path).returncode == 0
    row = box.listed()["dev.sessionkit.test.idle"]
    assert row.pid is None
    assert box.printed("dev.sessionkit.test.idle").state == "not running"
    run = box.lc("kickstart", "-p", box.target("dev.sessionkit.test.idle"))
    assert run.returncode == 0, run.stderr
    first = int(run.stdout.strip().rsplit(" ", 1)[1])
    assert alive(first)
    # A plain kickstart of a running job leaves it alone.
    assert box.lc("kickstart", box.target("dev.sessionkit.test.idle")).returncode == 0
    assert box.printed("dev.sessionkit.test.idle").pid == first
    # -k stops it first: a new process.
    run = box.lc("kickstart", "-k", "-p", box.target("dev.sessionkit.test.idle"))
    assert run.returncode == 0, run.stderr
    second = int(run.stdout.strip().rsplit(" ", 1)[1])
    assert second != first
    assert not alive(first) and alive(second)
    assert box.printed("dev.sessionkit.test.idle").runs == 2


def test_kickstart_of_an_unknown_label(box):
    box.bootstrap(box.sh("dev.sessionkit.test.b", "exec sleep 300"))
    run = box.lc("kickstart", "-k", box.target("dev.sessionkit.test.unknown"))
    assert run.returncode == 113
    assert "Could not find service" in run.stderr


def test_a_bad_plist_is_refused_and_nothing_is_loaded(box):
    bad = box.agents / "bad.plist"
    bad.write_text("not a plist")
    run = box.bootstrap(bad)
    assert run.returncode == 5
    assert "Bootstrap failed: 5: Input/output error" in run.stderr
    assert box.bootstrap(box.agents / "missing.plist").returncode == 5
    assert box.listed() == {}


def test_bootstrap_again_is_a_reload_and_another_path_is_refused(box):
    """The supervisor loads every plist at its start, so an installer's
    bootstrap may find its job there already: the same file is not an error."""
    label = "dev.sessionkit.test.again"
    path = box.sh(label, "exec sleep 300", RunAtLoad=True)
    assert box.bootstrap(path).returncode == 0
    first = until(lambda: box.printed(label).pid)
    assert box.bootstrap(path).returncode == 0
    assert box.printed(label).pid == first          # unchanged: left alone
    box.sh(label, "exec sleep 301", RunAtLoad=True)
    assert box.bootstrap(path).returncode == 0      # changed: reloaded
    second = until(lambda: (p := box.printed(label).pid) and p != first and p)
    assert not alive(first) and alive(second)
    elsewhere = box.sh(label, "exec sleep 302", folder=box.home / "elsewhere", RunAtLoad=True)
    run = box.bootstrap(elsewhere)
    assert run.returncode == 5
    assert "already loaded" in run.stderr
    assert box.printed(label).pid == second


# --- keeping jobs alive -----------------------------------------------------------------


def test_keepalive_restarts_a_killed_job_after_the_throttle(box):
    label = "dev.sessionkit.test.keep"
    path = box.sh(label, "exec sleep 300", KeepAlive=True, ThrottleInterval=1)
    assert box.bootstrap(path).returncode == 0      # KeepAlive alone starts it
    first = until(lambda: box.printed(label).pid)
    killed_at = time.monotonic()
    os.kill(first, signal.SIGKILL)
    second = until(lambda: (p := box.printed(label).pid) and p != first and p)
    assert alive(second)
    printed = box.printed(label)
    assert printed.runs == 2
    assert (printed.signal, printed.signal_name) == (9, "Killed")
    assert box.listed()[label].status == -9
    # It ran well over a second, so the throttle was already spent.
    assert time.monotonic() - killed_at < 5


def test_a_job_that_fails_at_once_is_throttled(box):
    label = "dev.sessionkit.test.flap"
    count = box.home / "count"
    path = box.sh(label, f"echo x >> {count}; exit 7", KeepAlive=True, ThrottleInterval=2)
    assert box.bootstrap(path).returncode == 0
    until(count.exists)
    time.sleep(1.0)
    assert count.read_text().count("x") == 1        # not a spin: one start per 2 s
    printed = box.printed(label)
    assert printed.exit_code == 7
    assert printed.state == "spawn scheduled"
    until(lambda: count.read_text().count("x") >= 2, seconds=6)


def test_successful_exit_false_restarts_only_a_failure(box):
    done, failing = "dev.sessionkit.test.done", "dev.sessionkit.test.failing"
    count = box.home / "count"
    assert box.bootstrap(box.sh(done, "exit 0", RunAtLoad=True, ThrottleInterval=1,
                                KeepAlive={"SuccessfulExit": False})).returncode == 0
    assert box.bootstrap(box.sh(failing, f"echo x >> {count}; exit 3", RunAtLoad=True,
                                ThrottleInterval=1,
                                KeepAlive={"SuccessfulExit": False})).returncode == 0
    until(lambda: count.exists() and count.read_text().count("x") >= 2, seconds=8)
    printed = box.printed(done)
    assert (printed.state, printed.runs, printed.exit_code) == ("not running", 1, 0)
    assert box.printed(failing).exit_code == 3


def test_a_program_that_is_not_there(box):
    label = "dev.sessionkit.test.absent"
    path = box.plist(label, [str(box.home / "no-such-program")], RunAtLoad=True)
    assert box.bootstrap(path).returncode == 0
    printed = until(lambda: (p := box.printed(label)).exit_code is not None and p)
    assert (printed.state, printed.exit_code) == ("not running", 78)
    assert box.listed()[label].pid is None


# --- stopping ---------------------------------------------------------------------------


def test_bootout_returns_when_the_job_has_gone_with_its_children(box):
    label = "dev.sessionkit.test.out"
    child = box.home / "child.pid"
    path = box.sh(label, f"sleep 300 & echo $! > {child}; exec sleep 300", RunAtLoad=True)
    assert box.bootstrap(path).returncode == 0
    until(lambda: child.exists() and child.read_text().strip())
    main, other = box.printed(label).pid, int(child.read_text())
    assert alive(main) and alive(other)
    run = box.lc("bootout", box.target(label))
    assert run.returncode == 0, run.stderr
    assert not alive(main)                          # gone already, not "soon"
    until(lambda: not alive(other))                 # the rest of its group follows
    assert label not in box.listed()
    assert box.lc("print", box.target(label)).returncode == 113
    assert box.lc("bootout", box.target(label)).returncode == 3
    # settled's pattern: bootout, then bootstrap at once.
    assert box.bootstrap(path).returncode == 0
    assert until(lambda: box.printed(label).pid) != main


def test_bootout_by_plist_path(box):
    label = "dev.sessionkit.test.bypath"
    path = box.sh(label, "exec sleep 300", RunAtLoad=True)
    assert box.bootstrap(path).returncode == 0
    assert box.lc("bootout", f"gui/{UID}", str(path)).returncode == 0
    assert label not in box.listed()


def test_abandon_process_group_leaves_the_children(box):
    label = "dev.sessionkit.test.abandon"
    child = box.home / "child.pid"
    path = box.sh(label, f"sleep 300 & echo $! > {child}; exec sleep 300", RunAtLoad=True,
                  AbandonProcessGroup=True)
    assert box.bootstrap(path).returncode == 0
    until(lambda: child.exists() and child.read_text().strip())
    other = int(child.read_text())
    try:
        assert box.lc("bootout", box.target(label)).returncode == 0
        time.sleep(0.5)
        assert alive(other)
    finally:
        os.kill(other, signal.SIGKILL)


def test_a_job_that_ignores_sigterm_is_killed_at_its_exit_timeout(box):
    label = "dev.sessionkit.test.stubborn"
    ready = box.home / "ready"
    path = box.sh(label, f"trap '' TERM; touch {ready}; while :; do sleep 1; done",
                  RunAtLoad=True, ExitTimeOut=1)
    assert box.bootstrap(path).returncode == 0
    until(ready.exists)
    pid = box.printed(label).pid
    started = time.monotonic()
    assert box.lc("bootout", box.target(label)).returncode == 0
    assert not alive(pid)
    assert 0.8 < time.monotonic() - started < 6


# --- the supervisor itself --------------------------------------------------------------


def test_a_new_supervisor_loads_the_agents_folder(box):
    """launchd loads ~/Library/LaunchAgents at login. A supervisor does the
    same at its start, so jobs come back after a restart with no state file."""
    kept, off = "dev.sessionkit.test.kept", "dev.sessionkit.test.off"
    box.sh(kept, "exec sleep 300", RunAtLoad=True)
    box.sh(off, "exec sleep 300", RunAtLoad=True, Disabled=True)
    (box.agents / "junk.plist").write_text("junk")
    run = box.lc("supervisor", "start")
    assert run.returncode == 0, run.stderr
    first = until(lambda: box.printed(kept).pid)
    assert off not in box.listed()
    stop = box.lc("supervisor", "stop")
    assert stop.returncode == 0
    assert not alive(first)
    assert box.lc("supervisor", "status").returncode == 1
    assert box.lc("supervisor", "start").returncode == 0
    second = until(lambda: box.printed(kept).pid)
    assert second != first and alive(second)


def test_sigterm_stops_every_job_then_the_supervisor(box):
    """What the login unit's stop does."""
    label = "dev.sessionkit.test.term"
    box.sh(label, "exec sleep 300", RunAtLoad=True)
    assert box.lc("supervisor", "start").returncode == 0
    job = until(lambda: box.printed(label).pid)
    line = box.lc("supervisor", "status").stdout
    pid = int(line.split("pid ", 1)[1].split(",", 1)[0])
    os.kill(pid, signal.SIGTERM)
    until(lambda: not alive(pid))
    assert not alive(job)


def test_takeover_replaces_a_running_supervisor(box):
    label = "dev.sessionkit.test.take"
    box.sh(label, "exec sleep 300", RunAtLoad=True)
    assert box.lc("supervisor", "start").returncode == 0
    old_job = until(lambda: box.printed(label).pid)
    refused = box.lc("supervisor", "run")
    assert refused.returncode == 1
    assert "already running" in refused.stderr
    front = subprocess.Popen(
        [sys.executable, str(LAUNCHCTL), "supervisor", "run", "--takeover"],
        env=box.env, cwd=str(box.home), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        until(lambda: f"pid {front.pid}," in box.lc("supervisor", "status").stdout)
        new_job = until(lambda: box.printed(label).pid)
        assert new_job != old_job and not alive(old_job)
        assert box.lc("supervisor", "stop").returncode == 0
        assert front.wait(timeout=30) == 0
    finally:
        if front.poll() is None:
            front.kill()
            front.wait()


def test_watch_paths_start_a_job_on_a_change(box):
    label = "dev.sessionkit.test.watch"
    watched, count = box.home / "watched", box.home / "count"
    path = box.sh(label, f"echo x >> {count}", WatchPaths=[str(watched)], ThrottleInterval=1)
    assert box.bootstrap(path).returncode == 0
    time.sleep(1.5)
    assert not count.exists()                       # nothing changed: nothing ran
    watched.write_text("now")
    until(count.exists, seconds=6)
    assert box.printed(label).runs == 1


def test_no_supervisor_starts_outside_the_kits_box(box):
    """A distrobox box shares the host's home folder, so the stand-in is on
    the host's PATH too. Jobs started there would have none of the box's
    programs: the supervisor refuses, and says where to go."""
    config = box.home / ".config" / "sessionkit-linux"
    config.mkdir(parents=True)
    (config / "box").write_text("sessionkit\n")
    path = box.sh("dev.sessionkit.test.box", "exec sleep 300", RunAtLoad=True)
    outside = {"CONTAINER_ID": "another"}
    run = box.lc("bootstrap", f"gui/{UID}", str(path), env=outside)
    assert run.returncode == 5
    assert "run in the box sessionkit" in run.stderr
    assert "distrobox enter sessionkit" in run.stderr
    assert box.lc("supervisor", "start", env=outside).returncode == 1
    assert box.lc("supervisor", "run", env=outside).returncode == 1
    assert box.lc("supervisor", "status").returncode == 1
    inside = {"CONTAINER_ID": "sessionkit"}
    assert box.lc("bootstrap", f"gui/{UID}", str(path), env=inside).returncode == 0
    # Asking works from either side: the socket is in the shared home folder.
    assert box.lc("print", box.target("dev.sessionkit.test.box"), env=outside).returncode == 0
