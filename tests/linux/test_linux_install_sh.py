"""linux/install.sh: the Linux installer and its --check.

Nothing here installs a package, reaches the network or needs a sound card.
The whole-script tests run it in a scratch home folder with a PATH of fakes;
the rest read the script in with `source` and call one function. The full
run, on a fresh account, is in docs/steam-deck.md: it needs sudo and about
2 GB of downloads.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
from conftest import LINUX, ROOT, linux_only, need

pytestmark = linux_only

SCRIPT = LINUX / "install.sh"
MARK = "sessionkit-linux stand-in"


def source(code: str, *, home: Path, env: dict | None = None, path: str | None = None,
           user: bool = False) -> subprocess.CompletedProcess:
    """Run CODE in a bash that has read the installer in. `set -o pipefail`
    is the script's own; nothing else is set, as in the script."""
    need("bash")
    full = {
        "HOME": str(home),
        "PATH": path or os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": "C.UTF-8",
        "NO_COLOR": "1",
        **(env or {}),
    }
    argv = [shutil.which("bash") or "bash", "-c", f'source "{SCRIPT}"\nsetup_colors\n{code}']
    return subprocess.run(drop(argv) if user else argv, capture_output=True, text=True,
                          env=full, timeout=120, check=False, cwd=str(home))


def drop(argv: list) -> list:
    """ARGV as an account that is not root. The installer refuses root, and
    a test run in a container is often root."""
    if os.geteuid() != 0:
        return argv
    need("setpriv")
    return ["setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", *argv]


@pytest.fixture
def home():
    # Under /tmp and open to all: the whole-script tests run as another account.
    folder = Path(tempfile.mkdtemp(prefix="sk-inst-", dir="/tmp"))
    folder.chmod(0o777)
    try:
        yield folder
    finally:
        subprocess.run(["chmod", "-R", "u+rwX", str(folder)], check=False)
        shutil.rmtree(folder, ignore_errors=True)


def run_script(*args: str, home: Path, path: str | None = None,
               env: dict | None = None) -> subprocess.CompletedProcess:
    need("bash")
    full = {"HOME": str(home), "PATH": path or "/usr/bin:/bin", "LANG": "C.UTF-8", **(env or {})}
    return subprocess.run(drop(["bash", str(SCRIPT), *args]), capture_output=True, text=True,
                          env=full, timeout=180, check=False, stdin=subprocess.DEVNULL,
                          cwd=str(home))


# --- the script as a whole ----------------------------------------------------------------


def test_help_and_usage_errors(home):
    helped = run_script("--help", home=home)
    assert helped.returncode == 0
    assert "--check" in helped.stdout and "--no-speech" in helped.stdout
    assert run_script("--nope", home=home).returncode == 2
    assert run_script("--check", "--yes", home=home).returncode == 2
    assert run_script("--agent", home=home).returncode == 2
    assert run_script("--agent", "Not A Seat", home=home).returncode == 2


def test_root_is_refused(home):
    if os.geteuid() != 0:
        pytest.skip("only root can try this")
    run = subprocess.run(["bash", str(SCRIPT), "--check"], capture_output=True, text=True,
                         env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, check=False)
    assert run.returncode == 3
    assert "do not run this as root" in run.stderr


def test_check_on_an_empty_home_names_what_is_missing_and_writes_nothing(home):
    run = run_script("--check", home=home)
    assert run.returncode == 1, run.stdout + run.stderr
    out = run.stdout
    assert "🧰 Session Kit, with the Linux patches: missing" in out
    assert "🧩 Stand-ins" in out and "🐚 Shell" in out
    assert "💬 Speech server on port 8890" in out
    # Each missing row is followed by what adds it.
    assert out.count("    → ") >= 5
    assert "row(s) above are missing" in out
    # --check is read-only: the home folder is as it was.
    assert list(home.iterdir()) == []


def test_check_without_speech_leaves_those_rows_out(home):
    run = run_script("--check", "--no-speech", home=home)
    assert "💬 Speech server on port 8890 (Parakeet in, Kokoro out): left out (--no-speech)" in run.stdout
    assert "👂 Ears services (mouth, keeper, mail): left out (--no-speech)" in run.stdout


def test_no_terminal_and_no_yes_is_a_refusal(home):
    """The question is asked at the terminal, never on stdin; with none, it
    changes nothing unless --yes was given."""
    need("setsid")
    full = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    run = subprocess.run(drop(["setsid", "bash", str(SCRIPT)]), capture_output=True, text=True,
                         env=full, timeout=180, check=False, stdin=subprocess.DEVNULL)
    assert run.returncode == 3, run.stdout + run.stderr
    assert "add --yes" in run.stderr
    assert list(home.iterdir()) == []


# --- its parts ----------------------------------------------------------------------------


def test_every_step_has_its_row_its_action_and_its_remedy(home):
    run = source(
        'for s in "${STEPS[@]}"; do for f in row do fix; do '
        'declare -F "${f}_$s" >/dev/null || echo "no ${f}_$s"; done; '
        '[[ -n "$(step_label "$s")" ]] || echo "no label for $s"; done',
        home=home,
    )
    assert (run.returncode, run.stdout, run.stderr) == (0, "", "")


