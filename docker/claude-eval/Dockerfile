# ホストの ~/.claude と ~/.cursor をマウントしない評価用イメージ。
FROM node:22-bookworm-slim

ARG CLAUDE_CODE_VERSION=2.1.331
ARG OPENWIKI_VERSION=0.9.0
ARG LANGSMITH_PLUGINS_COMMIT=bad300293b01e60ad4e0a5e323c72e0cd2cf79f2

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        git \
        jq \
        python3 \
        ripgrep \
    && rm -rf /var/lib/apt/lists/* \
    && npm install -g \
        "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
        "openwiki@${OPENWIKI_VERSION}" \
    && mkdir -p /opt/langsmith-claude-code-plugins \
    && git -C /opt/langsmith-claude-code-plugins init -q \
    && git -C /opt/langsmith-claude-code-plugins remote add origin https://github.com/langchain-ai/langsmith-claude-code-plugins.git \
    && git -C /opt/langsmith-claude-code-plugins fetch --depth 1 origin "${LANGSMITH_PLUGINS_COMMIT}" \
    && git -C /opt/langsmith-claude-code-plugins checkout -q FETCH_HEAD \
    && test -f /opt/langsmith-claude-code-plugins/plugins/langsmith-tracing/bundle/dispatch.js \
    && useradd --create-home --shell /bin/bash runner \
    && mkdir -p /workspace /tmp/openwiki-config \
    && chown runner:runner /workspace /home/runner /tmp/openwiki-config \
    && chmod 1777 /workspace

COPY --chmod=755 entrypoint.sh /usr/local/bin/claude-eval-entrypoint
RUN git config --system --add safe.directory /workspace

USER runner
WORKDIR /workspace
ENV HOME=/home/runner \
    CLAUDE_CODE_USE_BEDROCK=1 \
    OPENWIKI_TELEMETRY_DISABLED=1 \
    OPENWIKI_CONFIG_DIR=/tmp/openwiki-config

ENTRYPOINT ["/usr/local/bin/claude-eval-entrypoint"]
