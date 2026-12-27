# The runner image: the devcontainer uses it, and the CI lanes will from P2-06 (section 16). docker/check.sh builds and
# proves it.
# Each image is pinned by tag and digest; the digest decides, the tag says what it is. The Playwright version is the one
# in uv.lock, which a framework test compares.
FROM ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv
# Node 24 brings an npm that enforces min-release-age (11.10 or later, ADR 0025)
FROM docker.io/library/node:24.24.0-trixie-slim@sha256:fc3d17e5f2086c620cceb5410af6a7b1e44e6e3079865fbd991101784c896fe6 AS node

# Ubuntu 26.04 has the Python 3.14 that .python-version asks for
FROM mcr.microsoft.com/playwright/python:v1.65.3-resolute@sha256:2c0aa6ef525a62ef700fadf9265f9a38da60306cbfb8c9fe69815ec98f94d3db

COPY --from=uv /uv /uvx /usr/local/bin/
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm

# The project and uv's cache are often on different file systems, where uv can't link
ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy

# The release cooldown of section 22, for npm installs outside the repository, whose own .npmrc sets it too
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && npm config set --global min-release-age=7

# Outside root's home, which the image's user can't read
RUN UV_TOOL_DIR=/opt/uv-tools UV_TOOL_BIN_DIR=/usr/local/bin uv tool install --no-cache rust-just==1.59.0

# Ubuntu's own user holds UID 1000. The devcontainer gives pwuser the UID of the person who opens it, but not one that
# is taken.
RUN if id ubuntu >/dev/null 2>&1; then userdel --remove ubuntu; fi

USER pwuser
WORKDIR /home/pwuser

# Gitleaks goes into the home of the user that runs it, checked by hash (ADR 0027). The script doesn't stay in the image.
RUN --mount=type=bind,source=tools/gitleaks.py,target=/tmp/gitleaks.py python3 -I /tmp/gitleaks.py install