@pytest.mark.parametrize(("have", "need_", "ok"), [
    ("3.7", "3.7", True), ("3.7c", "3.7", True), ("3.8", "3.7", True), ("3.10", "3.7", True),
    ("next-3.8", "3.7", True), ("3.6a", "3.7", False), ("3.4", "3.7", False), ("2.9", "3.7", False),
])
def test_tmux_versions_are_compared_as_versions(home, have, need_, ok):
    run = source(f'version_at_least "{have}" "{need_}"', home=home)
    assert (run.returncode == 0) is ok


@pytest.mark.parametrize(("version", "backports", "listed", "warned"), [
    ("", True, True, False),        # a fresh Debian box: the packages step brings 3.5a first
    ("", False, False, False),
    ("3.5a", True, True, False),
    ("3.4", False, False, True),    # Ubuntu 24.04: no newer tmux to be had; a warning, not a stop
    ("3.7c", True, False, False),
])
def test_the_tmux_step_is_listed_only_where_a_newer_tmux_can_be_had(home, version, backports,
                                                                    listed, warned):
    code = (
        f'tmux_version() {{ printf %s "{version}"; }}; '
        f'tmux_backports() {{ {"true" if backports else "false"}; }}; '
        'row_tmux >/dev/null; echo "$?|$TMUX_WARN"'
    )
    rc, _, warning = source(code, home=home).stdout.strip().partition("|")
    assert (rc == "1") is listed
    assert bool(warning) is warned


def test_the_box_is_named_by_distrobox(home):
    assert source("box_name", home=home, env={"CONTAINER_ID": "sessionkit"}).stdout == "sessionkit"


def test_the_login_unit_enters_the_box_and_stops_the_jobs(home):
    """In a box the host's systemd runs the supervisor through distrobox, and
    its stop asks the supervisor to stop every job: the processes are in the
    box, where systemd's own kill does not reach."""
    boxed = source("BOX=sessionkit; unit_text", home=home).stdout
    assert ("ExecStart=/usr/bin/env distrobox enter --no-tty --name sessionkit -- "
            "%h/.local/bin/launchctl supervisor run --takeover") in boxed
    assert ("ExecStop=/usr/bin/env distrobox enter --no-tty --name sessionkit -- "
            "%h/.local/bin/launchctl supervisor stop") in boxed
    assert "WantedBy=default.target" in boxed
    plain = source("BOX=; unit_text", home=home).stdout
    assert "ExecStart=%h/.local/bin/launchctl supervisor run --takeover" in plain
    assert "distrobox" not in plain


def test_the_shell_file_puts_the_kit_first_and_keeps_a_pager_you_chose(home):
    text = source("shell_file_text", home=home).stdout
    script = home / "shell.sh"
    script.write_text(text)
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    out = subprocess.run(["sh", "-c", f'. "{script}"; echo "$PATH"; echo "$PAGER"'],
                         capture_output=True, text=True, env=env, check=True).stdout.split("\n")
    assert out[0] == f"{home}/.local/bin:/usr/bin:/bin"
    assert out[1] == "less"
    # ~/.local/bin on PATH but not first is not enough: Debian's /usr/bin/pager would win.
    env = {"HOME": str(home), "PATH": f"/usr/bin:{home}/.local/bin", "PAGER": "most"}
    out = subprocess.run(["sh", "-c", f'. "{script}"; echo "$PATH"; echo "$PAGER"'],
                         capture_output=True, text=True, env=env, check=True).stdout.split("\n")
    assert out[0].startswith(f"{home}/.local/bin:")
    assert out[1] == "most"


def test_the_shell_step_adds_its_line_once(home):
    (home / ".bashrc").write_text("# mine\n")
    first = source("do_shell && do_shell && row_shell", home=home)
    assert first.returncode == 0, first.stderr
    rc = (home / ".bashrc").read_text()
    assert rc.startswith("# mine\n")
    assert rc.count("sessionkit-linux/shell.sh") == 2      # one line: the test and the read
    assert rc.count("\n[ -r ") == 1
    assert (home / ".config/sessionkit-linux/shell.sh").is_file()


def test_every_stand_in_says_it_is_one():
    for path in [*(LINUX / "bin").iterdir(), LINUX / "input-watch"]:
        assert MARK in path.read_text(encoding="utf-8"), path.name
        assert os.access(path, os.X_OK), path.name


