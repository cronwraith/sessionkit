# Steam Deck: Session Kit on Linux

Session Kit is written for a Mac. This page installs it on a Steam Deck, in a
distrobox box, and says what is different there. The same installer runs on any
Debian, Ubuntu or Arch system; the Deck is the one this page walks through.

**NOT YET** on a real Deck. The installer ran from an empty account to a green
doctor in the Debian 13 image this page uses for the box, started with Docker,
and in an Ubuntu 24.04 container, with PipeWire and a virtual sound card.
Nothing here has run on SteamOS, under distrobox or systemd, or with a real
microphone and speaker. [What is not tested](#what-is-not-tested) lists each
gap.

## What you need

- A Steam Deck on SteamOS 3.5 or later, in Desktop Mode, with Konsole open.
  SteamOS 3.5 and later ship distrobox.
- About 4 GB free in your home folder: 1 GB of speech models, and the kit.
- A Claude account, to sign in to Claude Code.

## 1. Make the box

SteamOS's own system is read-only, so the kit lives in a box: a Debian 13
system that shares your home folder. Run this on the Deck itself:

```bash
distrobox create --name sessionkit --image quay.io/toolbx-images/debian-toolbox:13
distrobox enter sessionkit
```

Every command after this one runs inside the box, unless it says "on the host".
The prompt names the box when you are in it.

## 2. Get the port

```bash
sudo apt-get update
sudo apt-get install -y git
git clone --branch steam-deck-port https://github.com/cronwraith/sessionkit ~/sessionkit
```

Keep this folder. The kit is built from it, and `sessionkit doctor` runs its
checker.

## 3. Run the installer

Look first. This only reads, and prints the command that adds each missing
thing:

```bash
bash ~/sessionkit/linux/install.sh --check
```

Then install. It lists its steps, in order, and asks before it changes
anything:

```bash
bash ~/sessionkit/linux/install.sh
```

Its steps:

1. **System packages**, with `sudo apt-get`: tmux, ffmpeg, notmuch, neomutt, jq,
   PortAudio, the PipeWire tools and `pipewire-alsa`. This is the one step that
   uses sudo.
2. **tmux 3.7**, from Debian's backports: the sidebar needs it.
3. **uv** and **Claude Code**, each with its own installer.
4. **The kit**, built here: the family packages are fetched from PyPI by
   checksum, patched (`linux/patches`), and installed with this checkout's kit.
5. **Stand-ins** into `~/.local/bin`: `launchctl`, `afplay`, `pbcopy`,
   `pbpaste`, `SwitchAudioSource`, and the keeper's device watcher.
6. **One line in `~/.bashrc`**, which reads
   `~/.config/sessionkit-linux/shell.sh`: the kit's commands first on the PATH,
   and `PAGER=less`.
7. **The Claude Code plugins.**
8. **The speech server**: its own venv, about 1 GB of models, and its job.
9. **The ears services**, by the ears' own installer.
10. **`sessionkit setup`** and **the mail hooks**.
11. **The login unit**: `~/.config/systemd/user/sessionkit.service`.

A step that fails stops the run and says so. Fix what it names and run the
installer again: it goes on from where it stopped. To leave the speech server
and the ears out, add `--no-speech`.

## 4. Turn the login unit on

The jobs must come back after a restart. The installer writes the unit and
tries to turn it on through distrobox. When it could not, its last screen says
so, and you run this **on the host**, not in the box:

```bash
systemctl --user daemon-reload
systemctl --user enable --now sessionkit.service
```

## 5. Your first session

Open a new terminal in the box, so the new commands are on your PATH:

```bash
distrobox enter sessionkit
```

Sign in to Claude Code once, with `/login`, then quit it:

```bash
claude
```

Then start your first session:

```bash
session start
```

The ears are off after an install. To be heard, set `"listen": true` in
`~/.sessionkit/voice/settings/ears.json`, then say "hey claude".

## What is different on Linux

| On a Mac | On Linux |
|---|---|
| launchd runs the jobs | `~/.local/bin/launchctl`, a stand-in with a supervisor of its own. It reads the same plists in `~/Library/LaunchAgents` |
| mlx-audio is the speech server | `linux/speech/speech_server.py`: Parakeet for hearing, Kokoro for speaking, on the CPU, on the same port 8890 |
| The keeper watches CoreAudio | A watcher that reports one device, `default`: the microphone and speaker your sound settings choose |
| The pager wakes on kqueue | It wakes on inotify (a patch) |
| Homebrew installs the tools | The box's `apt-get` |
| `brew upgrade` updates tmux | Debian backports |

The jobs are still called launchd jobs by the kit's own commands, and
`sessionkit service list` shows them as it does on a Mac.

### One home folder, two systems

The box shares your home folder with SteamOS. So `~/.local/bin`,
`~/.sessionkit`, `~/.claude` and `~/Library/LaunchAgents` are the same files on
both sides. The programs the kit needs (tmux 3.7, notmuch, PortAudio) are only
in the box.

- **Run the kit's commands in the box.** On the host they are on the PATH too,
  and most will fail for want of a library.
- **The supervisor starts only in the box.** The installer notes the box's name
  in `~/.config/sessionkit-linux/box`, and `launchctl` refuses to start a
  supervisor anywhere else. Asking (`launchctl list`) works from both sides.

## What does not work on Linux

- **Voice clones** and **source separation**: the speech server answers 501
  for both. The built-in Kokoro voices work.
- **The `--apple` speech engine**, OCR and the dock app: they are macOS
  programs.
- **The sound engine** of the busy sounds. The sounds themselves play, through
  `afplay`'s stand-in.
- **Picking a device by name.** The kit sees one input and one output,
  `default`. Choose the microphone and the speaker in the system's sound
  settings.
- **The sidebar**, where tmux is older than 3.7 and there is no newer one to
  install (Ubuntu 24.04).
- **The mail puller** (`message pull agent`), which is opt-in on a Mac too.

## Check and fix

```bash
sessionkit doctor
```

It runs the installer's check, then its own rows, and prints a command under
each missing row.

| What you see | Look at |
|---|---|
| No job runs after a restart | `launchctl supervisor status`. Start them now with `launchctl supervisor start`, then turn the [login unit](#4-turn-the-login-unit-on) on |
| One job is down | `launchctl list`, then `launchctl print gui/$(id -u)/LABEL`. Each job's log is named in its plist |
| A job keeps restarting | `tail ~/.local/state/sessionkit-linux/launchd.log` |
| The speech server does not answer | `tail ~/.local/state/sessionkit-linux/speech.log` |
| `mouth devices` shows no output | The box cannot reach the sound server. In the box, `pactl info` must answer, and `pipewire-alsa` must be installed |
| The mouth stops with `DeviceLost` | Set `PIPEWIRE_LATENCY=1024/48000` in `~/.config/sessionkit-linux/environment`, then `launchctl kickstart -k gui/$(id -u)/dev.sessionkit.voice.ears-mouth` |
| The ears hear the mouth | Use a headset, or load PipeWire's echo-cancel module |
| `pager` opens `less` | That shell has `/usr/bin` before `~/.local/bin`. Open a new terminal |
| `git log` or `man` runs the mail pager | `PAGER` is not set in that shell. Open a new terminal |

Lines of the form `KEY=VALUE` in `~/.config/sessionkit-linux/environment` are
given to every job, as `launchctl setenv` does on a Mac.

## Update

```bash
git -C ~/sessionkit pull
bash ~/sessionkit/linux/install.sh
```

The installer sees that the checkout changed, builds the kit again and
restarts the jobs that run.

## Remove

In the box, stop the jobs and the supervisor, then remove what the installer
added. Your mail, settings and session records under `~/.sessionkit` stay.

```bash
ears services uninstall
launchctl supervisor stop
uv tool uninstall sessionkit
rm -rf ~/.local/share/sessionkit-linux ~/.local/state/sessionkit-linux ~/.config/sessionkit-linux ~/.cache/sessionkit-linux
rm -f ~/.local/bin/launchctl ~/.local/bin/afplay ~/.local/bin/pbcopy ~/.local/bin/pbpaste ~/.local/bin/SwitchAudioSource
rm -f ~/Library/LaunchAgents/dev.sessionkit.linux.speech.plist
```

On the host, turn the login unit off and remove the box:

```bash
systemctl --user disable --now sessionkit.service
rm -f ~/.config/systemd/user/sessionkit.service
distrobox rm --force sessionkit
```

The line in `~/.bashrc` reads a file that is gone now, and does nothing. Delete
it when you like.

## What is not tested

Tested, in the Debian 13 image the box uses (started with Docker, sharing the
host's PipeWire as distrobox does) and in an Ubuntu 24.04 container:

- The installer, from an empty account to a green `sessionkit doctor`, with
  tmux 3.7c from backports.
- Every job loading under the stand-in: the voice jobs, the speech server, the
  Settings app, the pane-state agent and a seat agent.
- The pager waking on new mail.
- The mouth speaking and the ears hearing from inside the box, through the
  host's PipeWire, over a virtual sound card.
- A spoken "hey claude" reaching the `heard` box as mail.
- `launchctl` from the host's side of the shared home folder: it lists the
  box's jobs, and refuses to start a supervisor there.
- `sessionview` starting on tmux 3.7c. Nobody looked at the sidebar it drew.

Not tested anywhere yet:

- SteamOS and distrobox itself. The box was made with Docker.
- The login unit: neither container has systemd.
- A real microphone and a real speaker, and whether the ears hear the mouth.
- Speech speed on the Deck's CPU.
- A real Claude Code session: `session start`, the seat, and a spoken line
  waking the agent. The containers had a stand-in for Claude Code.
- The plugin install and the ears' model download: both come from GitHub,
  which the containers could not reach. The model was put in place by hand.
- The start time Claude Code writes for a session on Linux (`procStart`). The
  patch reads the two forms it could be.
- The phone bot and calls: they need a Delta Chat account.

## How the port is laid out

Everything is in the `linux` folder of the repository. The Mac's `install.sh`
is not changed.

- `linux/install.sh`: the installer and its `--check`.
- `linux/patches`: the changes to the family packages, as patch files, and
  `SOURCES`, the PyPI archive each applies to, by checksum.
- `linux/build-patched.sh`: fetches, patches and builds them.
- `linux/bin`: the stand-ins.
- `linux/input-watch`: the keeper's device watcher.
- `linux/speech`: the speech server, its pinned requirements, its models'
  checksums and their fetcher.
- `tests/linux`: the tests for all of it.
