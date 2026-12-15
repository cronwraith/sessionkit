# Changelog

All notable changes to sessionkit are documented here. The format is
[Keep a Changelog](https://keepachangelog.com/en/1.0.0/); versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). The one
version lives in `pyproject.toml`; `scripts/release.py` bumps it with
`uv version`, mirrors it into `.claude-plugin/*.json` when present, and
stamps this file.

## [Unreleased]

- A Linux port, for the Steam Deck, in the new `linux` folder. The Mac's
  `install.sh` is unchanged. `linux/install.sh` installs the kit on a
  Debian, Ubuntu or Arch system (on a Deck: in a distrobox box), with
  `--check` as on the Mac; [docs/steam-deck.md](docs/steam-deck.md) walks
  through it and says what is not tested: nothing has run on a real Deck.
  What it brings: the family packages built from their PyPI sources with
  patches (the pager wakes on inotify, Linux start times, and the macOS
  gates of `session start`, the pane-state agent, the phone bot and the
  seat agent); `launchctl` for Linux, a stand-in with a supervisor of its
  own that runs the same plists; a speech server on port 8890 that serves
  Parakeet and Kokoro from the CPU where the Mac runs mlx-audio; and
  stand-ins for the keeper's device watcher, `afplay`, `pbcopy`, `pbpaste`
  and `SwitchAudioSource`.
- `sessionkit doctor` runs the Linux port's checker on a Linux system where
  the port is installed, in place of the Mac's `install.sh --check`, and
  then its own rows as before. Anywhere else it is unchanged.
- `sessionkit service` finds `launchctl` on the PATH on Linux, where there
  is no `/bin/launchctl`. `SESSIONKIT_LAUNCHCTL` still wins.

## [0.4.0] - 2026-11-15

- The kit puts `sessionvoice-web` on the PATH, beside sessionvoice's other
  commands: the web front door runs `sessionvoice-web web-room` to ask
  for Talk's room. It ships in sessionvoice 0.4.0. `talk` is unchanged.
- The family floor is 0.4.0: the kit now needs sessionmail, sessiontools,
  sessionphone, sessionview and sessionvoice at 0.4.0 or later (was 0.3.3);
  settled stays at 0.1.0 or later.
- The one-line installer runs its speech step, `ears services install`,
  with the microphone check off (`EARS_MIC_CHECK_S=0`, for that one
  command): the installer runs unattended, and the check would wait for a
  sound nobody is there to make. Running `ears services install` by hand
  still checks.
- The docs' paste guard catches an unquoted `[...]` in a shell block. A
  usage line such as `message list [BOX]`, pasted into zsh, is a glob that
  matches nothing, so zsh stops with "no matches found" and the line does
  not run. The guard lets through what zsh reads as written: a quoted or
  escaped bracket, `[ ... ]` and `[[ ... ]]` tests, array subscripts and an
  assignment's value. Each case is measured in a real zsh by the tests. No
  shipped doc had the problem.
- `docs/service.md` states what a package's install or uninstall does
  when its launchd act succeeds but its service file is not written: it
  keeps the job, prints one line on stderr naming the file and the
  reason, and exits non-zero with its own code, named in that verb's
  help. A write is atomic, so a failed one leaves the previous file
  intact. Exit 0 with a missing file would hide the job from
  `sessionkit service list`.
- The family's notes gain `docs/family-web.md`, for the web pages a
  package serves, with one rule: a package that serves a page behind the
  kit's web front door ships a command named `<package>-web`, which cannot
  collide with a system program. `sessionvoice-web`, for Talk, is the
  example; a page a package serves on its own, outside the front door, is
  outside the rule. It is linked from `docs/family-conventions.md` and,
  like the other family notes, left out of the release archive.
- The settings and tree specifications moved out of this repo, into the
  project's OpenSpec store. `openspec/` now holds one file,
  `openspec/config.yaml`, which reads `store: sessionkit`: run in a
  checkout, the openspec CLI follows it to the store, so `openspec list
  --specs` still lists both. The store is private, so the release archive
  leaves `openspec/` out, and `docs/settings.md`, `docs/family-settings.md`,
  `docs/uninstall.md` and `docs/pager.md` name each specification in plain
  text instead of linking a file that is no longer here. The kit's tests no
  longer check the specs' form; that goes with the specs to the store.
- The kit puts `sessionview` alone on your PATH, not its three helpers.
  `sessionview-config`, `sessionview-session` and `sessionview-messages`
  are verbs of `sessionview` now: `sessionview config`, `sessionview
  session` and `sessionview messages`. The kit installs 13 commands, beside
  the phone's `dc-*` tools, and INSTALL.md says so. To change the agent
  sessionview starts, run `sessionview config set autostart_agent VALUE`.
  A test pins the list of commands the kit installs. The kit asks for
  sessionview 0.4.0 or later: an older sessionview still runs
  `sessionview-messages` in its messages tab.
- `make install-dev` installs the whole kit from your clones of the
  family, for working across the packages. With the five family repos
  cloned beside this one (or in the folder `SRC=` names), one `uv tool
  install --reinstall` takes this checkout and four of them editable, and
  sessionview built, since its commands need files only a build makes. A
  re-run picks up sessionview edits. It names any clone that is missing or
  is the wrong package before uv runs, prints where each package came from
  when it is done, and what to restart. `DRY_RUN=1` prints the uv command
  and changes nothing; `PYTHON=` overrides the Python. `make install` is
  unchanged.
- The mail hooks hint points at a step that exists. The installer's end
  screen and `sessionkit doctor` sent readers to a README step, "The mail
  hooks start off", that the one-screen README no longer has. Both now name
  INSTALL.md section 4, "Turn the mail hooks on", and INSTALL.md no longer
  names the README step. A test reads every INSTALL.md or README section
  and step the installer and the doctor name, and fails if one is missing.
- The installer's disk check uses a disk figure. It asked for 10 GB because
  a 16 GB Mac had 9.9 GB in use, which was memory, not disk. It now asks for
  about 8 GB, what the whole list took on a fresh macOS VM, and INSTALL.md
  section 1 states the same figure with that measurement. A test ties the
  two together.
- INSTALL.md section 2 states the floor the kit asks for, 0.4.0, as
  pyproject.toml sets it. Its PyPI reading stays labelled with the 0.3.2
  release it ran on. A test ties the stated floor to pyproject.toml.
- INSTALL.md's note that a bare `session start` starts plain while the
  default seat is held links the session page's "The default seat", which
  says so, instead of the README's Quick start, which no longer does.
- A kit install puts the phone's `dc-*` tools on the PATH: `dc-say`,
  `dc-answer`, `dc-hangup` and the fourteen others. `uv tool install` links
  only the kit's own commands, so they stayed in uv's tool folder and
  `command -v dc-say` found nothing. The kit now re-declares all seventeen,
  each `sessionphone.dctools:main`, as sessionphone ships them. `dc-env` is a
  library and is not one of them. `scripts/command_docs.py` gives them no
  page, since sessionphone documents them in its topic pages, and no longer
  stops on `settled`, which has no page either.
- The PyPI page's links work again. README.md keeps relative links so a
  clone can follow them, and PyPI cannot. `make publish` now builds through
  `make pypi-dist`: it builds the wheel and sdist from the release tag, never
  the checkout, pins the README's relative links to that tag
  (`scripts/pypi_readme.py`), and fails if either dist still carries a
  relative link. It also refuses until the tag is on the public repo
  (`PUBLIC_REMOTE`), because the links point there, and unless the local
  tag it builds from is the same commit as the public one: a moved or stale
  local tag is refused with both commits named. Every family repo runs the
  same check with `pypi_readme.py tag-check --tag vX.Y.Z --remote URL`.
- The installer's lines fit an 80-column terminal: every line `install.sh`
  prints is 76 columns or less, an emoji counted at its width, and a test
  holds every line of the script to it, and every line of each run the
  tests drive. The lines that wrapped (the speech server row, the disk
  line, the shell-file lines, the end screen's bullets) now break where
  they read. Every emoji is one terminals all draw 2 columns wide, so none
  runs into its text: `ears install` shows 🎤, setup 📝, the warnings 🔶
  and the shell-file lines 📄. A port holder's name is cut to 20
  characters, and a refusal from `pager` is folded under the hooks line,
  every word kept.

- The installer's end screen says only what is left to do. It no longer
  makes `~/work` (`session start` offers it), and says `session start`
  once: setup's own launch line is kept back during the run, and the end
  screen gives its command. Over an existing install it names each mail
  step setup left, one line each, instead of printing setup's plan and dry
  run again, and the words "Left for you" are gone. The kit's own speech
  server holding port 8890 is no longer shown as a fault; a holder that is
  not mlx-audio still is. "Run sessionkit setup again", there and in
  `sessionkit setup`'s own "re-run sessionkit setup after", appears only
  when a re-run can change the outcome: a step setup applies itself, or one
  that waits on another. A step setup never fixes is named once, with its
  own words.
- `sessionkit setup` asks sessionmail which box is the operator's, instead of
  working it out itself: the first `box:` line of `message setup --dry-run`.
  The two read different homes, so with `$HOME` set to a folder that is not
  the account's home, setup refused a box sessionmail had just made, or named
  another. `--mailbox NAME` still wins. When sessionmail gives no usable
  answer (no `message setup`, a refusal, no `box:` line, no operator's box),
  setup writes no operator and says what sessionmail said.
- `sessionkit setup` no longer promises a wake it cannot keep. After it adds
  the wake seat, it asks `ears services status`, which only reads. It says
  `"hey NAME" wakes it` only when the ears' keeper and mail services both
  run. Otherwise, as on a fresh Mac, the line says the wake works once they
  are installed and running, and names the step and its size: `ears services
  install --agent NAME` (about 4.1 GB). Setup still never installs them. The
  README's quick start now says that asking Claude to call you, or ringing
  your session, is when you agree to be heard, and recorded if recording is
  on.
- The family's test notes now say a backgrounded suite must start with
  SIGINT at its default, and never as `( nohup ... & )`: a `&` job from a
  script starts with SIGINT ignored, and signal tests then fail as false
  load flakes (found in the 0.3.3 cut, SM-1035). `docs/family-tests.md`
  lists the launch forms that keep the default and the ones that lose it,
  each measured in bash and zsh, and the one-line receipt to run first;
  `docs/family-release.md` points there.
- The family's docs notes gain a draft standard for each repo's security
  page, `docs/family-docs-security.md`: the headings every
  `docs/security.md` has (how to report a vulnerability privately, what to
  expect, scope, supported versions, what the package touches), the
  optional ones a package adds for each surface it has, and the open
  choices left to the owner. It is listed in `docs/family-docs.md` and, like
  the other family notes, left out of the release archive.
- `make validate` runs `claude plugin validate --strict` on what ships:
  HEAD's `git archive`, extracted to a temp dir that is removed on every
  exit, with claude's exit status. Run in a checkout, the strict check
  failed on the root `CLAUDE.md`, which is export-ignored and never ships.
  With no `claude` on the PATH it exits 2 and says so. The pre-public
  checklist's item 10 now names `make validate`.
### Fixed

- A release refused for an existing tag no longer leaves the tree dirty.
  `scripts/release.py` bumped pyproject.toml first and checked the tag after,
  so a refused release left pyproject.toml modified. It now asks
  `uv version --frozen --dry-run` for the new version, refuses an existing
  tag `vX.Y.Z` before anything is written, and only then bumps. The script
  also runs `--current` on a python3 older than 3.11 again (a stock macOS
  python3 is 3.9): it imports tomllib only where a release needs it, and a
  release on an older python3 is refused before it writes.
- `sessionkit setup` and `sessionkit doctor` warn when the phone's owner
  is, or may be, locked out of the bot: the owner's line in sessionphone's
  callers file has no key, so after the one-time key migration the owner
  cannot ring and the bot writes the owner no chat (SK-283, the kit half
  of PHONE-318). The warning comes before the migration too, while the
  owner is at hand, and names the fix: `sessionphone callers pin ADDR --key
  FPR`, or `sessionphone link`. The kit reads sessionphone's own readers and
  never judges a key; when it cannot read them, the doctor says "not
  checked" and setup says nothing. It is never part of an exit.
  `install.sh --check` alone does not show it: it cannot read the callers
  file, so run `sessionkit doctor`.
- INSTALL.md section 4 and `docs/troubleshooting.md` lead with the
  installer's one-line `--check`, now that `https://sessionkit.ai/install.sh`
  is served. From a clone, `bash install.sh --check` follows as the
  alternative (SK-288).

## [0.3.3] - 2026-11-08

- The kit now needs sessionmail, sessiontools, sessionphone, sessionview and
  sessionvoice at 0.3.3 or later (was 0.3.2); settled stays at 0.1.0 or later.

- The docs follow the state moves in sessiontools and sessionvoice, and the
  uninstall never deletes an old path. A fresh Mac keeps the `session`
  tool's state in `~/.sessionkit/tools/state` and the voice's in
  `~/.sessionkit/voice/state`; a Mac set up before keeps its old folders,
  and the troubleshooting page walks `session path migrate` and
  `ears home migrate`. The tree spec now lists the mail tree under its mail
  root: `stores/` (`agents/` on an older tree), `.notmuch`, `.postfix`,
  `.state`, and where the notmuch profile lives. INSTALL's fresh-Mac
  `message setup` lines are re-measured on sessionmail's master, with the
  profile at `~/.sessionkit/mail/settings/notmuch/sessionkit/config`. The
  uninstall deletes no old folder and nothing in `~/Library/Logs`:
  `~/.session`, `~/.sessionmail`, `~/.sessionvoice`, `~/.ears`,
  `~/.sessionphone`, the old mail tree `~/.mail` and its notmuch profile in
  `~/.config/notmuch/sessionkit` stay, among others, and each page says what
  each still holds. Its Mail item now deletes only the boxes and index in
  `~/.sessionkit/mail`.
- The docs no longer spell where mail lives. sessionmail 0.3.3 puts a fresh
  Mac's mail root at `~/.sessionkit/mail`, its boxes under `stores/` there,
  and its notmuch profile at
  `~/.sessionkit/mail/settings/notmuch/sessionkit/config`; a Mac set up
  before keeps `~/.mail` and `agents/`, by a `root` line in
  `~/.sessionkit/mail/settings/mail.json`. Where a page named a path it now
  names `message path --root`, `--boxes` or `--notmuch-config`.
  `docs/uninstall.md`'s Mail item names both trees, the new and the old:
  `message` is gone by section 3, and its lines delete on no name a reader
  sets (SK-106), so they bind every path from `$HOME` themselves.
- `sessionkit setup` asks sessiontools where the agents folder is, with
  `session path agent --config`, and writes `claude.md` there: on a fresh
  Mac, `~/.sessionkit/tools/state/agent/config`. Before, setup kept its own
  copy of sessiontools' rule and wrote `~/.session/agents/claude.md`, so a
  fresh Mac got a `~/.session` folder, and the `session` tool then kept its
  sessions, seats, agents and backups under it, not under `~/.sessionkit`.
  A sessiontools without the verb gets no agent file and no launch step.
  One line says so and says to run setup again once a sessiontools that
  has the verb is installed, and the run exits 1. The uninstall also
  deletes the agent files in the new folder.
- `docs/uninstall.md`'s Session records item now deletes the `session`
  tool's whole state folder, `~/.sessionkit/tools/state`: its sessions,
  seats, agents, backups, sound engine and session list. Before, it deleted
  only the agent files there, so on a fresh Mac the kit's home item's
  `rmdir ~/.sessionkit/tools` and `rmdir ~/.sessionkit` failed with
  `Directory not empty`. Step 1 names the sound engine's new folder too.
- `sessionkit hello` is gone. It was a placeholder that printed a greeting
  and did nothing else; `sessionkit -h` no longer lists it.
- The five family plugins now install and update over HTTPS, so a machine
  with no GitHub SSH key gets them too. Before, an in-session `/plugin
  install` or a `claude plugin update` could try SSH and fail.
- `sessionkit doctor` and `install.sh --check` now warn when a Claude Code
  plugin is not at its package's version, as when 0.3.1 plugins stay under
  a 0.3.2 kit. The row names each plugin and the commands that bring it
  level, then says to restart Claude Code. It is a warning: it is not
  counted as missing, and it does not change the check's exit.
- The mail hooks are turned on and off with sessionmail's own command,
  `pager settings hooks on` and `pager settings hooks off`: the README and
  the manual install name it in place of editing the settings file by hand.
  `sessionkit doctor` names that command when the pager has it, and the edit
  by hand when the pager is older and does not.
- `sessionkit service list`, `status` and `restart`: one command over the
  kit's services. It finds them from the files each package's install
  writes under `~/.sessionkit/<package>/services/`, and lists a
  `dev.sessionkit.*` job with no file yet from launchd. `restart` runs
  `launchctl kickstart -k`; a group or `all` names its jobs and asks first,
  and a live phone call refuses it unless `--force`. A job its file says
  is disabled is not started. It writes no file.
- `sessionkit completion zsh|bash|fish` prints the TAB completion script,
  which completes service names.
- The kit now requires settled 0.1.0 or later, with its `kit` extra: the
  Settings app, where you see and change the kit's settings. The install
  brings it, and `settled` is on your PATH (63 packages and 15 commands in
  all). `sessionkit --version` lists it after the five, and `sessionkit
  doctor` has a row for it that reads missing, and exits 1, if it is not
  installed. It is not one of the five family packages: its own version, and
  no plugin.

### Changed

- Docs: what-listens names the strip's button Turn off.

### Fixed

- The overview page in `site/` no longer cuts off its code on a phone. The
  install line needed 417 px in a 350 px box at 390 px wide, and the mail
  example needed 629 px. The install line now fits on one line there, and
  the example stacks. A tap on the install line selects all of it.
- The overview page no longer says the kit's plugin does not load. It gives
  the README's three install lines, the rest of what you need, and says to
  start an agent with `session start`.
### Known issues

- sessionphone: an agent can add a guest to a live call by mail without asking the caller (alpha). It goes off by default, with a setting, in the next release. Any process running as the same OS user can also speak into, or listen to, a live call.
- Known issue: with hooks on, a one-shot `claude -p` may arm `pager listen` when the hook asks and then not exit; set "hooks": false for scripted print-mode runs until this is fixed.

## [0.3.2] - 2026-10-28

- Upgrade all six packages together: an older copy of one package on the
  same Mac can split its state between the old and new folders.
  `session path --json` names each folder left behind as `stranded`.
- A tmux server started inside a seat before this release keeps that
  seat's agent name for every pane it makes. Restart it, or run
  `tmux set-environment -g -u CLAUDE_CODE_AGENT` on it.

### Added

- `install.sh --check` checks this Mac and installs nothing. It runs the
  installer's own checks, and under each missing row it prints the command
  that adds it. It asks the speech server itself on port 8890, never the
  `stt` line of `ears services status`. Its Homebrew reads stay local
  (`HOMEBREW_NO_INSTALL_FROM_API=1`), so `brew` downloads nothing, even on
  a Mac with no Homebrew cache yet. The speech server is the only network
  the check reaches itself; the tools it asks may use their own,
  and `claude`, asked for its plugins, reaches Anthropic's API over HTTPS.
  It exits 0 when nothing is missing
  and 1 when something is. It also works before the kit is installed:
  `curl -fsSL https://sessionkit.ai/install.sh | bash -s -- --check`.
- `sessionkit doctor` reports what this Mac is missing for the kit, one line
  for each thing, with the command that adds each missing one. It installs
  nothing and writes no file of its own; in an empty home, the tools it asks
  (brew, uv, claude) make their own caches, and INSTALL.md section 4 names
  each file. Its first rows are the installer's own: it
  runs the `install.sh` the kit ships with `--check`, so the doctor and the
  installer check with the same code. The wheel ships that file as a copy
  of the root `install.sh`. Then it adds three rows the installer never
  checks: the mail hooks, which fail it while they are off; the phone bot,
  which is optional; and the session key, which is information only. It
  exits 0 when nothing is missing and 1 when something is. `--no-speech`
  leaves the speech server and the ears out. README.md, INSTALL.md section 4
  and docs/troubleshooting.md name it.
- docs/troubleshooting.md has a section for the steps an upgrade does not
  run, each done by hand on each Mac. The first: a tmux server started inside
  the default seat before sessiontools' fix still hands `CLAUDE_CODE_AGENT`
  to every pane it makes, so a raw `claude` there hears the seat's mail. It
  gives the check, then the fix: remove the word from the server, or restart
  it. docs/session.md is imported again from sessiontools.

### Changed

- The 0.2.0 release-metadata entry below was reworded to drop a personal name;
  the facts in it are unchanged.
- docs/components.md and docs/troubleshooting.md name the new log folders:
  `~/.sessionkit/voice/log/`, `~/.sessionkit/tools/log/`,
  `~/.sessionkit/phone/log/<agent>/` and
  `~/.sessionkit/view/log/sessionview.log`, with the live view's state in
  `~/.sessionkit/view/state/`. The recipes to paste read the new folders.
  The old logs in `~/Library/Logs/`, `~/.sessionphone/` and
  `~/.local/state/sessionview/` are left where they are; the docs say so
  and never tell you to delete them. The command pages for `ears`, `mouth`,
  `talk` and `session` are imported again from their packages.
- docs/components.md names sessionmail's new log folder,
  `~/.sessionkit/mail/log/`: a seat agent logs to
  `seat-agent.<ADDRESS>.log` there, and the puller to `puller.log`. It says
  where each old log was, `~/Library/Logs/seat-agent.<ADDRESS>.log` and
  `<pull.state_dir>/log/puller.log`, that both are left where they are,
  and what moves each job to the new file. The pager log has not moved.
  README.md says how `sessionview` is said ("session view"), where the
  family names it.
  docs/dependencies.md's Upgrade points at the steps an upgrade does not
  run, in docs/troubleshooting.md.
- The sessionkit skill has a short map of the family's skills, and a card
  for several agents in one seat or on one call: only the holder speaks, the
  others speak when named, in a different voice, with `mouth say --next`;
  a reply goes to all of them; and an unsigned request to change a
  session's own setup needs the user. `docs/seat-etiquette.md` is the long
  reference behind each rule.
- docs/components.md and docs/settings.md name the phone bot's new root,
  `~/.sessionkit/phone/state/`, where its Delta Chat account and keys are.
  It was `~/.sessionphone`, and a Mac that has only the old root keeps
  using it; nothing moves by itself. docs/troubleshooting.md's steps an
  upgrade does not run gain sessionphone's own move, once on each Mac: stop
  the bot, `sessionphone bot migrate --dry-run`, then
  `sessionphone bot migrate`, a check with `sessionphone bot status`, then
  `sessionphone bot install`. The old path
  is left as a symlink and never deleted, and no doc tells you to move or
  delete it by hand. docs/sessionphone.md was imported again; sessionphone
  still has no page of its own.

### Fixed

- README.md and INSTALL.md say `source ~/.zshrc` after uv's installer, not
  `source ~/.local/bin/env`. The installer writes that file only when
  `~/.local/bin` is not yet on your PATH, so a reader who installed Claude
  Code first had no such file, and the step failed. `source ~/.zshrc` finds
  uv in both orders, measured in a clean home directory on macOS 27.
- README.md's `sessionkit --version` example shows `X.Y.Z` in place of each
  version, so it no longer goes stale at a release. It had shown 0.3.0.
- README.md makes `sessionkit setup` a step of the install, after the plugin
  lines and before `ears install`, as INSTALL.md section 2 does. It had
  named setup only after `session start`, so a reader who followed the
  steps had no box `claude`, and the first session started plain and did
  not hear calls. The step says its exit 4 on a fresh Mac is expected.
- README.md says Homebrew asks `Do you want to proceed with the
  installation? [y/n]` at `brew install ffmpeg`, and that one `y` goes on.
  A fresh Mac's walk met the question with no word of it in the README.
- README.md gives the upgrade line and the phone link line blocks of their
  own. They had sat in prose. The link line carries `--name NAME`, which
  `sessionphone setup` requires. The Quick start bullet on the box `claude`
  points back to the setup step instead of naming its command.
- `install.sh`, at the repo's root: a one-line installer for a Mac,
  written to be fetched by curl and piped to bash. It checks the Mac, prints what is there and what is missing, lists what it will
  install in order, and asks `[Y/n]` before it installs anything. The
  list names every shell file it changes and the one step that asks for
  a password, Homebrew's own installer. The script never runs sudo.
  - The order: Homebrew, uv, Claude Code, `brew install tmux ffmpeg
    notmuch`, the kit, the plugins, `ears install`, the speech server and
    the ears (`ears services install --agent claude`), and
    `sessionkit setup` last. A setup that does not finish fails the
    install, exit 1, and prints what it left. A setup that exits 4 (you
    are the operator, and mail steps are left for you) is a success: the
    end screen adds one bullet naming the steps its dry run lists.
  - When it writes Homebrew's line to `~/.zprofile`, it says so, so the
    "Next steps" Homebrew prints are not done twice.
  - A held port 8890 names its holder in full (`python3.12`), not by
    lsof's 9-character cut (`python3.1`).
  - The question reads the terminal, never stdin. With no terminal it
    refuses unless `--yes` is given.
  - `--dry-run` prints the checks and the list and installs nothing.
    `--no-speech` leaves the speech server out. A re-run installs only
    what is missing.
  - The address is not live yet: the script is in the repo, and
    `bash install.sh` runs it from a clone.
- `install.sh` turns the mail hooks on, so a Mac fresh from the installer
  passes `sessionkit doctor`. Before, a successful install left them off,
  and the doctor's hooks row failed it. The step is listed before the one
  question, after `sessionkit setup`: "turn on the mail hooks (so a seat
  hears mail while idle)". It runs sessionmail's own verb, `pager settings
  hooks on`, found by its `pager settings --help` listing a `hooks`
  command. A pager without the verb, or one that refuses (its stderr line
  is shown), leaves the step to the end screen, which names it in the
  doctor's words: set `"hooks": true` in
  `~/.sessionkit/mail/settings/mail.json`, and change no other key. The
  install still succeeds. The installer never writes that file itself, and
  `--check` leaves the hooks to the doctor's own row.
- INSTALL.md section 8, the uninstall, is now a short page of three blocks:
  stop and remove the jobs, remove the plugins and the tool, then your data,
  opt-in. Every line and its reasons moved to a new reference page,
  `docs/uninstall.md`. A walk of the old section on a fresh macOS 27 VM left
  4.2 GB and five paths behind; the reference now covers each one:
  - the 2.7 GB of speech weights, which sit in the Hugging Face cache's shared
    `blobs` folder, not in the three model folders the old lines deleted;
  - uv's cache, uv's Python 3.12, and Homebrew's tmux and ffmpeg, each
    optional, beside the notmuch and Python 3.14 lines it had;
  - the phone's settings and the agent file `sessionkit setup` writes in
    `~/.session/agents`, so `rmdir ~/.sessionkit` and `rmdir ~/.session` no
    longer fail;
  - the image reader's empty cache folder and the hook's empty `.claude`
    folder, and why `~/Library/LaunchAgents` stays;
  - sessionview's links line, which no longer lists the kit's own four links
    in uv's tool folder.
  The data lines delete each package's new `log/` and `state/` folders in
  `~/.sessionkit`. No line deletes from `~/Library/Logs` any more: the old
  Voice line removed `~/Library/Logs/ears`, and older logs there now stay.

## [0.3.1] - 2026-10-25

### Added

- docs/dependencies.md lists everything the kit depends on: what needs each
  one, by command, whether you need it, where it comes from and how you
  upgrade it.
- docs/dependencies.md links `uv.lock`, the full resolved set: every package
  at the version the kit is tested with.
- `sessionkit setup` adds a wake seat, so saying "hey" and the seat's name
  wakes it on a fresh install with no step of your own. It runs
  `ears wake add NAME`, where NAME is the `--agent` you give, else the
  default seat. A re-run leaves the wake file as it was, and a seat already
  there keeps its names. With no `ears` on the PATH, or when it refuses, it
  prints one line with the step to run, and that line never changes its
  exit. It never runs `ears services install`. `--dry-run` asks
  `ears wake list`, read only, says which seat it would add, and writes
  nothing.
- `sessionkit setup` reads the default seat's name from
  `session agent default`, the same word a bare `session start` gives its
  seat. The default seat's box and its wake seat both take that name. When
  the verb does not answer, setup asks for neither and says so in one line.
- The README's Quick start starts Claude with a bare `session start`. The
  first session on a Mac is `claude`, the default seat, and it hears your
  Delta messages and calls. A second session started the same way starts
  plain, and its one line names the session that holds `claude`. The lines
  are the ones sessiontools prints. INSTALL.md section 4 says only one
  session holds `claude`. Section 2 shows setup's wake seat line, and
  section 5 installs the voice services with no `--agent`, keeping
  `--agent` and `ears wake add` for when setup added no wake seat.
- docs/sessionview.md is sessionview's own page, imported from sessionview.
  It replaces the page that said none was written yet. It lists each
  `sessionview` verb and its form, and links what an install changes.
- INSTALL.md section 5 has a short "How waking works" part. It names the
  session box, subscriptions, the pager's wake and ride-along rules, that
  mail to the session id wakes by default, and the wake seat setup makes,
  with what was measured. The waking steps link to it.

### Fixed

- INSTALL.md no longer says nobody is woken when you speak without a wake
  seat. Without one, "hey" and a name wakes no one by mail, and room mode
  still wakes your agent.
- README.md no longer says the mouth needs a device. With no device set it
  plays on the Mac's default output, so the README and INSTALL.md test lines
  pass no `--device default`.
- INSTALL.md section 4 says the session box is made when the session starts,
  by the sessionmail plugin's start hook, not the first time the pager listens.
- `sessionkit setup` asks mail setup for the default seat's box, `claude`,
  on every run, beside the operator's box and the `--mailbox` and `--agent`
  boxes. With `--agent` naming another assistant it had asked for that box
  alone, so a session started as `claude` had no box and heard no mail. The
  step it prints when sessionmail has no mail setup, and `--dry-run`, carry
  the same boxes.
- The README's Claude Code link goes to the Claude Code docs. It had gone
  to claude.ai/code, Claude on the web.
- docs/session.md says a bare `session start` takes the default seat,
  `claude`, when no other session holds it and its box is there, and starts
  plain only when one does or the box is missing. It had said a bare start
  was always a plain session.
- The README lists what you need before the install, and gives Claude
  Code's own installer. Each command sits in a block of its own, under a
  label for its path ("No Homebrew:", "No uv:"), and opening a new terminal
  after it is a bullet of its own. INSTALL.md's install steps follow the
  same rule.
- INSTALL.md section 3's blocks paste into zsh as written. The clone and
  clones-removal blocks had a `<name>` to fill in, which zsh reads as a
  redirect; they are loops over the five now. The install loop's trailing
  comment, which a fresh Mac's zsh reads as words, is gone. `r` and the
  moved clone's folder are set in blocks of their own.
- INSTALL.md section 2's `command not found` follow-up is a bullet with its
  own block, and so is `uv tool update-shell`. They had sat in sentences.
- `source ~/.local/bin/env`, after uv's installer, is a block of its own
  in the README and INSTALL.md section 1, not a clause of the "open a new
  terminal" bullet. The README's "Then quit Claude Code and start it
  again" is a bullet, as INSTALL.md's is.
- INSTALL.md sections 4 to 8, and section 2's "Operator and administrators"
  notes, follow the family command rule. Each command you run sits in a
  block of its own, under a label for its path ("No file yet:", "From your
  own clones"), and what to do after it is a bullet of its own. A value you
  type is an UPPERCASE word, named before its block. Section 8 looks with
  `--dry-run` before the voice jobs' real uninstall, and its clones route
  removes the five marketplaces with one loop. Each keep-or-delete choice in
  section 8 (the speech models, the mouth's box, the notmuch index and the
  files shared with VoiceMode) is a labelled bullet, its lines under the one
  that deletes. The two account folders each have a block of their own, so
  a reader who keeps one pastes only the other.
- The README and INSTALL.md section 6 put the speech server before the
  phone: `ears services install --only speech` comes before you link the
  phone with `sessionphone setup`. A call hears you through the speech
  server. With the phone linked first, the missing server showed only at
  the last step.
- The README, INSTALL.md and docs/dependencies.md say what a call needs on
  a Mac, in one order: Homebrew, then `brew install ffmpeg`, then the
  speech server, then the phone link. The README had said the Command Line
  Tools alone would do, and named ffmpeg nowhere; a Mac with no Homebrew
  had no way to get it. A call without Homebrew is the workaround case,
  which the docs do not cover.
- INSTALL.md section 2 gives upgrade and reinstall each its own labelled
  block. One block held both, so a paste ran both. Running the setup again
  after exit 4 is a bullet with its own block; it had sat in the paragraph
  on its exits.
- The README and INSTALL.md give the two lines that put Claude Code on your
  PATH. Its installer does not change your PATH: run before uv's, it prints
  `~/.local/bin is not in your PATH`, and a new terminal has no `claude`.
- INSTALL.md section 4 makes turning the mail hooks on a step you take, and
  gives the file to make and its content. It had said the first run tells
  you so; the plugin writes the file with the hooks off at the first tool
  call, and tells only the agent.
- INSTALL.md says a plugin installed from your own clone runs in place, from
  the clone. It had said such a plugin runs from a copy in Claude Code's
  plugin cache. The kit's own plugins still run from their copy.
- INSTALL.md section 5 says that from sessionvoice 0.3.0 a bare
  `ears services install` refuses until you give `--agent NAME` or
  `--no-agent`, and which warnings a Mac with no postfix can ignore: the two
  about postfix, never the one about `--agent`.
- INSTALL.md section 1 counts the 8 GB or so that macOS takes for itself in
  its first minutes on a fresh install, and the sizes measured on a walk.
- INSTALL.md section 7 explains why `sessionview install --check` says
  `not ready` when only `neomutt` is missing, and the question
  `sessionview agents` asks the first time it opens.
- INSTALL.md warns that Claude Code's folder-trust prompt has "No, exit"
  ready (section 4), and that `/exit` asks one more question while the
  pager's monitor runs (section 8).
- INSTALL.md's MEASURED tags no longer carry a date. Each names what ran
  and on which versions.
- The MEASURED claims in docs/agent-letter.md and site/README.md no longer
  carry a date either. Each keeps what ran, the version and the OS.
- No command the docs give you to paste ends in a `#` comment any more:
  the README's Quick start and Development blocks, INSTALL.md's speaker
  names, docs/components.md's first commands and site/README.md. In a Mac's
  zsh a pasted `#` is a word, so `session list   # your live sessions`
  ran `session list` with four more words, and a comment's apostrophe
  opened a quote that ate the lines after it. Each explanation is prose
  now, beside its command. AGENTS.md's make targets are a list.
- A value you type into a command is an UPPERCASE word now, the word the
  command's own help uses: `message send TO` in the README's Quick start,
  `--address ADDR`, `--mailbox NAME`, `--agent NAME` and `--box NAME` in
  INSTALL.md, and `SEAT` and `SID` in docs/components.md. The sentence
  before each block says what goes in its place. A `<box>` is a redirection
  in zsh and in bash, so a pasted line stopped on it and did not run.
  docs/family-docs.md's "How a command is written" names the form.
- A test reads every shell block in the docs as zsh reads a paste, and
  fails on a `#` comment, a quote left open or an unquoted `<word>`.
- `sessionkit setup --help`, the operator file it writes and its "set mail
  up by hand" line now say where INSTALL.md is: in the kit's repository,
  https://github.com/sessionkit/sessionkit. INSTALL.md is not in the wheel
  or the sdist, so "See INSTALL.md" named a file an installed kit does not
  have.
- INSTALL.md names 0.3.0 where it said which release the kit installs or
  asks for. It had named 0.2.0 or 0.2.1 for sessionmail, sessiontools,
  sessionphone, sessionview and sessionvoice. Measurements made on 0.2.x keep
  their release and say they are not yet repeated on 0.3.0.
- INSTALL.md no longer says every command answers `--help`. Four
  `sessionview` verbs run instead: `install`, `autostart`, `from` and
  `sidebar`, which opens the sidebar.
- The README's step that turns the mail hooks on no longer writes
  `~/.sessionkit/mail/settings/mail.json` over. The plugin writes that file
  itself, with `"sendmail": "drop"` beside `"hooks": false`, and the old
  `echo` deleted every key but `version` and `hooks`, a carrier set by hand
  included. The step now edits the file when it is there, and writes the
  plugin's own template with the hooks on when it is not.
- The README's mail hooks step now also turns the hooks on in a
  `mail.json` that has no `"hooks"` key, such as one made by hand with only
  a `sendmail` key. It adds `"hooks": true` as the first key and keeps the
  rest. Before, it changed only a `"hooks": false` written on one line with
  no space before the colon, so such a file, or a pretty-printed one with a
  space or a line break there, kept its hooks off. INSTALL.md's postfix
  example now carries `"hooks": true`: sessionmail reads a `mail.json` with
  no `hooks` key as malformed and leaves the hooks off. And INSTALL.md says
  `ears install` downloads the voice-activity model from GitHub, in the
  requirements and in the first checks, where it said only "network".
- A release no longer re-locks the project. `scripts/release.py` runs
  `uv version --frozen`, on a dry run too, and writes the new version onto
  uv.lock's own `sessionkit` line as text, so a release changes no other
  line of uv.lock and resolves nothing. A plain `uv version` re-locked: cut
  before the family's new releases were on PyPI, it failed, and with
  `UV_FIND_LINKS` set it wrote a lock of local paths that the release then
  committed. The script refuses a uv.lock without exactly one root
  `sessionkit` block holding one `version` line, before it writes anything.
  `make release` runs the script with `python3`, not `uv run`, which
  re-locked before the script started.

### Changed

- The README's Quick start makes and enters a project folder
  (`mkdir -p ~/work && cd ~/work`) before `session start claude`, and says
  why: started in the home folder, Claude Code asks macOS for access to
  folders such as Desktop, Downloads, Photos and Media Library.
- The README's Command Line Tools bullet says the dialog can open behind the
  Terminal window, and to look for it in the Dock or with Cmd-Tab.
- The README says `ears install` downloads its voice-activity model from
  GitHub, one pinned release of Silero VAD checked against its SHA-256,
  where it said only "network".
- `sessionkit setup`'s last line is the bare launch step,
  `To hear Delta messages, start Claude with: session start`, when its
  agent is the default seat: no `--agent`, or `--agent` naming the seat's
  word. A bare `session start` takes that seat. With `--agent` naming
  another agent the line still ends `session start NAME`, and with a
  sessiontools that has no default seat it ends `session start claude`.
  INSTALL.md sections 2 and 4 and docs/sessionkit.md quote the bare line.
- INSTALL.md follows sessionmail's mail setup, which now runs `notmuch new`
  once on its own profile to build the index. You no longer run `notmuch
  new` by hand: with notmuch found, one setup run does it all, exit 0; with
  notmuch not found, the first run leaves both notmuch steps `BLOCKED` and
  exits 4, and the run after `brew install notmuch` finishes them. Section
  2 quotes the new numbered list of steps left, section 5 step 3 drops the
  hand `notmuch new`, and the uninstall says setup made the index.
  docs/dependencies.md says the same.
- sessionphone 0.3.1 carries a security fix for the bot's caller check;
  upgrade, and read sessionphone's release notes.

## [0.3.0] - 2026-10-24

### Added

- `sessionkit setup` says when the ears cannot hear you yet. It asks
  `ears backends`, read only, with a 5 second limit, and if the ears'
  voice-activity model is missing it prints one line naming `ears install`,
  just before the launch step. It never runs `ears install`, and the line
  never changes its exit. With no `ears` on the PATH, or no answer, it says
  nothing about the model.
- INSTALL.md says how the plugins reach a session started with
  `--setting-sources ""`: pass `--settings <file>` whose `enabledPlugins`
  names all six, because the kit's plugin stays off without the five it
  depends on. It also says that a `--plugin-dir` holding a plugin of the same
  name replaces the installed one for that session.

### Changed

- The kit needs the family's 0.3.0: sessionmail, sessiontools,
  sessionphone (with its media extra), sessionview and sessionvoice (with
  its capture extra) are each floored at 0.3.0.
- The README's Installation names what the install needs besides macOS and
  Claude Code: Homebrew, or at least Apple's Command Line Tools
  (`xcode-select --install`), because the plugin lines clone with their git
  and the ears build a Swift helper with their `swiftc`. It also gives the
  `ears install` step the plugin lines leave out: it fetches the ears'
  voice-activity model, without which they cannot hear you and
  `ears services install` refuses.
- Phone calls are walked for a session started with `session start <name>`:
  a fresh Mac took a real call, its bot's mail unsigned on the mail drop, and
  Delta messages reached a session started with `session start claude`. A
  plain `claude` session does not hear calls you make to it yet. The README
  and INSTALL.md say so, and keep
  the ears on a real microphone and the uninstall marked not walked.
  INSTALL.md also counts the speech server's disk, its venv (1.2 GB) and
  its models (2.7 GB, fetched on its first request), says the first call is
  silent for about a minute while they download, gives
  `ears services install --agent <name>` (without it nobody is woken when
  you speak), and gives Homebrew's time as a range, 87 to 220 seconds.
- INSTALL.md says that Claude Code's auto mode can refuse an agent's
  `message send` to another agent (`[Create Unsafe Agents]`). It gives the
  fix, a `Bash(message send *)` permission rule, and how to leave auto mode
  (Shift+Tab). Section 5 says the mail path's
  `message subscription add heard+<device>` is refused until your agent is
  an administrator, names the administrators file that lets it through, and
  leaves that path for later.
- The README and INSTALL.md give a safe upgrade, `uv tool upgrade sessionkit`,
  which keeps the Python the install chose, and a safe reinstall,
  `uv tool install --python 3.14 --reinstall sessionkit`. Measured with uv
  0.13.4: a reinstall without the pin drops it, and `--force` without it
  builds the kit again on the Python uv finds. Restarting Claude Code after
  the plugin lines is now a step of its own, before anything that runs a
  plugin's command: a session that was already open does not have them.
  INSTALL.md says where Claude Code reads `.claude/settings.local.json`
  inside a git repository (its root), and that the speech server's models,
  about 2.7 GB, stay in the Hugging Face cache after the uninstall, with the
  lines that remove only those three folders. docs/components.md and the website say
  phone calls are walked on a fresh Mac for a session started with
  `session start <name>`.
- INSTALL.md no longer says that an install without `--python 3.14` gets
  the 0.0.1 placeholder: that placeholder is gone from PyPI. Measured with uv
  0.13.4 and empty uv folders, the install fetches Python 3.15, then refuses,
  exit 1, as unsatisfiable (a voice library has no 3.15 build), and installs
  nothing. The `--python 3.14` advice stays.
- The synthetic dates in the docs and tests fall on one of two days,
  2030-06-09 and 2030-12-08. Where the text says one came before another,
  the earlier one reads 2030-06-09 and the later one 2030-12-08, so the
  order holds. Clock times are unchanged, and release headings keep their
  real dates.
- The README and the agent letter say how your agent talks with the kit: it
  speaks with `mouth say` and listens with `ears-arm`, and uses VoiceMode's
  `converse` only when you ask for converse by name. Both quote the rule from
  sessionvoice's ears skill. The agent letter has a second block to copy into
  your letter.
- docs/session.md is sessiontools' page for `session` now, not a stub: each
  verb, its form and one example. docs/ears.md and docs/mouth.md are
  imported again from sessionvoice: `ears services install` refuses with no
  `--agent NAME` or `--no-agent`, and the mouth's queue is 0700 and every
  line picks its device in one order, ending at the system default output.
- docs/session.md is imported again from sessiontools. Its two synthetic
  dates now fall on the two days, 2030-06-09 and 2030-12-08, and
  `session settings` lists `phone` among the tools it can pick.
- The tree spec's package map names the `phone` tool, in the `phone`
  package, as sessiontools' map does. Its host file is
  `~/.sessionkit/phone/settings/phone.json`.

### Fixed

- INSTALL.md's uninstall gives the plugin lines for each install route. A
  kit install removes the one `sessionkit` marketplace, then deletes
  `~/.claude/plugins/cache/sessionkit`, where its six plugins' copies stay
  after the remove. Before, it gave only the clones route's five
  marketplaces and five cache folders, so a kit install's copies were left
  behind. The README's Uninstall says the copies stay and points at it.

## [0.2.1] - 2026-10-22

### Added

- A dependency gate in the tests. The kit's ruled dependency list (the five
  family packages floored at 0.2.0, sessionmail, sessionphone and
  sessionvoice at 0.2.1, sessionphone with its media extra and sessionvoice
  with its capture extra) lives in one place,
  `tests/_ruled_deps.py`, with the ruling beside it.
  `tests/test_dependency_gate.py` holds pyproject.toml, the built wheel's
  `Requires-Dist` and uv.lock to it, and `make test` fails, naming the
  package and the drift, when any of them departs from it.
- `sessionkit setup` defines your assistant, so its Claude hears Delta
  messages. It writes the agent file `session start` reads,
  `~/.session/agents/claude.md` (not keyed, never over one already there),
  asks mail setup for the agent's box, `claude`, and ends with the one launch
  step: "To hear Delta messages, start Claude with: session start claude".
  `--agent NAME` names another assistant; two windows started as one name
  share its box. INSTALL.md's first agent starts with `session start claude`.
  No Delta message has yet been walked to a session started this way.

### Changed

- The README is rewritten for 0.2.0, short and install first. It leads with
  `uv tool install --python 3.14 sessionkit` and the one-step plugin install,
  which works at 0.2.0; the plugins-from-your-clones route is gone from it. It
  says why the Python pin, that a Command Line Tools dialog may come first,
  how to install the calls pack on 0.2.0, that mail works inside a session,
  and that `mouth say` needs `--device`. It says phone calls are installed,
  never that they work: their setup is not yet available on a fresh Mac, and
  it links sessionphone's own docs. Everything else is one line and a
  link. The commands, services, folders and logs move to
  `docs/components.md`, and the family's configuration pages to
  `docs/configuration.md`. A new test, `tests/test_readme_links.py`, holds
  the README to reference-style links, relative for the kit's own files, no
  emoji, and labels that all resolve.
- The five family packages are floored at 0.2.0, sessionmail,
  sessionphone and sessionvoice at 0.2.1, and sessionphone comes
  with its `media` extra, so the kit's install includes the phone's calls
  packages (aiortc, av and their dependencies). Installed is not set up:
  a call's setup is not yet available on a fresh Mac, and INSTALL.md
  section 6 points to sessionphone's own docs. The version is `0.2.1` in
  `pyproject.toml`, mirrored into `.claude-plugin/plugin.json` and
  `marketplace.json`, and `uv.lock` is re-locked against the 0.2.0 and
  0.2.1 releases on PyPI. pyproject gains `readme = "README.md"`, so the
  published page has a description.
- The README's `sessionkit --version` sample and INSTALL.md's voice and
  phone lines are re-measured on the 0.2.1 children: section 5's
  `ears services install --dry-run`, section 8's
  `ears services uninstall --dry-run` and `sessionphone bot uninstall
  --help`, and the three senders read in their 0.2.1 source.
- INSTALL.md section 2 follows 0.2.x: 14 commands install, the install
  size is measured (61 packages, about 93 MB downloaded, about 280 MB on
  disk), the calls packages download with the rest at `uv tool install`,
  and a Linux line names the PortAudio library sessionvoice's
  `sounddevice` needs there. On a fresh Mac `sessionkit setup` makes your
  box, writes the operator and exits 4 while notmuch is missing; the 0.1.0
  refusal text is gone. The agent letter's pager notes (`pager mute`,
  `pager unmute`, `pager stop --kill`, the monitor's off switch) and its
  `memory run` opt-in are marked as measured on sessionmail 0.2.0.
- INSTALL.md drops what 0.1.0 needed, now that the kit floors every family
  package at 0.2.0. The intro no longer says mail needs postfix or a later
  release. Section 4: the pager monitor, its off switch and `pager mute` /
  `pager unmute` are measured on sessionmail 0.2.0, and mailing your agent
  goes by the file drop. Section 5: the steps are sessionvoice 0.2.0's, the
  job labels are measured on it (`dev.sessionkit.voice.*`, four agents
  including ears-mail), the plugin `bin/ears` and `ears-arm` detours for
  0.1.0 are gone, and the mail steps say sessionmail 0.2.0 is the release
  the kit installs. Section 7 loses its three 0.1.0 gaps.
- INSTALL.md section 8, the uninstall, drops its 0.1.0 branches: the plugin
  `bin/ears` route and the warning that `ears services uninstall` has no dry
  run are gone. Its dry run, the `sessionphone bot uninstall` help and
  `uv tool uninstall sessionkit` (14 commands) are measured on this release.
  Section 4's monitor paragraph names the sessionmail plugin section 3
  installs, not a clone; section 2's assistant step is measured on this
  release; section 1's kit size agrees with section 2's.
- The agent letter says the trust-registry refusal is sessionmail 0.2.0's:
  that release already names the key, says no registry is created and
  points at the doc (read in its source). INSTALL.md section 6's boxes line
  is measured on sessionmail 0.2.0, and names the agent's box `claude`.
- `docs/ears.md` is re-imported from sessionvoice. Its turn-mail passage no
  longer says the launch agents deliver nothing, or that a heard turn reads
  as plain mail, "until sessionmail" ships something. It says how
  sessionmail 0.2.0's mail drop delivers the turns with no mail server,
  that the `heard` box must exist first (`message setup --box heard`), and
  how to send by postfix instead.
- Phone calls are installed, not yet walked, and the words follow
  sessionphone 0.2.1: whether its bot signs follows the mail carrier, and
  under the drop it needs no key. The README's calls passage is one line
  and a link to sessionphone's own page on it, `docs/bot-mail-signing.md`,
  and its 0.2.0 hand-install of the calls pack is gone. The quick start
  sends you to `session start claude`, never a bare `claude`, and says
  why. INSTALL.md section 6 says the carrier is the `sendmail` setting,
  not whether postfix is installed, and names the two things the bot's
  mail needs to reach Claude: the agent's box, and Claude started as the
  agent. The site's Status and `docs/components.md` agree. No fresh Mac has
  walked a call yet, so nothing says calls work.

## [0.2.0] - 2026-10-21

### Added

- `sessionkit setup` sets up mail first. It runs sessionmail's mail setup
  verb, `message setup`, before it writes the operator, because that verb
  makes the operator's box. A sessionmail without the verb gets the step
  printed, and the operator half still runs. A new exit, 4: the operator is
  set and mail steps are left for you. An operator file stranded at the
  0.1.0 place stops the run before mail setup, so nothing is made. INSTALL.md's
  "Mail between agents" follows sessionmail 0.2.0: the file drop is the
  default, with nothing to set, so the `~/.zshenv` lines go; postfix is
  opt-in, named by `sendmail` in mail's settings file, and nothing in the
  kit or in mail setup edits it. Mail setup makes the boxes (instead of
  `mkdir`) and writes sessionmail's own notmuch profile; a notmuch config of
  your own is never read or written, and the one `notmuch new` runs on that
  profile after the first setup run. The phone bot, the mouth's notices and
  ears-mail ride the drop from their next releases. The uninstall removes
  the profile and its index with the mail. The agent letter notes how wake
  items meet the trust registry. All of it waits on sessionmail 0.2.0, not
  released yet.
- `sessionkit setup --mailbox NAME` asks mail setup to make NAME's box as
  well (`--box NAME`), so a named box on a fresh install is there before the
  operator is written. With no `--mailbox` it asks for no box: on a fresh
  install mail setup makes only the box named for the account. The account
  name the operator defaults to is case-folded, as mail setup folds it, so
  it names the box that was made.
- Configuration docs. `docs/configuration.md` says what the kit itself
  configures: the operator file `sessionkit setup` writes, the install's
  flags, the plugin's manifests and the variables `make` reads.
  `docs/settings.md` is the family's settings guide: where the files live
  today and where they are moving, the five layers and how they stack, a
  table of each package's settings page with whether it follows the layers
  yet, and the kit's own `operator` keys. The README gains
  `## Configuration`, one absolute link to each package's configuration
  page, and `## Logs`, where each package logs, ending on the Health line.
- The settings specification. `openspec/specs/settings/spec.md` states
  what the settings cascade requires: one file per tool at each layer, the
  order the layers stack in, a command-line flag above them for one run,
  `_locked`, the agent layer, how a launch's environment becomes a
  setting, drop-in directories and how a tool moves to the new paths.
  `openspec/specs/tree/spec.md` states where a session's, a seat's and an
  agent's files live, and the homes. Each lists what is not
  yet specified. `docs/settings.md` links both. The release archive ships
  `openspec/specs/` and leaves out `openspec/changes/`, the specs' working
  drafts (`.gitattributes`).
- The AGENTS.md archive rule. `docs/family-conventions.md` gains a
  Documentation item, beside "AGENTS.md holds the instructions": AGENTS.md
  ships in the release archive (it is never export-ignored), and stands
  alone there. Every link or repo path it names is in the archive, and it
  names no host, task id, person or agent name; notes for the maintainers'
  own machines go in CLAUDE.md, below the import.
  `scripts/check_agents_archive.py <repo>` is its check: it reads
  `git archive HEAD` and exits 1 on a missing AGENTS.md or a dead
  reference. It lists task ids, and any host the caller names with
  `--host`, for a person to read. sessionkit and sessionphone meet it. The
  "AGENTS.md holds the instructions" item is measured again: every repo but
  sessionview meets it now.
- The CHANGELOG rule. `docs/family-conventions.md` gains a Documentation
  item, beside "CHANGELOG in Keep a Changelog form": one bullet for every
  change a user would notice, fixes too (under `### Fixed`), while
  test-only, vendoring and CI changes skip it. Every `ready/` tag's message
  carries exactly one line, `Changelog: yes` or
  `Changelog: none, no user-visible change`, and the item gives the
  command that checks it. No repo meets it yet, and no tooling checks it.
- The README shape and its template. `docs/family-conventions.md` gains a
  Documentation item, "README in the family's 12-section shape": the five
  H2s every family README started from stay, Configuration and Logs are the
  must-haves, and two choices are still open (monitoring's own section, the
  name "Running"). Each of the six repos is measured against it; none meets
  it yet. `templates/README.md` is the shape as a file to copy, each section
  with a one-line comment. The five-H2 item's measure is corrected:
  sessiontools no longer has the five.
- `sessionkit --version` (and `-V`): the kit's installed version, then
  each family package's, one per line, read from the installed metadata.
  A package that is missing prints `not installed`. Before this, the flag
  did not exist (exit 2).
- `sessionkit setup [--mailbox NAME | --address ADDR] [--dry-run]`: writes
  you as the operator, the human your agents ask, in one new file,
  `~/.settings/session/session.d/10-operator.json`. It writes a mail box
  only if sessionmail has a box by that name, and otherwise refuses (exit 1)
  and says how to name yourself. It never writes `privileged`, so the
  operator alone is privileged. It never overwrites an operator already set,
  never writes past a settings file it cannot read, and no environment
  variable changes what it writes. INSTALL.md section 2 runs it last in the
  install block, and its "Operator and administrators" part says how to add
  an administrator.
- `LICENSE`: the kit is licensed AGPL-3.0-or-later, and the file is
  byte-identical to the five children's. `pyproject.toml` declares it
  (`license = "AGPL-3.0-or-later"` and `license-files = ["LICENSE"]`), so
  the wheel and the sdist carry it. Before this, the kit had no licence
  file and declared none.
- INSTALL.md section 4 gains "Your first agent, in tmux": get tmux from
  Homebrew (it brings no Python; the kit's Python stays uv's), start a tmux
  session, start a plain agent in it with `session start`, and have it run
  `pager listen`. Mailing it waits on the mail-server step, which has no
  runbook yet, and the section says so.
- The tree spec says what a package's directory under `~/.sessionkit/`
  holds beside `settings/`: the package's state and secrets, never inside
  `settings/`, and nothing that reads settings reads them. The first such
  folder is the `session` tool's account folder,
  `~/.sessionkit/tools/accounts/`, with the account registry, config, host
  ledger, token backups and a short-lived setup folder. The folders the
  tool makes there are 0700, an existing folder keeps its mode, and every
  file the tool writes is 0600. The old location moves only by an
  operator's explicit step. The item leaves the spec's "not yet specified"
  list.

### Changed

- The tests that check setup writes no private word, and that its source
  holds none, no longer carry their own word list. They read the private
  scan list `make scan` uses, from the file `SESSIONKIT_SCRUB_RULES` names,
  and test every row of it, with a planted word from each row as a positive
  control. Without the variable they skip, and the run's summary counts the
  skips and names the variable to set. A failure names a row, never a word.
- The family's conventions are split into one file per area:
  `docs/family-build.md`, `docs/family-docs.md`,
  `docs/family-file-structure.md`, `docs/family-release.md` and
  `docs/family-tests.md`, each linked from `docs/family-conventions.md`.
  The Documentation items named in the bullets above (the AGENTS.md archive
  rule, the CHANGELOG rule, the README shape) are now in one file per
  governed file, unchanged: `docs/family-docs-agents.md`,
  `docs/family-docs-changelog.md` and `docs/family-docs-readme.md`, beside
  `docs/family-docs-license.md`, with `docs/family-docs.md` as their hub.
  The tests read each rule from its own file. Like
  `docs/family-conventions.md`, the new files are maintainers' notes: the
  release archive leaves them out (`.gitattributes`).
- Settings live in `~/.sessionkit/<package>/settings/`. `sessionkit setup`
  writes the operator to
  `~/.sessionkit/tools/settings/session.d/10-operator.json`, and the docs
  name each package's settings folder: `tools`, `mail` and `voice`. No
  variable moves the folder, and nothing reads the old one: if the operator
  file an earlier release wrote is still there and none is in the new
  folder, `setup` writes nothing, names both files and exits 1. The
  uninstall steps remove only the kit's settings files there, and keep
  `claude-code.json`.
- INSTALL.md's voice steps follow sessionvoice 0.2.0. Section 5 says the
  speech server is found or installed by `ears services install` (mlx-audio
  on port 8890), which now loads four LaunchAgents, `com.sessionvoice.*`, and
  includes ears-mail. On 0.2.0 it runs from the kit's own `ears`; on 0.1.0,
  what PyPI has today, the plugin `bin/ears` step stays, tagged as 0.1.0's,
  for the install and the uninstall. Section 5 gains an optional speaker
  names step (`ears services install --only speakers`, then
  `ears speakers enrol`) and a link to sessionvoice's hosted speech endpoint
  for the mouth. The 0.1.0 differences stay in section 7's known gaps (no
  speech server, and the keeper the kit's `ears` cannot find), and section 8
  says 0.2.0's `ears services uninstall` honours `--dry-run`. Step 4 says
  0.2.0 puts `ears-arm` on the Bash tool's PATH through the plugin's
  `bin/ears-arm`, and keeps 0.1.0's full cache path for 0.1.0.
- INSTALL.md names a mail path for a Mac with no postfix (SK-95). Section
  5's "Mail between agents" is now its own heading with two branches:
  already have postfix, nothing to do; no postfix, turn on sessionmail's
  file drop, labelled experimental and needing sessionmail 0.2.0, which is
  not released yet. Its steps, each tagged as measured or not yet:
  `SESSIONMAIL_SENDMAIL=drop` and `MAGICDNS_SUFFIX` in `~/.zshenv`, each
  recipient's box made first, `jq`, same Mac only. The intro, section 4's
  "Mail it", ears-mail's line, the known gap for mail and the uninstall
  point at it, and the README's "Not yet" line links to it. ears-mail
  still needs postfix.
  The drop does not reach jobs launchd starts, and the section names all
  three that send mail: the phone bot, the mouth's notices and ears-mail's
  heard turns, with the fixes not yet released (EARS-381, SM-660, SM-847).
- `CHANGELOG.md` merges with `merge=union` (`.gitattributes`), so two
  branches that each add a bullet under `[Unreleased]` no longer conflict
  (SK-91; sessionvoice made the same change, EARS-356).
  `tests/test_changelog_union.py` replays a real conflict from this repo's
  history (SK-89) with and without it, and fails on a duplicated bullet,
  one way union damage shows. Union keeps both versions of an edited bullet
  without a conflict, and can bring a removed word back, so `AGENTS.md` says
  never to rewrite or delete a bullet that has landed on master, and that a
  change that removes words merges on its own or is scanned again.
- The package summary, the line PyPI shows under the name, now reads
  "Session Kit gives your Claude Code sessions voice, mail, a phone line
  and a tmux sidebar, in one install." It used to end "Name reserved; the
  tool follows." and left out voice. `.claude-plugin/plugin.json` and the
  kit's entry in `marketplace.json` carry the same line.
- `sessionkit --help`, the package docstring and the sessionkit skill's
  description and opening line now say the same summary line. They used to
  say "Session Kit: the session family in one install - mail, phone, view
  and tools for coding agents", which left out voice.
- The manual install no longer installs atomnote. INSTALL.md section 3's
  loop names the five children only, and `claude plugin list` should show
  five plugins. atomnote is now its own line, marked optional, for a reader
  who wants atomic notes. README's uninstall loop removes the five, and
  atomnote's marketplace if you added it.
- INSTALL.md and README no longer mention atomnote. It is not in the 0.2.0
  release set, so the optional install line in INSTALL.md section 3 and the
  uninstall lines for it, in INSTALL.md section 8 and README, are gone. The
  install and uninstall cover the five plugins only.
- Release metadata for 0.2.0. The version is `0.2.0` in `pyproject.toml`,
  mirrored into `.claude-plugin/plugin.json` and `marketplace.json`, and
  `uv.lock` is re-locked to match. The classifier is now
  `Development Status :: 3 - Alpha` (was `1 - Planning`). Every author is
  the one project author, `mike@sessionkit.ai`: in pyproject, in plugin.json, and as
  the marketplace owner and each listed plugin's author. sessionphone's
  entry named a different author before this. `[project.urls]` and plugin.json's
  `homepage` and `repository` point at
  `https://github.com/sessionkit/sessionkit`. The five family pins stay at
  `>=0.1.0` until the children's 0.2.0 releases are on PyPI.
- `.gitattributes`: `/CLAUDE.md export-ignore`. CLAUDE.md stays in the tree
  and in history, but `git archive` and the GitHub tarball leave it out, so
  `claude plugin validate --strict` passes on the shipped archive.
- `make scan` finds the scanner on the PATH: with `SESSIONKIT_SCAN` unset
  it runs `release-scan` from the PATH. A `SESSIONKIT_SCAN` you set, in the
  environment or as `make scan SESSIONKIT_SCAN=...`, still wins. With
  neither, it exits 2 and its message names both lookups. Before this,
  `make scan` exited 2 whenever `SESSIONKIT_SCAN` was unset.
- `requires-python` is now `>=3.11,<3.15` (was `>=3.11`). The kit declares
  only the Python versions it can install on. onnxruntime, which the kit
  pulls in through `sessionvoice[capture]`, ships wheels for CPython 3.11
  to 3.14 and no source distribution, so on CPython 3.15 the install
  failed. `uv.lock` is re-locked for the new range and no package version
  changed. The lock-wheel test in `tests/test_lock_wheels.py` checks the
  range against `uv.lock`, and it passes now.
- INSTALL.md section 8, Uninstall, removes everything the install put
  down, in reverse order: part A the program (the phone bot, the voice
  jobs, the plugins and their cached copies, the kit command, the
  caches), part B your data, only if you choose it. It warns that
  `ears services uninstall --dry-run` is not a dry run.
- The docs say the pager monitor is on by default (SM-726). INSTALL.md
  section 4, the README's Usage and `docs/agent-letter.md` no longer send
  you to sessionmail's retired `plugins/pager-monitor` to turn it on: the
  sessionmail plugin that section 3 installs runs `pager listen --monitor`
  itself. Its off switch and `pager mute` / `pager unmute` are marked NOT
  YET, because the 0.1.0 `pager` on PyPI has none of them.
- `docs/agent-letter.md` says what `pager off` and `pager stop` do in
  each sessionmail. With the 0.1.0 `pager` from PyPI they end the monitor
  for good. From the next release (SM-726) they refuse on the monitor
  (exit 4) and name `pager mute` and `pager stop --kill`.
- The dates the docs and tests give for a measurement or a ruling are
  synthetic now, in a year that has not come yet. Most of them read the
  same date. Where the text says one came before another, the earlier one
  is a day or two before it, so the order holds. Release headings keep
  their real dates, and no clock is faked.
- INSTALL.md names the launchd labels by the family's one scheme,
  `dev.sessionkit.<package>.<job>`: the voice's jobs are
  `dev.sessionkit.voice.mlx-audio` and `dev.sessionkit.voice.ears-<name>`.
  The old forms, `com.sessionvoice.*` and 0.1.0's `com.voicemode.ears-*`,
  stay only as history: the voice install retires the old form. The
  uninstall's `launchctl list` look and check find the new labels as well
  as the old. The kit itself still ships no launchd job.

### Fixed

- `uv tool install sessionkit` now puts every child command on the PATH.
  The kit re-declares sessionview's four commands (`sessionview`,
  `sessionview-config`, `sessionview-session`, `sessionview-messages`) and
  sessionvoice's `talk`, re-measured from each child's built wheel. The
  `pyproject.toml` comment that said sessionview declares no commands is gone.
