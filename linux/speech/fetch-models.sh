#!/usr/bin/env bash
# fetch-models.sh - download the Linux speech server's models, and check them.
#
# Reads MODELS beside this script (path, bytes, sha256, url per line), and for
# each file that is not already there with the right sha256: downloads it to
# <dir>/<path>.part (resuming a part that is already there), checks its size
# and sha256, and only then moves it into place. A file that does not match is
# deleted, never kept. About 1 GB in all, once.
#
# usage: fetch-models.sh [--check] [DIR]
#
#   DIR      where the models go (default: $SESSIONKIT_SPEECH_HOME/models, else
#            ~/.local/share/sessionkit-linux/speech/models)
#   --check  download nothing: exit 0 when every file is there and matches,
#            1 when one is missing or wrong (it names each)
#
# Exit: 0 every file is in place, 1 one could not be fetched or did not match, 2 usage.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIST="$HERE/MODELS"
CHECK=no
DIR=""

say() { printf '%s\n' "$*" >&2; }
usage() { sed -n '2,18p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=yes; shift ;;
    -h|--help) usage; exit 0 ;;
    -*) say "fetch-models: unknown option $1"; usage >&2; exit 2 ;;
    *) [ -z "$DIR" ] || { usage >&2; exit 2; }; DIR="$1"; shift ;;
  esac
done
DIR="${DIR:-${SESSIONKIT_SPEECH_HOME:-$HOME/.local/share/sessionkit-linux/speech}/models}"
[ -f "$LIST" ] || { say "fetch-models: no $LIST"; exit 1; }

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  else
    shasum -a 256 "$1" | awk '{print $1}'
  fi
}

size_of() { wc -c < "$1" | tr -d ' '; }

# A file that is there with the right size is trusted on a re-run only when its
# sha256 was checked before: the check is recorded beside it, so a second run
# does not hash a gigabyte again.
verified() {  # verified FILE BYTES SHA
  local file="$1" bytes="$2" sha="$3"
  [ -f "$file" ] || return 1
  [ "$(size_of "$file")" = "$bytes" ] || return 1
  if [ -f "$file.sha256" ] && [ "$file.sha256" -nt "$file" ] && [ "$(cat "$file.sha256")" = "$sha" ]; then
    return 0
  fi
  [ "$(sha256_of "$file")" = "$sha" ] || return 1
  printf '%s\n' "$sha" > "$file.sha256"
  return 0
}

bad=0
while IFS=$'\t' read -r path bytes sha url; do
  case "$path" in ''|'#'*) continue ;; esac
  file="$DIR/$path"
  if verified "$file" "$bytes" "$sha"; then
    say "fetch-models: ok       $path"
    continue
  fi
  if [ "$CHECK" = yes ]; then
    say "fetch-models: MISSING  $path"
    bad=1
    continue
  fi
  mkdir -p "$(dirname "$file")"
  rm -f "$file" "$file.sha256"
  say "fetch-models: fetching $path ($((bytes / 1048576)) MB)"
  if ! curl -fL --retry 5 --retry-delay 2 -C - -sS -o "$file.part" "$url"; then
    # a stale part can refuse to resume (HTTP 416): start that one file again
    rm -f "$file.part"
    curl -fL --retry 5 --retry-delay 2 -sS -o "$file.part" "$url" \
      || { say "fetch-models: could not fetch $url"; bad=1; continue; }
  fi
  if [ "$(size_of "$file.part")" != "$bytes" ] || [ "$(sha256_of "$file.part")" != "$sha" ]; then
    say "fetch-models: $path does not match its size and sha256; deleted, not kept"
    rm -f "$file.part"
    bad=1
    continue
  fi
  mv "$file.part" "$file"
  printf '%s\n' "$sha" > "$file.sha256"
  say "fetch-models: ok       $path"
done < "$LIST"

exit "$bad"