def test_the_stand_ins_step_installs_and_notes_where_it_ran_from(home):
    run = source("BOX=sessionkit; do_standins && row_standins", home=home)
    assert run.returncode == 0, run.stdout + run.stderr
    for src in (LINUX / "bin").iterdir():
        dst = home / ".local/bin" / src.name
        assert dst.read_bytes() == src.read_bytes()
        assert os.access(dst, os.X_OK)
    watcher = home / ".cache/ears/run/input-watch"
    assert watcher.read_bytes() == (LINUX / "input-watch").read_bytes()
    assert (home / ".config/sessionkit-linux/source").read_text() == f"{ROOT}\n"
    assert (home / ".config/sessionkit-linux/box").read_text() == "sessionkit\n"
    # Outside a box no box is noted: the supervisor may start anywhere.
    assert source("BOX=; do_standins", home=home).returncode == 0
    assert not (home / ".config/sessionkit-linux/box").exists()


def test_a_file_that_is_not_ours_is_never_overwritten(home):
    theirs = home / ".local/bin/afplay"
    theirs.parent.mkdir(parents=True)
    theirs.write_text("#!/bin/sh\n# somebody's own afplay\n")
    row = source("BOX=; row_standins", home=home)
    assert row.returncode == 1
    assert "in the way" in row.stdout and str(theirs) in row.stdout
    done = source("BOX=; row_standins >/dev/null; do_standins", home=home)
    assert done.returncode == 1
    assert "not overwriting" in done.stderr
    assert theirs.read_text() == "#!/bin/sh\n# somebody's own afplay\n"
    # An older copy of ours is replaced.
    theirs.write_text(f"#!/bin/sh\n# {MARK}\n")
    assert source("BOX=; row_standins >/dev/null; do_standins && row_standins", home=home).returncode == 0
    assert theirs.read_bytes() == (LINUX / "bin/afplay").read_bytes()


BASICS = ("bash", "sh", "cut", "grep", "sed", "awk", "sort", "head", "tail", "cat", "tr",
          "dirname", "basename", "uname", "env")


def fakes(folder: Path, *names: str) -> str:
    """A PATH of two folders: empty commands called NAMES, and links to the
    few system tools the script itself is written with. Nothing else of
    this system's is on it, so what the row finds is what the test put there."""
    folder.mkdir(exist_ok=True)
    for name in names:
        tool = folder / name
        tool.write_text("#!/bin/sh\nexit 0\n")
        tool.chmod(0o755)
    basics = folder.parent / "basics"
    basics.mkdir(exist_ok=True)
    for name in BASICS:
        real = shutil.which(name)
        if real and not (basics / name).exists():
            (basics / name).symlink_to(real)
    return f"{folder}:{basics}"


EVERY_COMMAND = ("tmux", "ffmpeg", "notmuch", "neomutt", "jq", "git", "curl", "patch", "python3",
                 "lsof", "pgrep", "ssh-agent", "pw-play", "wl-copy")


def test_the_packages_row_names_the_systems_own_packages(home):
    """The row probes commands, and names packages in the words of the
    package manager that is here."""
    path = fakes(home / "fakes", *EVERY_COMMAND, "apt-get", "ldconfig")
    (home / "fakes/ldconfig").write_text("#!/bin/sh\necho 'libportaudio.so.2 (libc6,x86-64) => /usr/lib/libportaudio.so.2'\n")
    run = source("BOX=; row_packages", home=home, path=path)
    assert (run.returncode, run.stdout) == (0, "📦 System packages: found\n")
    (home / "fakes/notmuch").unlink()
    (home / "fakes/ssh-agent").unlink()
    (home / "fakes/ldconfig").write_text("#!/bin/sh\nexit 0\n")
    run = source('BOX=; row_packages; echo "${MISSING_PACKAGES[*]}"; fix_packages', home=home, path=path)
    lines = run.stdout.splitlines()
    assert lines[0] == "📦 System packages: missing: notmuch ssh-agent lib:libportaudio.so.2"
    assert lines[1] == "notmuch openssh-client libportaudio2"
    assert lines[2].endswith("sudo apt-get update && sudo apt-get install -y notmuch openssh-client libportaudio2")
    # The same gaps on an Arch system.
    (home / "fakes/apt-get").rename(home / "fakes/pacman")
    run = source('BOX=; row_packages >/dev/null; echo "${MISSING_PACKAGES[*]}"', home=home, path=path)
    assert run.stdout.strip() == "notmuch openssh portaudio"


def test_a_box_also_needs_the_alsa_bridge(home):
    """A desktop system routes ALSA's `default` to its sound server already.
    A fresh box does not, and the mouth and the ears open `default`."""
    path = fakes(home / "fakes", *EVERY_COMMAND, "apt-get", "ldconfig")
    (home / "fakes/ldconfig").write_text("#!/bin/sh\necho libportaudio.so.2\n")
    code = 'alsa_bridged() { return 1; }; row_packages >/dev/null; echo "${MISSING_PACKAGES[*]}"'
    assert source(f"BOX=sessionkit; {code}", home=home, path=path).stdout.strip() == "pipewire-alsa"
    assert source(f"BOX=; {code}", home=home, path=path).stdout.strip() == ""


def test_the_kit_stamp_follows_the_checkout(home):
    one = source("kit_stamp", home=home).stdout.strip()
    two = source("kit_stamp", home=home).stdout.strip()
    assert len(one) == 64 and one == two
