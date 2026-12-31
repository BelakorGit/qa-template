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
read -r python_version <.python-version
docker run --rm \
    --env "JUST_VERSION=$just_version" --env "UV_VERSION=$uv_version" --env "PYTHON_VERSION=$python_version" \
    --volume "$PWD/package.json:/check/package.json:ro" \
    --volume "$PWD/package-lock.json:/check/package-lock.json:ro" \
    --volume "$PWD/.npmrc:/check/.npmrc:ro" \
    --volume "$PWD/tools/gitleaks.py:/check/gitleaks.py:ro" \
    --volume "$PWD/docker/in-image-checks.sh:/check/in-image-checks.sh:ro" \
    "$image" bash /check/in-image-checks.sh

echo "The runner image works."
