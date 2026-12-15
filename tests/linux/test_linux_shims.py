"""The small stand-ins under linux/: the keeper's device watcher, and the
macOS commands the family runs by name (SwitchAudioSource, afplay, pbcopy,
pbpaste). Players and clipboards are fakes on a scratch PATH that record how
they were called: no sound card and no display is needed.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import LINUX, linux_only, need

pytestmark = linux_only

BIN = LINUX / "bin"
WATCH = LINUX / "input-watch"


def fake(folder: Path, name: str, body: str) -> None:
    """An executable NAME in FOLDER that logs its arguments, then runs BODY."""
    path = folder / name
    path.write_text(f'#!/bin/sh\necho "{name} $*" >> "$CALLS"\n{body}\n')
    path.chmod(0o755)


@pytest.fixture
def scratch(tmp_path):
    """A PATH with only the system's basics and a folder for fakes."""
    need("bash")
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    env = {
        "PATH": f"{fakes}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "CALLS": str(tmp_path / "calls"),
    }
    return fakes, env, tmp_path


def run(name: str, *args: str, env: dict, text: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(BIN / name), *args], input=text, capture_output=True, text=True,
        env=env, timeout=30, check=False,
    )


def calls(tmp: Path) -> list:
    path = tmp / "calls"
    return path.read_text().splitlines() if path.exists() else []


def hide(fakes: Path, *names: str) -> None:
    """Make NAMES not runnable from this PATH even when the system has them:
    a file that is not executable is not a command, but `command -v` could
    still find the system's own further along, so the fake fails instead."""
    for name in names:
        fake(fakes, name, "exit 127")


# --- the device watcher -------------------------------------------------------------------


def test_the_watcher_writes_what_the_keeper_reads(tmp_path, patched):
    state, devices = tmp_path / "state", tmp_path / "devices.json"
    watcher = subprocess.Popen([sys.executable, str(WATCH), str(state), "--json", str(devices)])
    try:
        deadline = time.monotonic() + 10
        while not (state.exists() and devices.exists()):
            assert time.monotonic() < deadline, "the watcher wrote nothing in 10 s"
            time.sleep(0.05)
        # Line 1 is the default input, then every input, sorted.
        assert state.read_text() == "default\ndefault\n"
        data = json.loads(devices.read_text())
        assert data["version"] == 1
        assert data["pid"] == watcher.pid
        assert data["default_output"] == {"name": "default"}
        assert data["outputs"] == [{"name": "default"}]
        assert [d["name"] for d in data["inputs"]] == ["default"]
        # `builtin` would send the keeper to `ioreg` for a laptop lid.
        assert all(d["transport"] != "builtin" for d in data["inputs"])
        # The keeper's own reader takes the file as fresh.
        keeper = (patched["sessionvoice"] / "src/ears/_keeper/ears-keeper.sh").read_text()
        start = keeper.index("audio_outputs() {")
        end = keeper.index("\n}\n", start) + 3
        read = subprocess.run(
            ["bash", "-c", f"set -euo pipefail\n{keeper[start:end]}\naudio_outputs\n"],
            capture_output=True, text=True, check=False,
            env={**os.environ, "AUDIO_DEVICES": str(devices)},
        )
        assert (read.returncode, read.stdout) == (0, "default\ndefault\n")
    finally:
        watcher.terminate()
        assert watcher.wait(timeout=10) == 0


def test_the_watcher_goes_when_its_keeper_goes(tmp_path):
    """The keeper starts it in the background and may be killed outright:
    no watcher may be left writing for a keeper that is gone."""
    pidfile = tmp_path / "pid"
    script = (
        f'"{sys.executable}" "{WATCH}" "{tmp_path}/state" --json "{tmp_path}/d.json" & '
        f'echo $! > "{pidfile}"; exec sleep 300'
    )
    parent = subprocess.Popen(["bash", "-c", script])
    try:
        deadline = time.monotonic() + 10
        while not (pidfile.exists() and pidfile.read_text().strip() and (tmp_path / "state").exists()):
            assert time.monotonic() < deadline
            time.sleep(0.05)
        watcher = int(pidfile.read_text())
    finally:
        parent.kill()
        parent.wait()
    deadline = time.monotonic() + 10
    while Path(f"/proc/{watcher}").exists():
        assert time.monotonic() < deadline, "the watcher outlived its keeper"
        time.sleep(0.1)


def test_the_watcher_refuses_other_arguments(tmp_path):
    out = subprocess.run([sys.executable, str(WATCH), str(tmp_path / "state")],
                         capture_output=True, text=True, check=False)
    assert out.returncode == 2
    assert "usage: input-watch STATE_FILE --json DEVICES_JSON" in out.stderr


# --- SwitchAudioSource --------------------------------------------------------------------


