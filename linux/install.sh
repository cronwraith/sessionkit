#!/usr/bin/env bash
# Session Kit's installer for Linux: the Steam Deck port.
#
#   bash linux/install.sh [--yes] [--check] [--no-speech] [--agent NAME] [--help]
#
# Run it from a checkout of the port, as yourself, inside the system the kit
# will live in. On a Steam Deck that is a distrobox box (docs/steam-deck.md):
# SteamOS itself is read-only and has no package manager to use.
#
# It checks this system, lists what it will do, in order, and asks before it
# changes anything. With --check it is the kit's doctor on Linux: the same
# checks, the command that adds each missing thing, nothing installed and
# nothing asked. The question reads /dev/tty, never stdin.
#
# What differs from the Mac's install.sh, and why:
#
# - The family packages are built here from their PyPI sources with the
#   patches in linux/patches, and installed beside this checkout's kit
#   (linux/build-patched.sh). PyPI's own builds are macOS only in places.
# - launchd, a few macOS commands and the keeper's device watcher get
#   stand-ins (linux/bin, linux/input-watch).
# - The speech server is linux/speech: ONNX models on the CPU, on the port
#   where the Mac runs mlx-audio.
# - System packages need the system's package manager, so this one step runs
#   sudo. Every other step runs as you.
#
# The whole script is functions, and its last lines call main: only when it
# is run, so a test can read it in with `source` and call one function.
#
# shellcheck disable=SC2329 # each do_STEP and row_STEP runs by name

set -o pipefail

# --- Each decision is one constant ------------------------------------------

KIT_PYTHON=3.14
TMUX_MIN=3.7
SPEECH_PORT=8890
SPEECH_PROBE_URL=http://127.0.0.1:$SPEECH_PORT/v1/models
SPEECH_LABEL=dev.sessionkit.linux.speech
# How long the speech server may take to answer after its job starts: it loads
# two models, about 1 GB, from disk.
SPEECH_WAIT_S=180
AGENT=claude
MARKETPLACE=sessionkit/sessionkit
PLUGIN=sessionkit@sessionkit
# `sessionkit setup` exits 4 when the operator is set and mail steps are left
# for you: a success for this installer, as for the Mac's.
SETUP_STEPS_LEFT=4
UNIT=sessionkit.service
# The line a stand-in carries, so a file of the same name that is not ours is
# never overwritten.
MARK='sessionkit-linux stand-in'
UV_INSTALLER_URL=https://astral.sh/uv/install.sh
CLAUDE_INSTALLER_URL=https://claude.ai/install.sh
# The models and the speech venv take about 1.6 GB, the kit about 1 GB.
DISK_NEED_GB=4

EXIT_OK=0
EXIT_FAILED=1
EXIT_USAGE=2
EXIT_REFUSED=3
EXIT_DECLINED=4
EXIT_MISSING=1

# The steps, in the order they run. Each has row_STEP (prints its row and
# returns 0 when there is nothing to do) and do_STEP.
STEPS=(packages tmux uv claude kit standins shell plugins ears speech voice setup hooks unit)

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(dirname "$HERE")
BIN=$HOME/.local/bin
SHARE=$HOME/.local/share/sessionkit-linux
CONFIG=$HOME/.config/sessionkit-linux
STATE=$HOME/.local/state/sessionkit-linux
AGENTS=$HOME/Library/LaunchAgents
SPEECH_HOME=$SHARE/speech
# The kit's service file for the speech job: `sessionkit service` reads it.
SPEECH_SERVICE=$HOME/.sessionkit/linux/services/speech.json
WATCH_DST=$HOME/.cache/ears/run/input-watch
UNIT_PATH=$HOME/.config/systemd/user/$UNIT

# --- Output -------------------------------------------------------------------

setup_colors() {
    if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then
        BOLD=$'\033[1m' GREEN=$'\033[32m' YELLOW=$'\033[33m' RESET=$'\033[0m'
    else
        BOLD="" GREEN="" YELLOW="" RESET=""
    fi
}
say() { printf '%s\n' "$*"; }
found() { printf '%s' "${GREEN}$*${RESET}"; }
missing() { printf '%s' "${YELLOW}$*${RESET}"; }
tildify() { case "$1" in "$HOME"/*) printf '~%s' "${1#"$HOME"}" ;; *) printf '%s' "$1" ;; esac; }
REMEDY="    → "
REMEDY_MORE="      "
NOTE="   "

usage() {
    cat <<EOF
Session Kit's installer for Linux (the Steam Deck port).

    bash linux/install.sh [--yes] [--check] [--no-speech] [--agent NAME]

It checks this system, lists what it will install, in order, and asks
before it installs anything. Run it inside the box on a Steam Deck.

    -y, --yes      install without the question (the list is still printed)
    --check        check only: what is missing, and the command that adds
                   each thing. Installs nothing, asks nothing
    --no-speech    leave out the speech server and the ears
    --agent NAME   the seat that speaking wakes (default: $AGENT)
    -h, --help     this text

Exits: 0 done, or nothing to do; 1 a step failed; 2 usage; 3 refused
(not Linux, root, no terminal for the question); 4 you said no.
With --check: 0 nothing is missing; 1 something is missing.
EOF
}

# --- Flags ----------------------------------------------------------------------

parse_args() {
    YES=no CHECK=no SPEECH=yes
    while (($#)); do
        case "$1" in
            -y | --yes) YES=yes ;;
            --check) CHECK=yes ;;
            --no-speech) SPEECH=no ;;
            --agent)
                [[ -n "${2:-}" ]] || { say "install.sh: --agent needs a name." >&2; exit "$EXIT_USAGE"; }
                AGENT=$2
                shift
                ;;
            -h | --help) usage; exit "$EXIT_OK" ;;
            *)
                say "install.sh: unknown option $1 (--help lists them)." >&2
                exit "$EXIT_USAGE"
                ;;
        esac
        shift
    done
    if [[ "$CHECK" == yes && "$YES" == yes ]]; then
        say "install.sh: --check installs nothing, so --yes does not go with it." >&2
        exit "$EXIT_USAGE"
    fi
    if [[ ! "$AGENT" =~ ^[a-z0-9][a-z0-9._-]*$ ]]; then
        say "install.sh: --agent $AGENT is not a seat name (lower case letters, digits, . _ -)." >&2
        exit "$EXIT_USAGE"
    fi
}

refuse_early() {
    if [[ "$(uname -s)" != Linux ]]; then
        say "install.sh: this is the Linux installer and this is $(uname -s). On a Mac, run the install.sh at the top of the repository." >&2
        exit "$EXIT_REFUSED"
    fi
    if ((EUID == 0)); then
        say "install.sh: do not run this as root. The kit installs for one account: run it as yourself, and it asks sudo for the one step that needs it." >&2
        exit "$EXIT_REFUSED"
    fi
    if [[ ! -f "$REPO/pyproject.toml" || ! -d "$HERE/patches" ]]; then
        say "install.sh: $HERE is not inside a checkout of the port (no pyproject.toml beside it)." >&2
        exit "$EXIT_REFUSED"
    fi
}

# --- Small probes ---------------------------------------------------------------

tty_available() { (exec </dev/tty) 2>/dev/null; }

# NAME where the kit's own commands are, then anywhere on PATH. The folder
# first: Debian has a /usr/bin/pager that is not the kit's.
kit_tool() {
    if [[ -x "$BIN/$1" ]]; then
        printf '%s' "$BIN/$1"
    else
        command -v "$1" 2>/dev/null
    fi
}

# The box this runs in: distrobox names it; podman writes it down.
box_name() {
    if [[ -n "${CONTAINER_ID:-}" ]]; then
        printf '%s' "$CONTAINER_ID"
    elif [[ -r /run/.containerenv ]]; then
        sed -n 's/^name="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' /run/.containerenv | head -1
    fi
}

os_field() {
    (
        # shellcheck source=/dev/null
        . /etc/os-release 2>/dev/null && eval "printf '%s' \"\${$1:-}\""
    )
}

package_manager() {
    local m
    for m in apt-get pacman dnf; do
        if command -v "$m" >/dev/null 2>&1; then
            printf '%s' "$m"
            return 0
        fi
    done
    return 1
}

# Is A a version at or above B? Leading numbers only: "3.7c" is 3.7.
version_at_least() {
    local a b
    a=$(sed -E 's/^[^0-9]*([0-9]+(\.[0-9]+)*).*/\1/' <<<"$1")
    b=$2
    [[ "$(printf '%s\n%s\n' "$b" "$a" | sort -V | head -1)" == "$b" ]]
}

