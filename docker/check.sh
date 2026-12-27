#!/usr/bin/env bash
# Build the runner image and prove that it works: `bash docker/check.sh`. Part of the template's core, like the
# Dockerfile next to it: generated projects build their own image. A person and CI run this same script.
#
# On this machine it runs only docker and basic shell tools, writes only to a temporary folder of its own, and mounts
# the files it needs read-only. Everything else happens inside the image.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

image=qa-runner:check
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# The versions to expect come from the files that pin them.
pinned() {
    local found
    found=$(sed -nE "s#^[^\#]*$1.*#\1#p" docker/Dockerfile)
    [ -n "$found" ] || { echo "docker/Dockerfile pins no version that matches $1" >&2; exit 1; }
    printf '%s' "$found"
}
just_version=$(pinned 'rust-just==([0-9.]+)')
uv_version=$(pinned 'astral-sh/uv:([0-9.]+)@')

echo "== The build context holds only what .dockerignore lets in"
printf 'FROM scratch\nCOPY . /\n' | docker build --file - --output "type=local,dest=$work/context" .
context=$(cd "$work/context" && find . ! -type d | sort)
if [ "$context" != ./tools/gitleaks.py ]; then
    printf 'Expected only ./tools/gitleaks.py in the build context, found:\n%s\n' "$context" >&2
    exit 1
fi

echo "== The image builds"
docker build --file docker/Dockerfile --tag "$image" .

echo "== The tools work for the image's own user"
checks=$(
    cat <<'EOF'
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
EOF
)
read -r python_version <.python-version
docker run --rm \
    --env "JUST_VERSION=$just_version" --env "UV_VERSION=$uv_version" --env "PYTHON_VERSION=$python_version" \
    --volume "$PWD/package.json:/check/package.json:ro" \
    --volume "$PWD/package-lock.json:/check/package-lock.json:ro" \
    --volume "$PWD/.npmrc:/check/.npmrc:ro" \
    --volume "$PWD/tools/gitleaks.py:/check/gitleaks.py:ro" \
    "$image" bash -c "$checks"

echo "The runner image works."
