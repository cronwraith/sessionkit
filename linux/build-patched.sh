#!/usr/bin/env bash
# build-patched.sh - the family packages, patched for Linux, as wheels.
#
# The macOS-only code of Session Kit lives in the family packages on PyPI
# (sessionmail, sessiontools, sessionphone, sessionvoice), not in this repo.
# So the Linux fixes to them are patch files, in linux/patches/<name>-<version>/,
# and this script turns them into wheels:
#
#   1. fetch the pinned sdist (linux/patches/SOURCES names its URL and sha256);
#   2. check the sha256, and refuse a file that does not match;
#   3. unpack it and apply the package's patches in name order, with no fuzz,
#      so a patch that no longer fits fails instead of landing somewhere else;
#   4. compile every patched Python file and parse every patched shell script;
#   5. build the wheel with `uv build`.
#
# It prints one wheel path per line on stdout, and everything else on stderr.
# The installer hands each wheel to `uv tool install ... --with <wheel>`, which
# makes uv take the wheel in place of the PyPI copy of the same version.
#
# usage: build-patched.sh [--out DIR] [--cache DIR] [--work DIR]
#                         [--unpack-only] [--offline] [--list] [NAME ...]
#
#   --out DIR      where the wheels go        (default: <cache>/wheels)
#   --cache DIR    where sdists are kept      (default: $SESSIONKIT_LINUX_CACHE,
#                  else ${XDG_CACHE_HOME:-~/.cache}/sessionkit-linux)
#   --work DIR     where sources are unpacked (default: <cache>/src)
#   --unpack-only  stop after step 4 and print each patched tree's path
#   --offline      never download: a missing sdist is an error
#   --list         print "name version patches" for each package, and stop
#   NAME ...       only these packages (default: every package in SOURCES)
#
# Exit: 0 done, 1 a step failed (it says which), 2 usage.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCHES="$HERE/patches"
SOURCES="$PATCHES/SOURCES"

CACHE="${SESSIONKIT_LINUX_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/sessionkit-linux}"
OUT=""
WORK=""
UNPACK_ONLY=no
OFFLINE=no
LIST=no
ONLY=()

say() { printf '%s\n' "$*" >&2; }
die() { say "build-patched: $*"; exit 1; }
usage() { sed -n '2,33p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
  case "$1" in
    --out) [ $# -ge 2 ] || { usage >&2; exit 2; }; OUT="$2"; shift 2 ;;
    --cache) [ $# -ge 2 ] || { usage >&2; exit 2; }; CACHE="$2"; shift 2 ;;
    --work) [ $# -ge 2 ] || { usage >&2; exit 2; }; WORK="$2"; shift 2 ;;
    --unpack-only) UNPACK_ONLY=yes; shift ;;
    --offline) OFFLINE=yes; shift ;;
    --list) LIST=yes; shift ;;
    -h|--help) usage; exit 0 ;;
    -*) say "build-patched: unknown option $1"; usage >&2; exit 2 ;;
    *) ONLY+=("$1"); shift ;;
  esac
done
OUT="${OUT:-$CACHE/wheels}"
WORK="${WORK:-$CACHE/src}"

[ -f "$SOURCES" ] || die "no $SOURCES"