tmux_version() { tmux -V 2>/dev/null | awk '{print $2}'; }

# ldconfig is in /sbin, which is not on every account's PATH.
have_lib() {
    local tool
    for tool in ldconfig /sbin/ldconfig /usr/sbin/ldconfig; do
        if command -v "$tool" >/dev/null 2>&1; then
            "$tool" -p 2>/dev/null | grep -q "$1"
            return
        fi
    done
    compgen -G "/usr/lib*/$1" >/dev/null || compgen -G "/usr/lib/*/$1" >/dev/null
}

# The ALSA name `default` reaches the sound server when a bridge is set up.
# A desktop system has one; a fresh box has none.
alsa_bridged() {
    compgen -G '/etc/alsa/conf.d/*pipewire-default*' >/dev/null ||
        compgen -G '/etc/alsa/conf.d/99-pulse*.conf' >/dev/null ||
        compgen -G '/usr/share/alsa/alsa.conf.d/99-pipewire-default*' >/dev/null ||
        [[ -r /etc/asound.conf || -r "$HOME/.asoundrc" ]]
}

run_sudo() {
    if ((EUID == 0)); then
        "$@"
    elif sudo -n true 2>/dev/null; then
        sudo "$@"
    elif tty_available; then
        sudo "$@" # sudo asks for the password at the terminal itself
    else
        say "install.sh: this step needs sudo, and there is no terminal to ask for the password." >&2
        return 1
    fi
}

kit_python() {
    local uv dir
    uv=$(kit_tool uv) || return 1
    dir=$("$uv" tool dir 2>/dev/null </dev/null) || return 1
    [[ -x "$dir/sessionkit/bin/python" ]] || return 1
    printf '%s' "$dir/sessionkit/bin/python"
}

# One number for everything the kit step builds from: this checkout's kit and
# the patches. A change to either puts the kit step back in the list.
kit_stamp() {
    (
        cd "$REPO" || exit 1
        {
            cat pyproject.toml
            find src linux/patches -type f ! -name '*.pyc' -print0 | sort -z | xargs -0 sha256sum
        } | sha256sum | cut -d' ' -f1
    )
}

speech_answers() {
    [[ "$(curl -fsS --noproxy 127.0.0.1 -m 3 -o /dev/null -w '%{http_code}' "$SPEECH_PROBE_URL" 2>/dev/null </dev/null)" == 200 ]]
}

launchctl_pid() {
    "$BIN/launchctl" list 2>/dev/null </dev/null | awk -F'\t' -v l="$1" '$3 == l { print $1 }'
}

have_systemd_user() { command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; }

# --- The rows: each prints one, and returns 0 when its step has nothing to do --

# What this system needs from its package manager, as "probe:apt:pacman:dnf".
# A probe is a command, lib:NAME, or one of the two words handled below.
PACKAGES=(
    "tmux:tmux:tmux:tmux"
    "ffmpeg:ffmpeg:ffmpeg:ffmpeg-free"
    "notmuch:notmuch:notmuch:notmuch"
    "neomutt:neomutt:neomutt:neomutt"
    "jq:jq:jq:jq"
    "git:git:git:git"
    "curl:curl ca-certificates:curl:curl"
    "patch:patch:patch:patch"
    "python3:python3:python:python3"
    "lsof:lsof:lsof:lsof"
    "pgrep:procps:procps-ng:procps-ng"
    "ssh-agent:openssh-client:openssh:openssh-clients"
    "lib:libportaudio.so.2:libportaudio2:portaudio:portaudio"
    "player:pipewire-bin pulseaudio-utils:pipewire libpulse:pipewire-utils pulseaudio-utils"
    "clipboard:wl-clipboard xclip:wl-clipboard xclip:wl-clipboard xclip"
    "bridge:pipewire-alsa:pipewire-alsa:pipewire-alsa"
)

