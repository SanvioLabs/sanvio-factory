# Sanvio Factory's container (SPEC-016): the loop with everything it reaches for, and nothing signed in.
# Build it from the repository's root: docker build -t sanvio-factory container
#
# Every piece is pinned. The base by tag and digest; Node and gh by version and the SHA-256 of their release
# archives; az by version from Microsoft's package source, whose signing key is checked against its fingerprint;
# Claude Code and Codex by version from npm. A sign-in never goes in here: it comes in at `docker run` as an
# environment variable, so `docker history` can't show one. The factory itself isn't in the image either:
# start.py clones it, and the projects, when the container starts.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2

ARG TARGETARCH
ARG NODE_VERSION=24.24.0
ARG NODE_SHA256_AMD64=e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17
ARG NODE_SHA256_ARM64=1d72b6c0f94bed300f455af7a57c373b1b899cf6768c51176b336a200db5de31
ARG GH_VERSION=2.108.0
ARG GH_SHA256_AMD64=09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e
ARG GH_SHA256_ARM64=46bb1b078dc84ce817b6a14dc1eeb3e1d7c7e6c16f61a84b73ed8a2f4466df02
ARG AZ_VERSION=2.94.1-1~bookworm
ARG MICROSOFT_FINGERPRINT=BC528686B50D79E339D3721CEB3E94ADBE1229CF
ARG CLAUDE_VERSION=2.1.353
ARG CODEX_VERSION=0.179.0

# git for the clones and worktrees, procps for the `ps` the loop checks its agents with, tini so a stop reaches
# start.py and nothing it leaves behind lingers as a zombie.
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends git procps tini ca-certificates curl xz-utils gnupg >/dev/null \
 && rm -rf /var/lib/apt/lists/*

# Node, for Claude Code and Codex.
RUN case "${TARGETARCH:-amd64}" in \
      amd64) P=x64; S="${NODE_SHA256_AMD64}" ;; \
      arm64) P=arm64; S="${NODE_SHA256_ARM64}" ;; \
      *) echo "no pinned Node for ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
 && curl -fsSL -o /tmp/node.tar.xz "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-${P}.tar.xz" \
 && echo "${S}  /tmp/node.tar.xz" | sha256sum -c - \
 && tar -xJf /tmp/node.tar.xz -C /usr/local --strip-components=1 --exclude='*.md' --exclude=LICENSE \
 && rm /tmp/node.tar.xz

# gh, for GitHub's issues, labels and pull requests.
RUN case "${TARGETARCH:-amd64}" in \
      amd64) P=amd64; S="${GH_SHA256_AMD64}" ;; \
      arm64) P=arm64; S="${GH_SHA256_ARM64}" ;; \
      *) echo "no pinned gh for ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
 && curl -fsSL -o /tmp/gh.tar.gz "https://github.com/cli/cli/releases/download/v${GH_VERSION}/gh_${GH_VERSION}_linux_${P}.tar.gz" \
 && echo "${S}  /tmp/gh.tar.gz" | sha256sum -c - \
 && tar -xzf /tmp/gh.tar.gz -C /tmp \
 && install -m 0755 "/tmp/gh_${GH_VERSION}_linux_${P}/bin/gh" /usr/local/bin/gh \
 && rm -rf /tmp/gh.tar.gz "/tmp/gh_${GH_VERSION}_linux_${P}"

# az, for Azure Boards and Azure Repos, signed in with a service principal at start. Microsoft's key is taken
# only if its fingerprint is the pinned one, and apt then checks the package against it.
RUN curl -fsSL -o /tmp/microsoft.asc https://packages.microsoft.com/keys/microsoft.asc \
 && test "$(gpg --show-keys --with-colons /tmp/microsoft.asc | awk -F: '/^fpr/ {print $10}')" = "${MICROSOFT_FINGERPRINT}" \
 && gpg --dearmor -o /usr/share/keyrings/microsoft.gpg /tmp/microsoft.asc \
 && rm /tmp/microsoft.asc \
 && echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/microsoft.gpg] https://packages.microsoft.com/repos/azure-cli/ bookworm main" \
      > /etc/apt/sources.list.d/azure-cli.list \
 && apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends "azure-cli=${AZ_VERSION}" >/dev/null \
 && rm -rf /var/lib/apt/lists/*

# The two agents. Either may run; loop.json says which.
RUN npm install -g --no-fund --no-audit "@anthropic-ai/claude-code@${CLAUDE_VERSION}" "@openai/codex@${CODEX_VERSION}" \
 && npm cache clean --force

# The factory user, and the folders start.py uses: /factory for the clones, /state for the loop's records
# (a volume, so they outlive the container), /config for loop.json and company/ (mounted read-only).
RUN useradd --create-home --uid 1000 --shell /bin/bash factory \
 && mkdir -p /factory /state /config \
 && chown factory:factory /factory /state

COPY start.py git-credential-azure /opt/container/

# Claude Code doesn't update itself in here: a new version is a new image.
ENV DISABLE_AUTOUPDATER=1 \
    PYTHONUNBUFFERED=1

USER factory
WORKDIR /factory
VOLUME ["/state"]
ENTRYPOINT ["/usr/bin/tini", "--", "python3", "/opt/container/start.py"]
