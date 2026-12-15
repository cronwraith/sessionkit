"""The kit's own two changes for Linux: `sessionkit doctor` runs the Linux
port's checker where the port is installed, and the kit finds the launchctl
stand-in on the PATH. Off Linux, and on a Linux system the port was never
installed on, both are as they were: the rest of the suite holds them to that.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from conftest import linux_only

from sessionkit import doctor, launchd

pytestmark = linux_only


def checkout(tmp_path: Path, body: str) -> Path:
    """A stand-in checkout whose linux/install.sh runs BODY."""
    root = tmp_path / "checkout"
    (root / "linux").mkdir(parents=True)
    (root / "linux" / "install.sh").write_text(f"#!/usr/bin/env bash\n{body}\n")
    return root


def noted(home: Path, root: Path | str) -> dict:
    """An environment whose home folder holds the port's note of ROOT."""
    note = home.joinpath(*doctor.LINUX_SOURCE_NOTE)
    note.parent.mkdir(parents=True)
    note.write_text(f"{root}\n")
    return {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}


def test_with_no_note_the_doctor_is_the_macs(tmp_path):
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    assert doctor.linux_script(env) is None
    assert doctor.linux_script({}) is None


def test_the_note_names_the_checkouts_own_checker(tmp_path):
    root = checkout(tmp_path, "exit 0")
    home = tmp_path / "home"
    home.mkdir()
    assert doctor.linux_script(noted(home, root)) == root / "linux" / "install.sh"


@pytest.mark.parametrize(("script_rc", "expected"), [(0, 0), (1, 1)])
def test_the_doctor_runs_the_linux_checker_then_its_own_rows(tmp_path, script_rc, expected):
    root = checkout(tmp_path, f'echo "ROW from the linux checker: $*"\nexit {script_rc}')
    home = tmp_path / "home"
    home.mkdir()
    said: list[str] = []
    rc = doctor.run(env=noted(home, root), echo=said.append)
    assert said[0] == "ROW from the linux checker: --check"
    assert "🩺 And what the installer does not check:" in said
    # The doctor's own rows follow, whatever they find in this scratch home.
    assert any(line.startswith("⚙️ Settings app") for line in said)
    assert rc in (expected, doctor.EXIT_MISSING)
    if script_rc == 1:
        assert rc == doctor.EXIT_MISSING


def test_no_speech_is_passed_on(tmp_path):
    root = checkout(tmp_path, 'echo "args: $*"\nexit 3')
    home = tmp_path / "home"
    home.mkdir()
    said: list[str] = []
    rc = doctor.run(no_speech=True, env=noted(home, root), echo=said.append)
    # Any exit but 0 and 1 is the script's own: passed through, nothing added.
    assert (rc, said) == (3, ["args: --check --no-speech"])


def test_a_checkout_that_moved_is_said_plainly(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    said: list[str] = []
    rc = doctor.run(env=noted(home, tmp_path / "gone"), echo=said.append)
    assert rc == doctor.EXIT_CANNOT
    assert "cannot check this system" in said[0]
    assert f"    {doctor.LINUX_CHECK}" in said


def test_the_rows_ask_the_kits_own_commands_first(tmp_path):
    """Debian's /usr/bin/pager is the system's, not the kit's mail pager."""
    env = {"HOME": str(tmp_path), "PATH": f"/usr/bin:{tmp_path}/.local/bin:/bin"}
    assert doctor.kit_first(env)["PATH"] == f"{tmp_path}/.local/bin:/usr/bin:/bin"
    assert doctor.kit_first({"PATH": "/usr/bin"}) == {"PATH": "/usr/bin"}


def test_the_kit_finds_the_stand_in_on_the_path(tmp_path, monkeypatch):
    if os.path.exists(launchd.DEFAULT_LAUNCHCTL):
        pytest.skip("this system has a /bin/launchctl of its own")
    monkeypatch.delenv(launchd.LAUNCHCTL_ENV, raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    # None on the PATH: the default, and a call to it says launchd is not here.
    assert launchd.program() == launchd.DEFAULT_LAUNCHCTL
    stand_in = tmp_path / "launchctl"
    stand_in.write_text("#!/bin/sh\nprintf 'PID\\tStatus\\tLabel\\n7\\t0\\tdev.sessionkit.voice.talk\\n'\n")
    stand_in.chmod(0o755)
    assert launchd.program() == str(stand_in)
    assert launchd.listed()["dev.sessionkit.voice.talk"].pid == 7
    # The variable still wins: the tests' fake, or a launchctl elsewhere.
    monkeypatch.setenv(launchd.LAUNCHCTL_ENV, "/somewhere/else")
    assert launchd.program() == "/somewhere/else"
