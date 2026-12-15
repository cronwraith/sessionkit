"""The family patches of the Linux port: they are pinned, they apply, and the
patched code does on Linux what the unpatched code refuses to do."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest
from conftest import LINUX, linux_only, need, run_python

PATCHES = LINUX / "patches"


def sources() -> list[tuple[str, str, str, str]]:
    rows = []
    for line in (PATCHES / "SOURCES").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            name, version, sha, url = line.split("\t")
            rows.append((name, version, sha, url))
    return rows


# --- the pins ---------------------------------------------------------------


def test_every_source_is_pinned_by_sha256_to_pypi():
    rows = sources()
    assert rows, "SOURCES names no package"
    for name, version, sha, url in rows:
        assert re.fullmatch(r"[0-9a-f]{64}", sha), f"{name}: not a sha256"
        assert url.startswith("https://files.pythonhosted.org/packages/"), url
        assert url.endswith(f"/{name}-{version}.tar.gz"), url


def test_every_patch_folder_has_a_source_and_every_source_has_patches():
    pinned = {f"{name}-{version}" for name, version, _, _ in sources()}
    folders = {p.name for p in PATCHES.iterdir() if p.is_dir()}
    assert folders == pinned
    for folder in folders:
        assert sorted((PATCHES / folder).glob("*.patch")), f"{folder} holds no patch"


def test_the_patched_version_is_the_one_the_kit_is_floored_at():
    # A patched wheel stands in for the PyPI one, so it must be a version the
    # kit accepts and the one every other family package is released with.
    pyproject = (LINUX.parent / "pyproject.toml").read_text(encoding="utf-8")
    for name, version, _, _ in sources():
        assert re.search(rf'"{name}(\[[a-z,]+\])?>={re.escape(version)}"', pyproject), name


def test_the_patches_apply_with_no_fuzz(patched):
    assert sorted(patched) == sorted(name for name, _, _, _ in sources())


def test_list_names_each_package_and_its_patches():
    need("bash")
    out = subprocess.run(
        ["bash", str(LINUX / "build-patched.sh"), "--list"],
        capture_output=True, text=True, check=True,
    ).stdout
    listed = {line.split("\t")[0]: line.split("\t")[2].split() for line in out.splitlines()}
    assert listed["sessionmail"] == ["01-linux-watch.patch", "02-vmailbox-gen-procstart.patch",
                                     "03-seat-agent-linux.patch"]
    assert set(listed) == {name for name, _, _, _ in sources()}


def test_an_unknown_option_is_a_usage_error():
    need("bash")
    run = subprocess.run(
        ["bash", str(LINUX / "build-patched.sh"), "--nope"],
        capture_output=True, text=True, check=False,
    )
    assert run.returncode == 2
    assert run.stdout == ""


# --- sessionmail: the pager's watch ------------------------------------------


@linux_only
def test_the_pager_can_watch_on_linux(patched):
    run = run_python(
        patched["sessionmail"],
        "from sessionmail import _detect; print(_detect.can_watch(), _detect.watch_kind())",
    )
    assert run.stdout.split() == ["True", "inotify"], run.stderr


WAKE = textwrap.dedent("""
    import os, sys, threading, time
    from pathlib import Path
    from sessionmail import _detect
    box = Path(sys.argv[1]); how = sys.argv[2]
    def arrive():
        time.sleep(1.0)
        if how == "rename":            # maildir delivery: written in tmp/, renamed in
            (box / "tmp" / "m1").write_text("Message-ID: <a@b>\\n\\nhi\\n")
            os.rename(box / "tmp" / "m1", box / "new" / "m1")
        else:                          # written in place
            (box / "new" / "m1").write_text("Message-ID: <a@b>\\n\\nhi\\n")
    threading.Thread(target=arrive, daemon=True).start()
    t0 = time.monotonic()
    got = _detect.detect(box, poll=30.0, timeout=20.0)
    print(f"{time.monotonic() - t0:.2f}", [a.name for a in got])
