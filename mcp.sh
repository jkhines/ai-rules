#!/usr/bin/env bash
# Merges mcpServers from mcp.json into Claude Code, Cursor, OpenCode, Pi, and Google Antigravity MCP configs.
# Run this after editing mcp.json to sync MCP servers into local application configs.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MCP_FILE="$REPO_DIR/mcp.json"
CLAUDE_FILE="$REPO_DIR/.claude.json"
CURSOR_FILE="$REPO_DIR/.cursor.mcp.json"
OPENCODE_FILE="$REPO_DIR/.opencode.mcp.json"
PI_FILE="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}/mcp.json"
ANTIGRAVITY_FILE="$HOME/.gemini/config/mcp_config.json"

if [ ! -f "$MCP_FILE" ]; then
    echo "ERROR: $MCP_FILE not found"
    exit 1
fi

# Start from this repo's public servers, then merge any extra source files named in the
# MCP_EXTRA_SOURCES environment variable (colon-separated absolute paths). Those files hold
# internal-only servers that must stay out of this public repo; later sources win on collisions.
SOURCES=("$MCP_FILE")
if [ -n "${MCP_EXTRA_SOURCES:-}" ]; then
    IFS=':' read -ra EXTRA <<< "$MCP_EXTRA_SOURCES"
    for f in "${EXTRA[@]}"; do
        [ -n "$f" ] || continue
        if [ -f "$f" ]; then
            echo "Merging MCP servers from $f"
            SOURCES+=("$f")
        else
            echo "WARN: MCP_EXTRA_SOURCES entry not found: $f"
        fi
    done
fi

# Reduce all sources left-to-right so later (sibling) entries override earlier (public) ones.
CURSOR_SERVERS=$(jq -s 'reduce .[] as $s ({}; . + ($s.mcpServers // {}))' "${SOURCES[@]}")

# Cursor uses the source mcp.json shape directly.
jq -n --argjson servers "$CURSOR_SERVERS" '{"mcpServers": $servers}' > "$CURSOR_FILE"

# Claude Code requires URL-based servers to declare their transport type.
CLAUDE_SERVERS=$(jq 'map_values(if has("url") and (has("type") | not) then . + {"type": "http"} else . end)' <<< "$CURSOR_SERVERS")

if [ -s "$CLAUDE_FILE" ]; then
    jq -s --argjson servers "$CLAUDE_SERVERS" '(.[0] // {}) | .mcpServers = $servers' "$CLAUDE_FILE" > "${CLAUDE_FILE}.tmp"
    mv "${CLAUDE_FILE}.tmp" "$CLAUDE_FILE"
else
    jq -n --argjson servers "$CLAUDE_SERVERS" '{"mcpServers": $servers}' > "$CLAUDE_FILE"
fi

# OpenCode declares its own shape: a stdio server becomes "local" and carries its command and
# arguments in one array, and a URL server becomes "remote". install.sh merges this fragment into
# ~/.config/opencode/opencode.json, which also holds settings this repository does not manage.
OPENCODE_SERVERS=$(jq '
    map_values(
        if has("url") then
            {"type": "remote", "url": .url, "enabled": true}
                + (if has("headers") then {"headers": .headers} else {} end)
        else
            {"type": "local", "command": ([.command] + (.args // [])), "enabled": true}
                + (if ((.env // {}) | length) > 0 then {"environment": .env} else {} end)
        end
    )' <<< "$CURSOR_SERVERS")

jq -n --argjson servers "$OPENCODE_SERVERS" \
    '{"$schema": "https://opencode.ai/config.json", "mcp": $servers}' > "$OPENCODE_FILE"

PI_SERVERS=$(jq 'with_entries(.key |= gsub("[^A-Za-z0-9_-]+"; "-"))' <<< "$CURSOR_SERVERS")
mkdir -p "$(dirname "$PI_FILE")"
[ -s "$PI_FILE" ] || echo '{}' > "$PI_FILE"
jq -s --argjson servers "$PI_SERVERS" '(.[0] // {}) | .mcpServers = $servers' "$PI_FILE" > "${PI_FILE}.tmp"
mv "${PI_FILE}.tmp" "$PI_FILE"

mkdir -p "$(dirname "$ANTIGRAVITY_FILE")"
[ -s "$ANTIGRAVITY_FILE" ] || echo '{}' > "$ANTIGRAVITY_FILE"
jq -s --argjson servers "$CURSOR_SERVERS" '(.[0] // {}) | .mcpServers = $servers' "$ANTIGRAVITY_FILE" > "${ANTIGRAVITY_FILE}.tmp"
mv "${ANTIGRAVITY_FILE}.tmp" "$ANTIGRAVITY_FILE"

echo "Updated $CLAUDE_FILE, $CURSOR_FILE, $OPENCODE_FILE, $PI_FILE, and $ANTIGRAVITY_FILE with MCP servers from ${SOURCES[*]}"