wanted() {  # is package $1 asked for?
  local n
  [ ${#ONLY[@]} -eq 0 ] && return 0
  for n in "${ONLY[@]}"; do [ "$n" = "$1" ] && return 0; done
  return 1
}

sha256_of() {  # the sha256 of file $1, by whichever tool is here
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  else
    shasum -a 256 "$1" | awk '{print $1}'
  fi
}

patches_of() {  # the patch files of $1-$2, in name order, one per line
  local dir="$PATCHES/$1-$2" f
  [ -d "$dir" ] || return 0
  for f in "$dir"/*.patch; do
    [ -f "$f" ] && printf '%s\n' "$f"
  done
  return 0
}

fetch() {  # fetch NAME VERSION SHA URL -> the verified sdist's path on stdout
  local name="$1" version="$2" sha="$3" url="$4"
  local file="$CACHE/sdists/$name-$version.tar.gz" got
  mkdir -p "$CACHE/sdists"
  if [ -f "$file" ] && [ "$(sha256_of "$file")" != "$sha" ]; then
    say "build-patched: $file does not match its sha256; fetching it again"
    rm -f "$file"
  fi
  if [ ! -f "$file" ]; then
    [ "$OFFLINE" = no ] || die "$file is not there, and --offline forbids fetching it"
    say "build-patched: fetching $name $version"
    curl -fsSL --retry 3 -o "$file.part" "$url" || { rm -f "$file.part"; die "could not fetch $url"; }
    got="$(sha256_of "$file.part")"
    if [ "$got" != "$sha" ]; then
      rm -f "$file.part"
      die "$name $version: sha256 is $got, and SOURCES says $sha; nothing was unpacked"
    fi
    mv "$file.part" "$file"
  fi
  printf '%s\n' "$file"
}

check_patched() {  # check_patched TREE PATCH...: every file the patches touch still parses
  local tree="$1" p f first; shift
  for p in "$@"; do
    while IFS= read -r f; do
      [ -f "$tree/$f" ] || die "$(basename "$p") names $f, which is not in the tree"
      case "$f" in
        *.py)
          # compile(), not ast.parse(): only compile refuses a `return` outside a function
          python3 -c 'import sys; compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec")' "$tree/$f" \
            || die "$f does not compile after $(basename "$p")" ;;
        *)
          IFS= read -r first < "$tree/$f" || true
          case "$first" in
            '#!'*bash*|'#!'*/sh*) bash -n "$tree/$f" || die "$f does not parse after $(basename "$p")" ;;
          esac ;;
      esac
    done < <(sed -n 's|^+++ b/||p' "$p")
  done
}

build_one() {  # build_one NAME VERSION SHA URL
  local name="$1" version="$2" sha="$3" url="$4"
  local sdist tree="$WORK/$name-$version" p wheel
  local -a patches=()
  while IFS= read -r p; do patches+=("$p"); done < <(patches_of "$name" "$version")
  if [ ${#patches[@]} -eq 0 ]; then
    say "build-patched: $name $version has no patches in $PATCHES/$name-$version; skipped"
    return 0
  fi
  sdist="$(fetch "$name" "$version" "$sha" "$url")"
  rm -rf "$tree"
  mkdir -p "$tree"
  tar -xzf "$sdist" -C "$tree" --strip-components=1
  for p in "${patches[@]}"; do
    patch -d "$tree" -p1 -F0 -N -s --no-backup-if-mismatch < "$p" \
      || die "$(basename "$p") does not apply to $name $version; nothing was built"
    say "build-patched: $name $version: applied $(basename "$p")"
  done
  check_patched "$tree" "${patches[@]}"
  if [ "$UNPACK_ONLY" = yes ]; then
    printf '%s\n' "$tree"
    return 0
  fi
  mkdir -p "$OUT"
  rm -f "$OUT/$name-$version"-*.whl
  uv build --wheel --out-dir "$OUT" "$tree" >&2 || die "uv build failed for $name $version"
  wheel="$(find "$OUT" -maxdepth 1 -name "$name-$version-*.whl" | head -n 1)"
  [ -n "$wheel" ] || die "uv build left no $name-$version wheel in $OUT"
  printf '%s\n' "$wheel"
}

if [ "$LIST" = no ]; then
  for tool in tar patch python3; do
    command -v "$tool" >/dev/null 2>&1 || die "$tool is not on PATH"
  done
  [ "$UNPACK_ONLY" = yes ] || command -v uv >/dev/null 2>&1 || die "uv is not on PATH"
fi

found=0
while IFS=$'\t' read -r name version sha url; do
  case "$name" in ''|'#'*) continue ;; esac
  wanted "$name" || continue
  found=$((found + 1))
  if [ "$LIST" = yes ]; then
    printf '%s\t%s\t%s\n' "$name" "$version" "$(patches_of "$name" "$version" | sed 's|.*/||' | paste -sd' ' -)"
    continue
  fi
  build_one "$name" "$version" "$sha" "$url"
done < "$SOURCES"

[ "$found" -gt 0 ] || die "no package in SOURCES matches: ${ONLY[*]:-}"
