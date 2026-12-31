#!/usr/bin/env bash
# The checks that docker/check.sh runs inside the runner image, as the image's own user. check.sh mounts this file and
# the ones it reads at /check/, read-only, and passes the versions to expect as JUST_VERSION, UV_VERSION and
# PYTHON_VERSION. It is a file of its own because macOS's bash 3.2 can't parse it as a heredoc inside `$(...)`.
set -euo pipefail
fail() { echo "FAILED: $*" >&2; exit 1; }
same() { [ "$2" = "$3" ] || fail "$1 is '$2', expected '$3'"; echo "ok: $1 $2"; }
at_least() {
    [ "$(printf '%s\n%s\n' "$3" "$2" | sort -V | head -n 1)" = "$3" ] || fail "$1 is $2, expected $3 or later"
    echo "ok: $1 $2"
}

same user "$(id -un)" pwuser
same just "$(just --version)" "just $JUST_VERSION"
same uv "$(uv --version | cut -d ' ' -f 2)" "$UV_VERSION"
same python "$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')" "$PYTHON_VERSION"
uv python find "$PYTHON_VERSION" || fail "uv finds no Python $PYTHON_VERSION"
at_least node "$(node --version | tr -d v)" 22.18
git --version

gitleaks=$(python3 -I /check/gitleaks.py install)
case $gitleaks in
*"is already in $HOME/"*) echo "ok: $gitleaks" ;;
*) fail "Gitleaks was not installed for this user: $gitleaks" ;;
esac

# npm older than 11.10 shows the cooldown but ignores it. A version that must be 100 years old tells them apart.
mkdir /tmp/empty && cd /tmp/empty
at_least npm "$(npm --version)" 11.10
same min-release-age "$(npm config get min-release-age)" 7
if tried=$(npm install --dry-run --ignore-scripts --min-release-age=36500 is-odd@3.0.1 2>&1); then
    fail "npm ignores min-release-age"
fi
case $tried in
*ETARGET*) echo "ok: npm enforces min-release-age" ;;
*) fail "npm install failed for another reason: $tried" ;;
esac

mkdir /tmp/project && cd /tmp/project
cp /check/package.json /check/package-lock.json /check/.npmrc .
npm ci --ignore-scripts
allure=$(npx --no-install allure --version) # on a line of its own: inside echo, a failure would go unnoticed
echo "ok: allure $allure"