- A convention test no longer fails on a machine with a global git
  `core.hooksPath`: the throwaway repo it commits in now ignores the
  reader's own hooks.
- The tests' throwaway git repos now ignore git config passed in the
  environment as well: each drops every `GIT_*` variable before it
  commits, so `GIT_CONFIG_COUNT` forcing `commit.gpgsign` no longer fails
  them.

- The release archive no longer ships the maintainers' notes:
  `docs/family-conventions.md`, `docs/pre-public-checklist.md` and
  `docs/release-numbering.md` are export-ignored. They stay in the tree and
  in history. AGENTS.md, `docs/troubleshooting.md` and the README template
  no longer link them, and the tests that read them skip in an archive and
  still run in a checkout.
- INSTALL.md section 3 no longer says the repositories are private and that
  a stranger stops there. It names the clone source,
  `https://github.com/sessionkit/<name>`, marked not yet measured from a
  clean Mac.
- The overview page under `site/` drops its internal `pending` notes and
  the stale "coming" marks: 0.1.0 is on PyPI, and the troubleshooting hub
  and the agent letter have landed.
- The README's links to INSTALL.md and `docs/agent-letter.md` work on
  PyPI. The README is the package's PyPI page, and PyPI cannot follow a
  relative link, so each one 404'd there. They are absolute now, at
  `https://github.com/sessionkit/sessionkit/blob/HEAD/<path>`.
