#!/bin/sh
set -u

rc=0
"$@" || rc=$?

if [ "${TRACE_TO_LANGSMITH:-false}" = "true" ]; then
    lock_file="${HOME:-/home/runner}/.claude/state/langsmith_plugins_base/tracer.lock"
    max_sec="${CLAUDE_EVAL_TRACE_FLUSH_SEC:-15}"
    max_ticks=$((max_sec * 4))
    tick=0
    while [ -e "$lock_file" ] && [ "$tick" -lt "$max_ticks" ]; do
        sleep 0.25
        tick=$((tick + 1))
    done
fi

exit "$rc"