row_packages() {
    local entry probe rest names manager column
    manager=$(package_manager) || manager=""
    case "$manager" in apt-get) column=1 ;; pacman) column=2 ;; dnf) column=3 ;; *) column=1 ;; esac
    MISSING_NAMES=() MISSING_PACKAGES=()
    for entry in "${PACKAGES[@]}"; do
        probe=${entry%%:*} rest=${entry#*:}
        case "$probe" in
            lib)
                probe="lib:${rest%%:*}" rest=${rest#*:}
                have_lib "${probe#lib:}" && continue
                ;;
            player) command -v pw-play >/dev/null 2>&1 || command -v paplay >/dev/null 2>&1 && continue ;;
            clipboard) command -v wl-copy >/dev/null 2>&1 || command -v xclip >/dev/null 2>&1 && continue ;;
            # Only a box needs the bridge added: a desktop system has its own.
            bridge) [[ -z "$BOX" ]] || alsa_bridged && continue ;;
            *) command -v "$probe" >/dev/null 2>&1 && continue ;;
        esac
        names=$(cut -d: -f"$column" <<<"$rest")
        MISSING_NAMES+=("$probe")
        # shellcheck disable=SC2206 # one entry can name two packages
        MISSING_PACKAGES+=($names)
    done
    if ((${#MISSING_NAMES[@]} == 0)); then
        say "📦 System packages: $(found found)"
        return 0
    fi
    say "📦 System packages: $(missing missing): ${MISSING_NAMES[*]}"
    return 1
}

fix_packages() {
    case "$(package_manager)" in
        apt-get) say "${REMEDY}sudo apt-get update && sudo apt-get install -y ${MISSING_PACKAGES[*]}" ;;
        pacman) say "${REMEDY}sudo pacman -S --needed ${MISSING_PACKAGES[*]}" ;;
        dnf) say "${REMEDY}sudo dnf install -y ${MISSING_PACKAGES[*]}" ;;
        *) say "${REMEDY}install with this system's package manager: ${MISSING_PACKAGES[*]}" ;;
    esac
}

do_packages() {
    case "$(package_manager)" in
        apt-get)
            run_sudo apt-get update </dev/null || return 1
            run_sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${MISSING_PACKAGES[@]}" </dev/null
            ;;
        pacman) run_sudo pacman -S --needed --noconfirm "${MISSING_PACKAGES[@]}" </dev/null ;;
        dnf) run_sudo dnf install -y "${MISSING_PACKAGES[@]}" </dev/null ;;
        *)
            say "install.sh: no apt-get, pacman or dnf here. Install these yourself, then run this again: ${MISSING_PACKAGES[*]}" >&2
            return 1
            ;;
    esac
}

# The sidebar needs tmux $TMUX_MIN. Debian has it in backports; where no newer
# tmux can be had, the row is a warning and the install goes on.
tmux_backports() {
    [[ "$(os_field ID)" == debian && -n "$(os_field VERSION_CODENAME)" ]] && command -v apt-get >/dev/null 2>&1
}

row_tmux() {
    local v
    TMUX_WARN=""
    v=$(tmux_version)
    if [[ -z "$v" ]]; then
        say "🪟 tmux $TMUX_MIN or newer: $(missing "no tmux yet")"
        # Where backports can bring $TMUX_MIN the step is listed, and looks
        # again once the packages step has installed this system's tmux.
        if tmux_backports; then return 1; fi
        return 0
    fi
    if version_at_least "$v" "$TMUX_MIN"; then
        say "🪟 tmux $TMUX_MIN or newer: $(found found), $v"
        return 0
    fi
    if tmux_backports; then
        say "🪟 tmux $TMUX_MIN or newer: $(missing "tmux is $v")"
        return 1
    fi
    TMUX_WARN="tmux is $v and the sidebar needs $TMUX_MIN: this system's packages have none newer"
    say "🪟 tmux $TMUX_MIN or newer: tmux is $v (the sidebar will not start; the rest works)"
    return 0
}

fix_tmux() {
    local code
    code=$(os_field VERSION_CODENAME)
    say "${REMEDY}echo 'deb http://deb.debian.org/debian $code-backports main' | sudo tee /etc/apt/sources.list.d/backports.list"
    say "${REMEDY}sudo apt-get update && sudo apt-get install -y -t $code-backports tmux"
}

do_tmux() {
    local code list=/etc/apt/sources.list.d/sessionkit-backports.list
    code=$(os_field VERSION_CODENAME)
    if ! grep -rqs "$code-backports" /etc/apt/sources.list /etc/apt/sources.list.d 2>/dev/null; then
        printf 'deb http://deb.debian.org/debian %s-backports main\n' "$code" | run_sudo tee "$list" >/dev/null || return 1
    fi
    run_sudo apt-get update </dev/null || return 1
    run_sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y -t "$code-backports" tmux </dev/null || return 1
    version_at_least "$(tmux_version)" "$TMUX_MIN"
}

row_uv() {
    local uv
    if uv=$(kit_tool uv) && [[ -n "$uv" ]]; then
        say "🐍 uv: $(found found), $("$uv" --version 2>/dev/null </dev/null | awk '{print $2}')"
        return 0
    fi
    say "🐍 uv: $(missing missing)"
    return 1
}
fix_uv() { say "${REMEDY}curl -LsSf $UV_INSTALLER_URL | sh"; }
do_uv() {
    curl -LsSf "$UV_INSTALLER_URL" </dev/null | sh || return 1
    [[ -x "$BIN/uv" ]]
}

row_claude() {
    local claude
    if claude=$(kit_tool claude) && [[ -n "$claude" ]]; then
        say "🤖 Claude Code: $(found found), $("$claude" --version 2>/dev/null </dev/null | awk '{print $1}')"
        return 0
    fi
    say "🤖 Claude Code: $(missing missing)"
    return 1
}
fix_claude() { say "${REMEDY}curl -fsSL $CLAUDE_INSTALLER_URL | bash"; }
do_claude() { curl -fsSL "$CLAUDE_INSTALLER_URL" </dev/null | bash; }