""")


@linux_only
@pytest.mark.parametrize("how", ["rename", "create"])
def test_a_new_mail_wakes_the_watch_long_before_the_poll_leg(patched, tmp_path, how):
    for sub in ("new", "cur", "tmp"):
        (tmp_path / "box" / sub).mkdir(parents=True)
    run = run_python(patched["sessionmail"], WAKE, str(tmp_path / "box"), how)
    assert run.returncode == 0, run.stderr
    took, names = run.stdout.split(" ", 1)
    # the file lands at 1 s and the poll leg is 30 s: only the watch can be this fast
    assert 0.9 <= float(took) < 5.0, run.stdout
    assert "m1" in names


@linux_only
def test_an_empty_box_still_times_out_on_time(patched, tmp_path):
    for sub in ("new", "cur", "tmp"):
        (tmp_path / "box" / sub).mkdir(parents=True)
    code = textwrap.dedent("""
        import sys, time
        from sessionmail import _detect
        t0 = time.monotonic()
        try:
            _detect.detect(sys.argv[1], poll=30.0, timeout=1.5)
        except _detect.Timeout:
            print(f"{time.monotonic() - t0:.2f}")
    """)
    run = run_python(patched["sessionmail"], code, str(tmp_path / "box"))
    assert run.returncode == 0, run.stderr
    assert 1.4 <= float(run.stdout) < 4.0


@linux_only
def test_the_watch_closes_what_it_opened(patched, tmp_path):
    for sub in ("new", "cur", "tmp"):
        (tmp_path / "box" / sub).mkdir(parents=True)
    code = textwrap.dedent("""
        import os, sys
        from sessionmail import _detect
        before = len(os.listdir("/proc/self/fd"))
        for _ in range(20):
            try:
                _detect.detect(sys.argv[1], poll=0.01, timeout=0.02)
            except _detect.Timeout:
                pass
        print(len(os.listdir("/proc/self/fd")) - before)
    """)
    run = run_python(patched["sessionmail"], code, str(tmp_path / "box"))
    assert run.stdout.strip() == "0", run.stdout + run.stderr


# --- sessionmail: which sessions are live -------------------------------------


def live_sessions(tree: Path, sidecars: Path) -> list[dict]:
    """Run the generator's own `live_sessions_json` over SIDECARS."""
    gen = (tree / "src/sessionmail/postfix/vmailbox-gen").read_text(encoding="utf-8")
    start = gen.index("SIDECAR_REREAD_PAUSE=")
    end = gen.index("# generate_valias ->")
    script = f'set -u\nSIDECAR_DIR="$1"\n{gen[start:end]}\nlive_sessions_json\n'
    run = subprocess.run(
        ["bash", "-c", script, "live", str(sidecars)],
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


@linux_only
def test_a_linux_session_counts_as_live(patched, tmp_path):
    """Claude Code on Linux writes procStart as clock ticks since boot. The
    unpatched generator reads only a macOS date, so no Linux session is
    live, and no mail sent to a seat reaches its session."""
    need("jq", "ps", "getconf")
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        time.sleep(0.2)
        ticks = Path(f"/proc/{proc.pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
        ctime = subprocess.run(
            ["ps", "-o", "lstart=", "-p", str(proc.pid)],
            capture_output=True, text=True, check=True, env={**os.environ, "LC_ALL": "C", "TZ": "UTC"},
        ).stdout.strip()

        def car(name: str, start: object) -> None:
            (tmp_path / f"{name}.json").write_text(json.dumps(
                {"pid": proc.pid, "sessionId": name, "agent": "claude", "procStart": start}))

        car("ticks", ticks)                     # Linux, as a string
        car("ticks-number", int(ticks))         # Linux, as a JSON number
        car("ctime", ctime)                     # macOS
        car("other-process", str(int(ticks) - 5000))   # the pid was someone else's 50 s earlier
        car("not-a-time", "12ab")
        live = {s["session_id"] for s in live_sessions(patched["sessionmail"], tmp_path)}
    finally:
        proc.kill()
        proc.wait()
    assert live == {"ticks", "ticks-number", "ctime"}


# --- sessiontools: the default seat, and the pane-state agent ---------------


def test_the_default_seat_hears_on_linux_and_macos_only(patched):
    code = textwrap.dedent("""
        import subprocess
        from sessiontools.start import default_seat as d
        ok = lambda *a, **k: subprocess.CompletedProcess(a, 0, "", "")
        for platform in ("darwin", "linux", "win32"):
            g = d.gate("claude", {}, platform=platform, run=ok)
            print(platform, g.ok, g.failed or "-")
        print(d.gate_line("claude", d.Gate(False, "LINUX")))
    """)
    run = run_python(patched["sessiontools"], code)
    assert run.returncode == 0, run.stderr
    lines = run.stdout.splitlines()
    assert lines[:3] == ["darwin True -", "linux True -", "win32 False LINUX"]
    assert "macOS-only" not in lines[3] and "macOS and Linux only" in lines[3]


@pytest.mark.parametrize(
    ("platform", "launchctl", "want"),
    [("darwin", None, "True"), ("linux", "/x/launchctl", "True"), ("linux", None, "False")],
)
def test_the_pane_state_agent_installs_where_a_launchctl_answers(patched, platform, launchctl, want):
    code = textwrap.dedent("""
        import shutil, sys
        from sessiontools import pane_state_agent as a
        sys.platform = sys.argv[1]
        shutil.which = lambda name, *args, **kw: (sys.argv[2] or None) if name == "launchctl" else None
        print(a._macos())
    """)
    run = run_python(patched["sessiontools"], code, platform, launchctl or "")
    assert run.stdout.strip() == want, run.stderr


# --- sessionphone: the bot's job ---------------------------------------------


@pytest.mark.parametrize(
    ("platform", "launchctl", "want"),
    [
        ("darwin", "/bin/launchctl", "True"),
        ("linux", "/x/launchctl", "True"),
        ("linux", None, "False"),
        ("win32", "/x/launchctl", "False"),
    ],
)
def test_the_phone_bot_installs_where_a_launchctl_answers(patched, platform, launchctl, want):
    code = textwrap.dedent("""
        import shutil, sys
        from sessionphone import service
        sys.platform = sys.argv[1]
        shutil.which = lambda name, *args, **kw: (sys.argv[2] or None) if name == "launchctl" else None
        print(service.launchd())
    """)
    run = run_python(patched["sessionphone"], code, platform, launchctl or "")
    assert run.stdout.strip() == want, run.stderr


# --- sessionvoice: the keeper's live-call check --------------------------------


@linux_only
def test_a_seat_agent_installs_where_a_launchctl_stands_in(patched, tmp_path):
    """`message seat agent --install` (the phone bot's install runs it) is a
    launchd job. Linux has no /bin/launchctl: the stand-in on PATH is taken,
    and with none the refusal still says there is no launchd here."""
    if os.path.exists("/bin/launchctl"):
        pytest.skip("this system has a /bin/launchctl of its own")
    stand_in = tmp_path / "bin" / "launchctl"
    stand_in.parent.mkdir()
    stand_in.write_text("#!/bin/sh\nexit 0\n")
    stand_in.chmod(0o755)
    code = textwrap.dedent("""
        import sys
        from sessionmail import _launchd as l
        for env in ({"PATH": sys.argv[1]}, {"PATH": "/nowhere"},
                    {"PATH": "/nowhere", "SESSIONMAIL_LAUNCHCTL": sys.argv[2]}):
            try:
                l._check_platform(env)
                print(l.launchctl_path(env), "ok")
            except l.Refused as refused:
                print(l.launchctl_path(env), "refused:", str(refused)[:12])
    """)
    run = run_python(patched["sessionmail"], code, str(stand_in.parent), str(stand_in))
    assert run.stdout.splitlines() == [
        f"{stand_in} ok",
        "/bin/launchctl refused: launchd only",
        f"{stand_in} ok",
    ], run.stderr


@linux_only
def test_the_keeper_reads_a_fresh_call_file_on_linux(patched, tmp_path):
    """Unpatched, GNU `stat -f` prints the file system's details into the
    age sum, and the keeper logs "File: unbound variable" every second."""
    need("bash")
    keeper = (patched["sessionvoice"] / "src/ears/_keeper/ears-keeper.sh").read_text(encoding="utf-8")
    start = keeper.index("calls_published() {")
    end = keeper.index("\n}\n", start) + 3
    (tmp_path / "live").write_text("call:7\n")
    script = f'set -euo pipefail\nPY=false\n{keeper[start:end]}\ncalls_published\n'
    run = subprocess.run(
        ["bash", "-c", script],
        capture_output=True, text=True, check=False,
        env={**os.environ, "CALL_EARS_DIR": str(tmp_path)},
    )
    assert (run.returncode, run.stdout, run.stderr) == (0, "call:7", "")
    old = time.time() - 60
    os.utime(tmp_path / "live", (old, old))
    run = subprocess.run(
        ["bash", "-c", script],
        capture_output=True, text=True, check=False,
        env={**os.environ, "CALL_EARS_DIR": str(tmp_path)},
    )
    assert (run.returncode, run.stdout, run.stderr) == (0, "", "")