def test_switchaudiosource_knows_one_device(scratch):
    _, env, _ = scratch
    for args in (["-c", "-t", "input"], ["-c", "-t", "output"], ["-a", "-t", "input"],
                 ["-a", "-t", "output"], ["-c"], ["-a"]):
        out = run("SwitchAudioSource", *args, env=env)
        assert (out.returncode, out.stdout) == (0, "default\n"), args
    assert run("SwitchAudioSource", "-s", "default", "-t", "output", env=env).returncode == 0
    other = run("SwitchAudioSource", "-s", "MacBook Pro Speakers", "-t", "output", env=env)
    assert other.returncode == 1
    assert "sound settings" in other.stderr
    assert run("SwitchAudioSource", env=env).returncode == 64
    assert run("SwitchAudioSource", "-x", env=env).returncode == 64


# --- afplay -------------------------------------------------------------------------------


def test_afplay_takes_the_first_player_that_plays(scratch):
    fakes, env, tmp = scratch
    sound = tmp / "done.wav"
    sound.write_bytes(b"RIFF")
    fake(fakes, "pw-play", "exit 0")
    fake(fakes, "paplay", "exit 0")
    assert run("afplay", str(sound), env=env).returncode == 0
    assert calls(tmp) == [f"pw-play {sound}"]


def test_afplay_moves_on_when_a_player_fails(scratch):
    fakes, env, tmp = scratch
    sound = tmp / "done.wav"
    sound.write_bytes(b"RIFF")
    fake(fakes, "pw-play", "exit 1")       # installed, but no PipeWire to play to
    fake(fakes, "paplay", "exit 0")
    assert run("afplay", str(sound), env=env).returncode == 0
    assert calls(tmp) == [f"pw-play {sound}", f"paplay {sound}"]


def test_afplay_passes_a_volume_in_each_players_own_scale(scratch):
    fakes, env, tmp = scratch
    sound = tmp / "done.wav"
    sound.write_bytes(b"RIFF")
    fake(fakes, "pw-play", "exit 1")
    fake(fakes, "paplay", "exit 1")
    fake(fakes, "ffplay", "exit 0")
    assert run("afplay", "-v", "0.5", str(sound), env=env).returncode == 0
    said = calls(tmp)
    assert said[0] == f"pw-play --volume 0.5 {sound}"
    assert said[1] == f"paplay --volume 32768 {sound}"
    assert said[2] == f"ffplay -nodisp -autoexit -loglevel quiet -volume 50 {sound}"


def test_afplay_says_when_nothing_could_play(scratch):
    fakes, env, tmp = scratch
    sound = tmp / "done.wav"
    sound.write_bytes(b"RIFF")
    hide(fakes, "pw-play", "paplay", "ffplay", "aplay")
    out = run("afplay", str(sound), env=env)
    assert out.returncode == 1
    assert "nothing here could play" in out.stderr
    missing = run("afplay", str(tmp / "absent.wav"), env=env)
    assert missing.returncode == 2
    assert run("afplay", env=env).returncode == 64
    assert run("afplay", "--nope", str(sound), env=env).returncode == 64


# --- pbcopy and pbpaste -------------------------------------------------------------------


def test_clipboard_on_wayland(scratch):
    fakes, env, tmp = scratch
    fake(fakes, "wl-copy", f'cat > "{tmp}/clip"')
    fake(fakes, "wl-paste", f'cat "{tmp}/clip"')
    fake(fakes, "xclip", "exit 9")
    way = {**env, "WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}
    assert run("pbcopy", env=way, text="a session id").returncode == 0
    out = run("pbpaste", env=way)
    assert (out.returncode, out.stdout) == (0, "a session id")
    assert calls(tmp) == ["wl-copy ", "wl-paste --no-newline"]


def test_clipboard_on_x11(scratch):
    fakes, env, tmp = scratch
    fake(fakes, "wl-copy", "exit 9")       # there, but no Wayland session to talk to
    fake(fakes, "xclip", f'case "$*" in *-in*) cat > "{tmp}/clip" ;; *) cat "{tmp}/clip" ;; esac')
    x11 = {**env, "DISPLAY": ":0"}
    assert run("pbcopy", env=x11, text="copied").returncode == 0
    out = run("pbpaste", env=x11)
    assert (out.returncode, out.stdout) == (0, "copied")
    assert calls(tmp) == ["xclip -selection clipboard -in", "xclip -selection clipboard -out"]


def test_clipboard_falls_back_to_tmux(scratch):
    """Gaming Mode and an ssh session have no display: inside tmux the text
    still goes somewhere a paste can reach."""
    fakes, env, tmp = scratch
    fake(fakes, "tmux", f'case "$1" in load-buffer) cat > "{tmp}/clip" ;; save-buffer) cat "{tmp}/clip" ;; esac')
    inside = {**env, "TMUX": "/tmp/tmux-1000/default,1,0"}
    assert run("pbcopy", env=inside, text="kept").returncode == 0
    out = run("pbpaste", env=inside)
    assert (out.returncode, out.stdout) == (0, "kept")
    assert calls(tmp) == ["tmux load-buffer -", "tmux save-buffer -"]


def test_clipboard_says_when_there_is_none(scratch):
    _, env, _ = scratch
    copied = run("pbcopy", env=env, text="lost")
    assert copied.returncode == 1
    assert "no clipboard here" in copied.stderr
    pasted = run("pbpaste", env=env)
    assert (pasted.returncode, pasted.stdout) == (1, "")
    assert "no clipboard here" in pasted.stderr