# The kit is here when uv lists it, it was built from this checkout as it is
# now, and the mail detector is the patched one.
row_kit() {
    local uv py listed="" have=""
    KIT_WHY=""
    if uv=$(kit_tool uv) && [[ -n "$uv" ]]; then
        listed=$("$uv" tool list 2>/dev/null </dev/null | grep '^sessionkit v' | head -1)
    fi
    if [[ -z "$listed" ]]; then
        say "🧰 Session Kit, with the Linux patches: $(missing missing)"
        return 1
    fi
    [[ -r "$SHARE/kit.stamp" ]] && have=$(<"$SHARE/kit.stamp")
    if ! py=$(kit_python) || ! "$py" -c 'import sys; from sessionmail import _detect; sys.exit(0 if hasattr(_detect, "watch_kind") else 1)' 2>/dev/null </dev/null; then
        KIT_WHY="installed without the Linux patches"
    elif [[ "$have" != "$(kit_stamp)" ]]; then
        KIT_WHY="this checkout has changed since it was installed"
    fi
    if [[ -n "$KIT_WHY" ]]; then
        say "🧰 Session Kit, with the Linux patches: $(missing "$KIT_WHY") (${listed#sessionkit v})"
        return 1
    fi
    say "🧰 Session Kit, with the Linux patches: $(found found), ${listed#sessionkit v}"
    return 0
}
fix_kit() {
    say "${REMEDY}bash $(tildify "$HERE")/install.sh"
    say "${REMEDY_MORE}it builds the patched packages (linux/build-patched.sh) and installs"
    say "${REMEDY_MORE}them with this checkout's kit: uv tool install . --with each wheel"
}
do_kit() {
    local uv wheels=() wheel args=()
    uv=$(kit_tool uv) || return 1
    export PATH="$BIN:$PATH"
    mapfile -t wheels < <(bash "$HERE/build-patched.sh" </dev/null) || return 1
    ((${#wheels[@]} > 0)) || return 1
    for wheel in "${wheels[@]}"; do
        [[ -f "$wheel" ]] || { say "install.sh: build-patched.sh named a wheel that is not there: $wheel" >&2; return 1; }
        args+=(--with "$wheel")
    done
    # --reinstall: uv would keep an installed package of the same version, and
    # the patched builds carry the versions PyPI's do.
    "$uv" tool install --python "$KIT_PYTHON" --force --reinstall "$REPO" "${args[@]}" </dev/null || return 1
    mkdir -p "$SHARE" && kit_stamp >"$SHARE/kit.stamp" || return 1
    # The install brought the keeper's Swift source back, newer than our
    # watcher: make ours the newer again before any keeper starts.
    [[ -e "$WATCH_DST" ]] && touch "$WATCH_DST"
    restart_jobs
}

# After the kit is installed over a running one, its jobs still run the old
# code: restart each that runs. The speech server has its own venv and stays.
restart_jobs() {
    local pid label
    [[ -x "$BIN/launchctl" ]] || return 0
    "$BIN/launchctl" supervisor status >/dev/null 2>&1 </dev/null || return 0
    while IFS=$'\t' read -r pid _ label; do
        [[ "$pid" =~ ^[0-9]+$ && "$label" != "$SPEECH_LABEL" ]] || continue
        if "$BIN/launchctl" kickstart -k "gui/$UID/$label" </dev/null >/dev/null 2>&1; then
            say "🔁 restarted $label"
        fi
    done < <("$BIN/launchctl" list 2>/dev/null </dev/null)
    return 0
}

# The stand-ins: launchctl and the macOS commands in ~/.local/bin, the
# keeper's device watcher where the keeper looks, and two notes for the
# doctor and the supervisor (where this checkout is, which box this is).
standin_files() {
    local f
    for f in "$HERE"/bin/*; do
        printf '%s\t%s\n' "$f" "$BIN/$(basename "$f")"
    done
    printf '%s\t%s\n' "$HERE/input-watch" "$WATCH_DST"
}

row_standins() {
    local src dst stale=() foreign=() swift py
    STANDIN_FOREIGN=()
    while IFS=$'\t' read -r src dst; do
        if [[ -e "$dst" ]] && ! cmp -s "$src" "$dst" && ! grep -q "$MARK" "$dst" 2>/dev/null; then
            foreign+=("$dst")
        elif ! cmp -s "$src" "$dst" || [[ ! -x "$dst" ]]; then
            stale+=("$(basename "$dst")")
        fi
    done < <(standin_files)
    STANDIN_FOREIGN=("${foreign[@]}")
    # The keeper builds its own watcher when the Swift source is newer than
    # the one in place: ours must be the newer, after every install of the kit.
    if py=$(kit_python); then
        swift=$("$py" -c 'import ears, os; print(os.path.join(os.path.dirname(ears.__file__), "_keeper", "input-watch.swift"))' 2>/dev/null </dev/null)
        [[ -n "$swift" && -e "$swift" && -e "$WATCH_DST" && ! "$WATCH_DST" -nt "$swift" ]] && stale+=("input-watch (older than the kit)")
    fi
    [[ "$(cat "$CONFIG/source" 2>/dev/null)" == "$REPO" ]] || stale+=("the note of where this checkout is")
    [[ "$(cat "$CONFIG/box" 2>/dev/null)" == "$BOX" ]] || stale+=("the note of which box this is")
    if ((${#foreign[@]})); then
        say "🧩 Stand-ins (launchctl, afplay, pbcopy, device watcher): $(missing "in the way"): ${foreign[*]}"
        return 1
    fi
    if ((${#stale[@]})); then
        say "🧩 Stand-ins (launchctl, afplay, pbcopy, device watcher): $(missing missing): ${stale[*]}"
        return 1
    fi
    say "🧩 Stand-ins (launchctl, afplay, pbcopy, device watcher): $(found found)"
    return 0
}
fix_standins() {
    if ((${#STANDIN_FOREIGN[@]})); then
        say "${REMEDY}move away the files named above: they are not this port's, and it will not overwrite them"
    fi
    say "${REMEDY}bash $(tildify "$HERE")/install.sh"
}
do_standins() {
    local src dst
    if ((${#STANDIN_FOREIGN[@]})); then
        say "install.sh: not overwriting ${STANDIN_FOREIGN[*]}: not this port's. Move them away and run this again." >&2
        return 1
    fi
    mkdir -p "$BIN" "$(dirname "$WATCH_DST")" "$CONFIG" "$STATE" || return 1
    while IFS=$'\t' read -r src dst; do
        install -m 755 "$src" "$dst" || return 1
    done < <(standin_files)
    touch "$WATCH_DST"
    printf '%s\n' "$REPO" >"$CONFIG/source" || return 1
    if [[ -n "$BOX" ]]; then
        printf '%s\n' "$BOX" >"$CONFIG/box"
    else
        rm -f "$CONFIG/box"
    fi
}

# A new shell must find the kit's commands first (Debian's /usr/bin/pager is
# not the kit's pager), and git and man must not take the kit's pager for
# theirs. One file holds both; ~/.bashrc reads it.
shell_file_text() {
    cat <<'TEXT'
# Session Kit on Linux: what a shell needs. Read from ~/.bashrc; written by
# linux/install.sh, which rewrites it. Put your own lines in ~/.bashrc.
case ":$PATH:" in
    ":$HOME/.local/bin:"*) ;;
    *) PATH="$HOME/.local/bin:$PATH" ;;   # the kit's `pager` before /usr/bin/pager
esac
export PATH
# git and man run `pager` when PAGER is not set; here that name is the kit's mail command.
export PAGER="${PAGER:-less}"
TEXT
}

shell_rcs() {
    printf '%s\n' "$HOME/.bashrc"
    [[ -e "$HOME/.zshrc" ]] && printf '%s\n' "$HOME/.zshrc"
    return 0
}

row_shell() {
    local rc left=()
    [[ "$(cat "$CONFIG/shell.sh" 2>/dev/null)" == "$(shell_file_text)" ]] || left+=("$(tildify "$CONFIG/shell.sh")")
    while IFS= read -r rc; do
        grep -qs 'sessionkit-linux/shell.sh' "$rc" || left+=("a line in $(tildify "$rc")")
    done < <(shell_rcs)
    if ((${#left[@]})); then
        say "🐚 Shell (the kit's commands first on PATH, PAGER=less): $(missing missing): ${left[*]}"
        return 1
    fi
    say "🐚 Shell (the kit's commands first on PATH, PAGER=less): $(found found)"
    return 0
}
fix_shell() {
    say "${REMEDY}bash $(tildify "$HERE")/install.sh"
    say "${REMEDY_MORE}it writes $(tildify "$CONFIG/shell.sh") and adds one line to ~/.bashrc that reads it"
}
do_shell() {
    local rc
    mkdir -p "$CONFIG" || return 1
    shell_file_text >"$CONFIG/shell.sh" || return 1
    while IFS= read -r rc; do
        grep -qs 'sessionkit-linux/shell.sh' "$rc" && continue
        # shellcheck disable=SC2016 # the line is written as text, for the shell to run later
        printf '\n# Session Kit on Linux (linux/install.sh)\n[ -r "$HOME/.config/sessionkit-linux/shell.sh" ] && . "$HOME/.config/sessionkit-linux/shell.sh"\n' >>"$rc" || return 1
        say "✏️  added one line to $(tildify "$rc")"
    done < <(shell_rcs)
}

row_plugins() {
    local claude
    if claude=$(kit_tool claude) && [[ -n "$claude" ]] && "$claude" plugin list 2>/dev/null </dev/null | grep -q "$PLUGIN"; then
        say "🧩 Claude Code plugins: $(found found)"
        return 0
    fi
    say "🧩 Claude Code plugins: $(missing missing)"
    return 1
}
fix_plugins() {
    say "${REMEDY}claude plugin marketplace add $MARKETPLACE"
    say "${REMEDY}claude plugin install $PLUGIN"
}
do_plugins() {
    local claude
    claude=$(kit_tool claude) || return 1
    if ! "$claude" plugin marketplace list 2>/dev/null </dev/null | grep -q "${MARKETPLACE%%/*}"; then
        "$claude" plugin marketplace add "$MARKETPLACE" </dev/null || return 1
    fi
    "$claude" plugin install "$PLUGIN" </dev/null
}

row_ears() {
    local ears
    if ears=$(kit_tool ears) && [[ -n "$ears" ]] && "$ears" backends 2>/dev/null </dev/null | grep -qE '^silero +ok'; then
        say "🧠 Ears voice model: $(found found)"
        return 0
    fi
    say "🧠 Ears voice model: $(missing missing)"
    return 1
}
fix_ears() { say "${REMEDY}ears install"; }
do_ears() { "$(kit_tool ears)" install </dev/null; }

# The speech server: its venv and models, its job, and an answer on the port.
speech_plist() { printf '%s' "$AGENTS/$SPEECH_LABEL.plist"; }

row_speech() {
    local what="💬 Speech server on port $SPEECH_PORT (Parakeet in, Kokoro out)" pid
    SPEECH_WHY=""
    if [[ "$SPEECH" == no ]]; then
        say "$what: left out (--no-speech)"
        return 0
    fi
    pid=""
    [[ -x "$BIN/launchctl" ]] && pid=$(launchctl_pid "$SPEECH_LABEL")
    if [[ ! -x "$SPEECH_HOME/venv/bin/python" || ! -f "$SPEECH_HOME/speech_server.py" || ! -f "$(speech_plist)" ]]; then
        SPEECH_WHY="not installed"
    elif ! cmp -s "$HERE/speech/speech_server.py" "$SPEECH_HOME/speech_server.py"; then
        SPEECH_WHY="this checkout's server is newer than the one installed"
    elif ! bash "$HERE/speech/fetch-models.sh" --check "$SPEECH_HOME/models" >/dev/null 2>&1 </dev/null; then
        SPEECH_WHY="models missing"
    elif [[ ! "$pid" =~ ^[0-9]+$ ]]; then
        SPEECH_WHY="its job is not running"
    elif ! speech_answers; then
        SPEECH_WHY="not answering"
    fi
    if [[ -z "$SPEECH_WHY" ]]; then
        say "$what: $(found serving)"
        return 0
    fi
    say "$what: $(missing "$SPEECH_WHY")"
    return 1
}
fix_speech() {
    if [[ "$SPEECH_WHY" == "not answering" ]]; then
        say "${REMEDY}tail $(tildify "$STATE/speech.log")"
        say "${REMEDY_MORE}a server loading its models answers within a minute"
    elif [[ "$SPEECH_WHY" == "its job is not running" ]]; then
        say "${REMEDY}launchctl kickstart gui/$UID/$SPEECH_LABEL"
        say "${REMEDY_MORE}and when no job is loaded at all: launchctl supervisor start"
    else
        say "${REMEDY}bash $(tildify "$HERE")/install.sh"
        say "${REMEDY_MORE}it makes the speech venv, fetches the models (about 1 GB) and starts the job"
    fi
}
do_speech() {
    local uv venv=$SPEECH_HOME/venv changed=no plist tmp was
    uv=$(kit_tool uv) || return 1
    plist=$(speech_plist)
    was=$(launchctl_pid "$SPEECH_LABEL")
    if speech_answers && [[ ! "$was" =~ ^[0-9]+$ ]]; then
        say "install.sh: port $SPEECH_PORT is already served, and not by this port's job. Stop that server, then run this again (lsof -nP -iTCP:$SPEECH_PORT -sTCP:LISTEN names it)." >&2
        return 1
    fi
    mkdir -p "$SPEECH_HOME" "$AGENTS" "$STATE" || return 1
    [[ -x "$venv/bin/python" ]] || "$uv" venv --python "$KIT_PYTHON" "$venv" </dev/null || return 1
    "$uv" pip install --python "$venv/bin/python" --require-hashes -r "$HERE/speech/requirements.txt" </dev/null || return 1
    if ! cmp -s "$HERE/speech/speech_server.py" "$SPEECH_HOME/speech_server.py"; then
        install -m 644 "$HERE/speech/speech_server.py" "$SPEECH_HOME/speech_server.py" || return 1
        changed=yes
    fi
    bash "$HERE/speech/fetch-models.sh" "$SPEECH_HOME/models" </dev/null || return 1
    tmp=$(mktemp) || return 1
    mkdir -p "$(dirname "$SPEECH_SERVICE")" || return 1
    python3 - "$tmp" "$SPEECH_LABEL" "$venv/bin/python" "$SPEECH_HOME" "$SPEECH_PORT" "$STATE/speech.log" \
        "$SPEECH_SERVICE" "$SPEECH_PROBE_URL" "bash $HERE/install.sh" <<'PY' || return 1
import json
import os
import plistlib
import sys

out, label, python, home, port, log, service, probe, install = sys.argv[1:10]
# The kit's own service file (sessionkit service list), written whole.
with open(service + ".tmp", "w", encoding="utf-8") as f:
    json.dump({
        "service": 1,
        "name": label.rsplit(".", 1)[1],
        "label": label,
        "enabled": True,
        "install": install,
        "description": "the Linux speech server: speech to text for the ears, the voice for the mouth",
        "port": int(port),
        "bind": "127.0.0.1",
        "health": {"http": probe},
        "hazard": ["call"],
        "order": 10,
    }, f, indent=2)
    f.write("\n")
os.replace(service + ".tmp", service)
with open(out, "wb") as f:
    plistlib.dump({
        "Label": label,
        # --stands-in-for is read by sessionvoice, in this file: see speech_server.py.
        "ProgramArguments": [python, f"{home}/speech_server.py", "--port", port,
                             "--stands-in-for", "mlx_audio.server"],
        "EnvironmentVariables": {"SESSIONKIT_SPEECH_HOME": home},
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 10,
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }, f)
PY
    if ! cmp -s "$tmp" "$plist"; then
        install -m 644 "$tmp" "$plist" || return 1
    fi
    rm -f "$tmp"
    "$BIN/launchctl" bootstrap "gui/$UID" "$plist" </dev/null || return 1
    # A server that was already running still runs the old file: restart it.
    if [[ "$changed" == yes && "$was" =~ ^[0-9]+$ ]]; then
        "$BIN/launchctl" kickstart -k "gui/$UID/$SPEECH_LABEL" </dev/null || return 1
    else
        "$BIN/launchctl" kickstart "gui/$UID/$SPEECH_LABEL" </dev/null || return 1
    fi
    wait_for_speech
}

wait_for_speech() {
    local waited=0
    printf '⏳ waiting for the speech server to load its models'
    until speech_answers; do
        if ((waited >= SPEECH_WAIT_S)); then
            printf '\n'
            say "install.sh: the speech server did not answer in ${SPEECH_WAIT_S}s. Its log: $STATE/speech.log" >&2
            return 1
        fi
        sleep 2
        waited=$((waited + 2))
        printf '.'
    done
    printf '\n'
}

# The ears' own installer, unchanged: the mouth, the keeper and the mail job.
# It adopts the speech server it finds on the port, so that step comes first.
row_voice() {
    local what="👂 Ears services (mouth, keeper, mail)" ears out=""
    if [[ "$SPEECH" == no ]]; then
        say "$what: left out (--no-speech)"
        return 0
    fi
    if ears=$(kit_tool ears) && [[ -n "$ears" ]]; then
        out=$("$ears" services status 2>/dev/null </dev/null)
    fi
    if grep -qE '^mouth ' <<<"$out" && grep -qE '^keeper ' <<<"$out" && grep -qE '^mail ' <<<"$out" &&
        ! grep -qE '^(mouth|keeper|mail) +not installed' <<<"$out" &&
        grep -qE '^speech +mlx-audio on' <<<"$out"; then
        if grep -qE '^ +mode: input-watch' <<<"$out"; then
            say "$what: $(found found)"
        else
            say "$what: $(found found); the keeper is not on the device watcher yet"
            say "${NOTE}(it takes it at its next start: launchctl kickstart -k gui/$UID/dev.sessionkit.voice.ears-keeper)"
        fi
        return 0
    fi
    say "$what: $(missing missing)"
    return 1
}
fix_voice() {
    say "${REMEDY}EARS_MIC_CHECK_S=0 ears services install --agent $AGENT"
    say "${REMEDY_MORE}only once the speech server answers: with nothing on port $SPEECH_PORT it"
    say "${REMEDY_MORE}tries to install the Mac's speech server"
}
do_voice() {
    if ! speech_answers; then
        say "install.sh: the speech server is not answering, so the ears' installer is not run: it would try to install the Mac's speech server." >&2
        return 1
    fi
    touch "$WATCH_DST" 2>/dev/null
    # Unattended, so the microphone check is off for this one command.
    PATH="$BIN:$PATH" EARS_MIC_CHECK_S=0 "$(kit_tool ears)" services install --agent "$AGENT" </dev/null
}

row_setup() {
    local sk rc=1 what="📝 Session Kit setup (your mail box, you as operator)"
    if sk=$(kit_tool sessionkit) && [[ -n "$sk" ]]; then
        PATH="$BIN:$PATH" "$sk" setup --dry-run >/dev/null 2>&1 </dev/null
        rc=$?
    fi
    SETUP_RC=$rc
    if ((rc == 0)); then
        say "$what: $(found "done")"
        return 0
    elif ((rc == SETUP_STEPS_LEFT)); then
        say "$what: $(missing "mail steps left")"
    else
        say "$what: $(missing "not done")"
    fi
    return 1
}
fix_setup() {
    if ((SETUP_RC == SETUP_STEPS_LEFT)); then
        say "${REMEDY}sessionkit setup --dry-run"
        say "${REMEDY_MORE}it names the mail steps left; do them, then run sessionkit setup again"
    else
        say "${REMEDY}sessionkit setup"
    fi
}
do_setup() {
    local rc
    PATH="$BIN:$PATH" "$(kit_tool sessionkit)" setup </dev/null
    rc=$?
    if ((rc == SETUP_STEPS_LEFT)); then
        SETUP_LEFT=yes
        return 0
    fi
    return "$rc"
}

# The mail hooks, by sessionmail's own verb: bare, it exits 0 for on, 3 for off.
row_hooks() {
    local what="📬 Mail hooks (so a seat hears mail while idle)" rc
    if [[ "$CHECK" == yes ]]; then
        # The doctor has its own hooks row, read by sessionmail's settings reader.
        return 0
    fi
    if [[ ! -x "$BIN/pager" ]]; then
        say "$what: $(missing "not checked yet") (the kit brings the pager that turns them on)"
        return 1
    fi
    PATH="$BIN:$PATH" "$BIN/pager" settings hooks >/dev/null 2>&1 </dev/null
    rc=$?
    if ((rc == 0)); then
        say "$what: $(found on)"
        return 0
    fi
    say "$what: $(missing off)"
    return 1
}
fix_hooks() { say "${REMEDY}pager settings hooks on"; }
do_hooks() { PATH="$BIN:$PATH" "$BIN/pager" settings hooks on </dev/null; }

# The login unit: one systemd user unit that runs the supervisor, so the jobs
# come back after a restart. In a box the unit belongs to the host, which
# shares this home folder: it is written here and enabled there.
unit_text() {
    if [[ -n "$BOX" ]]; then
        cat <<EOF
# Session Kit on Linux: the jobs, kept by the launchd stand-in in the box "$BOX".
# Written by linux/install.sh, which rewrites it.
[Unit]
Description=Session Kit jobs (in the $BOX box)
After=pipewire.service pipewire-pulse.service wireplumber.service

[Service]
Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=/usr/bin/env distrobox enter --no-tty --name $BOX -- %h/.local/bin/launchctl supervisor run --takeover
ExecStop=/usr/bin/env distrobox enter --no-tty --name $BOX -- %h/.local/bin/launchctl supervisor stop
TimeoutStopSec=120
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
EOF
    else
        cat <<EOF
# Session Kit on Linux: the jobs, kept by the launchd stand-in.
# Written by linux/install.sh, which rewrites it.
[Unit]
Description=Session Kit jobs
After=pipewire.service pipewire-pulse.service wireplumber.service

[Service]
ExecStart=%h/.local/bin/launchctl supervisor run --takeover
ExecStop=%h/.local/bin/launchctl supervisor stop
TimeoutStopSec=120
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
EOF
    fi
}

# systemctl for the unit's own system: the host's from inside a box.
host_systemctl() {
    if [[ -n "$BOX" ]]; then
        command -v distrobox-host-exec >/dev/null 2>&1 || return 127
        distrobox-host-exec systemctl --user "$@" </dev/null
    else
        systemctl --user "$@" </dev/null
    fi
}

row_unit() {
    local what="🔁 Login unit (the jobs come back after a restart)" state
    UNIT_WHY="" UNIT_BY_HAND=no
    if [[ -z "$BOX" ]] && ! have_systemd_user; then
        say "$what: no systemd for this account here"
        say "${NOTE}(after a restart, start the jobs yourself: launchctl supervisor start)"
        return 0
    fi
    if [[ "$(cat "$UNIT_PATH" 2>/dev/null)" != "$(unit_text)" ]]; then
        UNIT_WHY="not written"
        say "$what: $(missing missing)"
        return 1
    fi
    state=$(host_systemctl is-enabled "$UNIT" 2>/dev/null)
    case "$state" in
        enabled)
            say "$what: $(found found)"
            return 0
            ;;
        "")
            # No way to ask the host from here: the file is right, the rest is theirs.
            UNIT_BY_HAND=yes
            say "$what: written; this box cannot ask the host whether it is enabled"
            say "${NOTE}(on the host, not in the box: systemctl --user enable --now $UNIT)"
            return 0
            ;;
        *)
            UNIT_WHY="not enabled"
            say "$what: $(missing "written, not enabled")"
            return 1
            ;;
    esac
}
fix_unit() {
    [[ "$UNIT_WHY" == "not written" ]] && say "${REMEDY}bash $(tildify "$HERE")/install.sh"
    if [[ -n "$BOX" ]]; then
        say "${REMEDY}on the host, not in the box: systemctl --user daemon-reload && systemctl --user enable --now $UNIT"
    else
        say "${REMEDY}systemctl --user daemon-reload && systemctl --user enable --now $UNIT"
    fi
}
do_unit() {
    mkdir -p "$(dirname "$UNIT_PATH")" || return 1
    unit_text >"$UNIT_PATH" || return 1
    if host_systemctl daemon-reload && host_systemctl enable --now "$UNIT"; then
        # The unit's supervisor takes over from the one this run started, and
        # every job starts again: wait for the speech server before the checks.
        sleep 3
        [[ "$SPEECH" == yes ]] && wait_for_speech
        return 0
    fi
    # The file is in place; enabling it is left to the end screen.
    UNIT_BY_HAND=yes
    return 0
}

# --- The plan -----------------------------------------------------------------

step_label() {
    case "$1" in
        packages) printf 'System packages, with sudo: %s' "${MISSING_PACKAGES[*]}" ;;
        tmux) printf 'tmux %s, from Debian backports (sudo)' "$TMUX_MIN" ;;
        uv) printf 'uv, with its own installer' ;;
        claude) printf 'Claude Code, with its own installer' ;;
        kit) printf 'Session Kit: build the patched packages, install them with this checkout' ;;
        standins) printf 'Stand-ins into ~/.local/bin, and the device watcher' ;;
        shell) printf 'One line in ~/.bashrc: the kit'"'"'s commands first on PATH, PAGER=less' ;;
        plugins) printf 'The Claude Code plugins (%s)' "$PLUGIN" ;;
        ears) printf 'The ears'"'"' voice model (ears install)' ;;
        speech) printf 'The speech server: a venv, about 1 GB of models, its job' ;;
        voice) printf 'The ears services, waking the seat %s' "$AGENT" ;;
        setup) printf 'sessionkit setup: your mail box, you as operator' ;;
        hooks) printf 'The mail hooks: pager settings hooks on' ;;
        unit) printf 'The login unit, %s' "$(tildify "$UNIT_PATH")" ;;
    esac
}

# Runs every row; fills PLAN with the steps that have something to do. Under
# --check a missing row is followed by its remedy.
check_all() {
    local step
    PLAN=() MISSING_ROWS=0
    BOX=$(box_name)
    if [[ "$AGAIN" == yes ]]; then
        say "🔍 ${BOLD}Checking again${RESET}"
    elif [[ "$CHECK" != yes ]]; then
        say "🔍 ${BOLD}Checking this system${RESET}"
    fi
    say "🐧 Linux: $(os_field PRETTY_NAME) on $(uname -m)$([[ -n "$BOX" ]] && printf ', in the box %s' "$BOX")"
    for step in "${STEPS[@]}"; do
        if ! "row_$step"; then
            PLAN+=("$step")
            MISSING_ROWS=$((MISSING_ROWS + 1))
            [[ "$CHECK" == yes ]] && "fix_$step"
        fi
    done
    row_sound
    row_pager
    say ""
}

# Two rows no step can fix: they say what the person must look at.
row_sound() {
    local mouth out
    [[ "$SPEECH" == yes ]] || return 0
    mouth=$(kit_tool mouth) || return 0
    [[ -n "$mouth" ]] || return 0
    out=$(PATH="$BIN:$PATH" "$mouth" devices 2>&1 </dev/null)
    if grep -q 'current output' <<<"$out"; then
        say "🔊 Sound output: $(found found)"
    else
        say "🔊 Sound output: $(missing "the mouth finds no device") (mouth devices)"
        say "${NOTE}(the box must reach the sound server: is \$XDG_RUNTIME_DIR set, and pipewire-alsa installed?)"
        [[ "$CHECK" == yes ]] && MISSING_ROWS=$((MISSING_ROWS + 1))
    fi
}

row_pager() {
    local first
    [[ -x "$BIN/pager" ]] || return 0
    first=$(command -v pager 2>/dev/null)
    if [[ "$first" != "$BIN/pager" ]]; then
        say "📟 pager in this shell: ${first:-none}, not the kit's"
        say "${NOTE}(open a new terminal: ~/.local/bin must come first on PATH)"
    fi
}

warnings() {
    local free
    [[ -n "$TMUX_WARN" ]] && say "⚠️  $TMUX_WARN."
    free=$(df -BG --output=avail "$HOME" 2>/dev/null | tail -1 | tr -dc '0-9')
    if [[ -n "$free" ]] && ((free < DISK_NEED_GB)) && ((${#PLAN[@]})); then
        say "⚠️  ${free} GB free in your home folder; the whole list takes about ${DISK_NEED_GB} GB."
    fi
}

print_plan() {
    local step n=0
    say "📋 ${BOLD}This will do, in order:${RESET}"
    for step in "${PLAN[@]}"; do
        n=$((n + 1))
        say "  $n. $(step_label "$step")"
    done
    say ""
}

confirm() {
    local answer
    if [[ "$YES" == yes ]]; then
        say "❓ Go on? yes (--yes)"
        return 0
    fi
    if ! tty_available; then
        say "install.sh: no terminal to ask at. To install without the question, add --yes." >&2
        exit "$EXIT_REFUSED"
    fi
    printf '❓ Go on? [Y/n] ' >/dev/tty
    IFS= read -r answer </dev/tty || answer=n
    case "$answer" in
        "" | y | Y | yes | Yes) return 0 ;;
        *)
            say "Nothing was changed."
            exit "$EXIT_DECLINED"
            ;;
    esac
}

run_plan() {
    local step n=0 total=${#PLAN[@]}
    for step in "${PLAN[@]}"; do
        n=$((n + 1))
        say ""
        say "▶️  ${BOLD}Step $n of $total: $(step_label "$step")${RESET}"
        # A step that an earlier one made needless is skipped; one that an
        # earlier one changed is checked again with what is there now.
        if "row_$step" >/dev/null 2>&1; then
            say "   nothing to do now"
            continue
        fi
        if ! "do_$step"; then
            say ""
            say "❌ Step $n failed: $(step_label "$step")."
            say "   Nothing after it was run. Fix what it said, then run this again:"
            say "   it goes on from here."
            exit "$EXIT_FAILED"
        fi
    done
}

end_screen() {
    say ""
    say "✅ ${BOLD}Session Kit is installed.${RESET}"
    say ""
    say "- Open a new terminal$([[ -n "$BOX" ]] && printf ' in the box (distrobox enter %s)' "$BOX"), so the new commands are on your PATH."
    say "- Start Claude Code once and sign in with /login:"
    say "    claude"
    say "- Quit Claude Code before your first session: plugins load at start."
    say "- Then start your first session:"
    say "    session start"
    if [[ "$UNIT_BY_HAND" == yes ]]; then
        say "- So the jobs come back after a restart, on the host (not in the box):"
        say "    systemctl --user daemon-reload && systemctl --user enable --now $UNIT"
    fi
    if [[ "${SETUP_LEFT:-no}" == yes ]]; then
        say "- sessionkit setup left mail steps for you: it named them above."
        say "    sessionkit setup --dry-run"
    fi
    if [[ "$SPEECH" == no ]]; then
        say "- To hear you and speak, run this again without --no-speech."
    fi
    say "- To check this system at any time:"
    say "    sessionkit doctor"
}

main() {
    setup_colors
    parse_args "$@"
    refuse_early
    TMUX_WARN="" UNIT_BY_HAND=no SETUP_LEFT=no STANDIN_FOREIGN=() AGAIN=no
    if [[ "$CHECK" == yes ]]; then
        say "🩺 ${BOLD}Session Kit on Linux: what this system is missing${RESET}"
        check_all
        warnings
        if ((MISSING_ROWS == 0)); then
            say "✅ Nothing the installer adds is missing."
            exit "$EXIT_OK"
        fi
        say "🩺 $MISSING_ROWS row(s) above are missing: the → lines say what to do."
        exit "$EXIT_MISSING"
    fi
    say "🚀 ${BOLD}Session Kit for Linux${RESET}"
    check_all
    warnings
    if ((${#PLAN[@]} == 0)); then
        say "✅ Nothing to do: everything the installer adds is here."
        exit "$EXIT_OK"
    fi
    print_plan
    confirm
    run_plan
    say ""
    AGAIN=yes
    check_all
    end_screen
    exit "$EXIT_OK"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