- The docs name sessionview's settings where they live now,
  `~/.sessionkit/view/settings/`. `docs/settings.md` gives its home file as
  `~/.sessionkit/view/settings/view.json`, and INSTALL.md's uninstall
  removes that folder with the other packages' settings folders, no longer
  the old folder in your home directory. The `.sessionview` files in a
  store or a project keep their name. The uninstall also removes the
  sidebar's state folder by its name now, `~/.local/state/sessionview`, as
  well as by its old name.
- INSTALL.md's uninstall names the `session` tool's account folder,
  `~/.sessionkit/tools/accounts/`, instead of leaving it on disk without a
  word. Part B gains an Accounts item: what the folder holds (the account
  registry, its config, the host ledger and the backups of each token
  `session account use` replaced), that part A and the Settings item leave
  it, and the one line that deletes it, with a warning that the backups
  are account tokens, so a reader who keeps the accounts skips it. The
  Settings item says each package keeps its state and secrets beside
  `settings/`, pointing at the tree specification.
- The docs name `master`, the branch the public repositories are on. Their
  links named a branch the repositories do not have, so they 404'd.
  INSTALL.md's fresh clone for a plugin with nothing checked out says
  `-b master`, and says that line has not yet been run. The links into
  this repository, in README.md and `docs/`, are relative now, so they
  open from a checkout or an editor. This undoes the change above that
  made the README's links absolute for PyPI: on the package's PyPI page,
  the README's links into this repository do not open. The links into the
  other family repositories stay full and point at each repository's
  default branch, `HEAD`, so they name no branch, and each one's text
  names the package and the file. A test fails if a shipped file names a
  branch in a link into a family repository, clones with the old branch,
  or links into this repository by a full URL.
- INSTALL.md's uninstall deletes the transcript of what the ears heard
  where a fresh install writes it. Part B's Voice item deleted it only in
  `~/.voicemode`, but a fresh install keeps it in `~/.sessionvoice`, so it
  stayed on disk. The item now deletes `~/.sessionvoice` and `~/.ears`
  whole, and it names what they hold: the transcript, who spoke each turn,
  the pairing token, the mouth's kept lines, and the clips recording keeps
  when it is on. On a host where sessionvoice uses `~/.voicemode` (an older
  sessionvoice wrote there, or VoiceMode's converse wrote the transcript
  first), it deletes only the files there that are sessionvoice's alone. The
  transcript in `~/.voicemode`, its lock, and the two folders VoiceMode
  shares go only if you do not use VoiceMode, since VoiceMode writes the
  same transcript. The item says where to look when `SESSIONVOICE_HOME`,
  `VOICEMODE_BASE_DIR` or `EARS_HOME` names another folder. Mail deleted
  every box in `~/.mail/agents`, the mouth's queue with them, but
  VoiceMode's mouth queues in that same box, `~/.mail/agents/mouth`. Mail
  now deletes every box but that one, and the mouth's box goes only if you
  do not use VoiceMode. Part A
  deletes the call listeners' state, the memory command's cache and the
  voice's audio device list. Session records delete the session list's
  state. Accounts deletes the account folder from before the move,
  `~/.config/sessiontools/`, with the same token warning. Settings says the
  voice's speech keys are in its settings folder. The voice jobs' check
  says to wait a few seconds, since a job still exiting stays listed.

## [0.1.0] - 2026-10-10

### Added

- sessionkit, born 2030-06-09.
- The family in one install (SK-8): the package depends on sessionmail,
  sessiontools, sessionphone, sessionview and sessionvoice (unpinned in
  this release) and re-declares every child command (`message`, `pager`,
  `memory`, `session`, `sessionphone`, `ears`, `ears-serve`, `mouth`); the
  plugin depends on the five, and the marketplace lists them. Their
  sources are to be published at `github.com/sessionkit/<name>`.
