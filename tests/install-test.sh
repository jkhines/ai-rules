#!/usr/bin/env bash
# Runs install.sh against a copy of this repository and a temporary HOME, then checks what it installed.
# The copy keeps the real ~/.claude.json, which links into this repository, out of reach.
set -euo pipefail
unset MCP_EXTRA_SOURCES SKILL_EXTRA_DIRS AGENT_RULES_APPEND_DIR PI_CODING_AGENT_DIR

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
FAILURES=0

fail() {
    echo "FAIL: $1"
    FAILURES=$((FAILURES + 1))
}

# Copy the repository without .git, so install.sh skips the git hook configuration.
fresh_repo() {
    rm -rf "$WORK/ai-rules" "$WORK/home"
    mkdir -p "$WORK/ai-rules" "$WORK/home"
    tar -C "$SOURCE_DIR" --exclude=.git -cf - . | tar -C "$WORK/ai-rules" -xf -
}

install() {
    HOME="$WORK/home" "$WORK/ai-rules/install.sh" >"$WORK/install.log" 2>&1 || {
        cat "$WORK/install.log"
        fail "install.sh exited with an error"
    }
}

test_public_mcp_servers_are_installed() {
    fresh_repo
    install
    for config in "$WORK/home/.claude.json" "$WORK/home/.cursor/mcp.json"; do
        [ "$(jq -r '.mcpServers.Notion.url' "$config")" = "https://mcp.notion.com/mcp" ] ||
            fail "Notion is missing from $config"
        jq -e '.mcpServers["Microsoft 365"] | not' "$config" >/dev/null 2>&1 ||
            fail "Microsoft 365 is still present in $config"
    done
    [ "$(jq -r '.mcp.Notion.url' "$WORK/home/.config/opencode/opencode.json")" = "https://mcp.notion.com/mcp" ] ||
        fail "Notion is missing from opencode.json"
    jq -e '.mcp["Microsoft 365"] | not' "$WORK/home/.config/opencode/opencode.json" >/dev/null 2>&1 ||
        fail "Microsoft 365 is still present in opencode.json"
    jq -e '.mcpServers.Notion.url == "https://mcp.notion.com/mcp"
        and .mcpServers.k6.command == "docker"
        and (.mcpServers["Microsoft-365"] | not)' "$WORK/home/.pi/agent/mcp.json" >/dev/null 2>&1 ||
        fail "Pi is missing expected public servers or still includes Microsoft-365"
    jq -e '.mcpServers.Notion.url == "https://mcp.notion.com/mcp"
        and .mcpServers.k6.command == "docker"
        and (.mcpServers["Microsoft 365"] | not)' "$WORK/home/.gemini/config/mcp_config.json" >/dev/null 2>&1 ||
        fail "Antigravity is missing expected public servers or still includes Microsoft 365"
}

test_antigravity_mcp_config_preserves_other_keys() {
    fresh_repo
    mkdir -p "$WORK/home/.gemini/config"
    printf '%s\n' '{"customSetting": true}' > "$WORK/home/.gemini/config/mcp_config.json"
    install
    jq -e '.customSetting == true and .mcpServers.Notion.url == "https://mcp.notion.com/mcp"' \
        "$WORK/home/.gemini/config/mcp_config.json" >/dev/null 2>&1 ||
        fail "Antigravity mcp_config.json lost existing keys or missed mcpServers"
}

test_empty_mcp_configs_are_populated() {
    fresh_repo
    mkdir -p "$WORK/home/.gemini/config" "$WORK/home/.pi/agent"
    : > "$WORK/home/.gemini/config/mcp_config.json"
    printf ' \n' > "$WORK/home/.pi/agent/mcp.json"
    install
    jq -e '.mcpServers.Notion.url == "https://mcp.notion.com/mcp" and .mcpServers.k6.command == "docker"' \
        "$WORK/home/.gemini/config/mcp_config.json" >/dev/null 2>&1 ||
        fail "Antigravity mcp_config.json remained empty after install"
    jq -e '.mcpServers.Notion.url == "https://mcp.notion.com/mcp" and .mcpServers.k6.command == "docker"' \
        "$WORK/home/.pi/agent/mcp.json" >/dev/null 2>&1 ||
        fail "Pi mcp.json remained empty after install"
}

test_extra_skill_dirs_are_installed() {
    fresh_repo
    mkdir -p "$WORK/extra/extra-skill"
    echo "extra" > "$WORK/extra/extra-skill/SKILL.md"
    SKILL_EXTRA_DIRS="$WORK/extra" install
    for dest in "$WORK/home/.claude/skills/extra-skill" "$WORK/home/.cursor/skills/extra-skill" \
        "$WORK/home/.gemini/config/skills/extra-skill"; do
        [ "$(readlink "$dest")" = "$WORK/extra/extra-skill/" ] || fail "$dest does not link to the extra skill"
    done
    grep -q 'Load the `extra-skill` skill' "$WORK/home/.config/opencode/commands/extra-skill.md" 2>/dev/null ||
        fail "the OpenCode adapter for the extra skill is missing"
}

test_deleted_extra_skill_is_removed() {
    fresh_repo
    mkdir -p "$WORK/extra/extra-skill"
    echo "extra" > "$WORK/extra/extra-skill/SKILL.md"
    SKILL_EXTRA_DIRS="$WORK/extra" install
    rm -rf "$WORK/extra/extra-skill"
    SKILL_EXTRA_DIRS="$WORK/extra" install
    for dest in "$WORK/home/.claude/skills/extra-skill" "$WORK/home/.cursor/skills/extra-skill" \
        "$WORK/home/.pi/agent/skills/extra-skill" "$WORK/home/.gemini/config/skills/extra-skill" \
        "$WORK/home/.config/opencode/commands/extra-skill.md"; do
        { [ -e "$dest" ] || [ -L "$dest" ]; } && fail "$dest remains after its skill was deleted"
    done
    [ -L "$WORK/home/.claude/skills/masticulate" ] || fail "a repository skill link is missing after the rerun"
    [ -L "$WORK/home/.pi/agent/skills/masticulate" ] || fail "a Pi skill link is missing after the rerun"
    [ -L "$WORK/home/.gemini/config/skills/masticulate" ] || fail "an Antigravity skill link is missing after the rerun"
}

test_pi_receives_global_rules_and_skills() {
    fresh_repo
    install
    cmp -s "$WORK/ai-rules/AGENTS.md" "$WORK/home/.pi/agent/AGENTS.md" ||
        fail "Pi does not have the generated global rules"
    [ "$(readlink "$WORK/home/.pi/agent/skills/masticulate")" = "$WORK/ai-rules/skills/masticulate/" ] ||
        fail "Pi does not have the masticulate skill link"
}

test_antigravity_receives_global_rules_and_skills() {
    fresh_repo
    install
    cmp -s "$WORK/ai-rules/AGENTS.md" "$WORK/home/.gemini/config/AGENTS.md" ||
        fail "Antigravity does not have the generated global rules"
    [ ! -w "$WORK/home/.gemini/config/AGENTS.md" ] ||
        fail "Antigravity global rules copy is writable"
    [ "$(readlink "$WORK/home/.gemini/config/skills/masticulate")" = "$WORK/ai-rules/skills/masticulate/" ] ||
        fail "Antigravity does not have the masticulate skill link"
}

test_reread_script_is_linked_for_the_contract() {
    fresh_repo
    install
    [ "$(readlink "$WORK/home/.claude/hooks/reread.py")" = "$WORK/ai-rules/hooks/reread.py" ] ||
        fail "the reread script that the contract names is not linked into ~/.claude/hooks"
}

test_stop_hook_is_registered_once() {
    fresh_repo
    install
    install
    local settings="$WORK/home/.claude/settings.json"
    [ "$(readlink "$WORK/home/.claude/hooks/check-reply.py")" = "$WORK/ai-rules/hooks/check-reply.py" ] ||
        fail "the Stop hook script is not linked into ~/.claude/hooks"
    [ "$(jq '[.hooks.Stop[].hooks[] | select(.command | endswith("check-reply.py\""))] | length' "$settings")" = 1 ] ||
        fail "settings.json does not register the Stop hook exactly once after two installs"
}

test_contract_loads_at_session_start_and_only_the_length_cap_repeats() {
    fresh_repo
    local settings="$WORK/home/.claude/settings.json"
    local inject="python3 \"$WORK/home/.claude/hooks/inject-contract.py\""
    # An earlier install registered both contract blocks on every prompt.
    mkdir -p "$WORK/home/.claude"
    jq -n --arg one "$inject 1" --arg two "$inject 2" \
        '{hooks: {UserPromptSubmit: [{hooks: [{type: "command", command: $one}, {type: "command", command: $two}]}]}}' \
        > "$settings"
    install
    install
    local contract='[.[]?.hooks[].command | select(contains("inject-contract.py"))]'
    jq -e --arg one "$inject 1" --arg two "$inject 2" "(.hooks.SessionStart | $contract) == [\$one, \$two]" "$settings" >/dev/null ||
        fail "settings.json does not register both contract blocks exactly once as SessionStart hooks"
    jq -e --arg cap "$inject length_cap" "(.hooks.UserPromptSubmit | $contract) == [\$cap]" "$settings" >/dev/null ||
        fail "settings.json does not register only the length cap as the UserPromptSubmit hook"
}

test_pi_receives_global_rules_and_skills
test_antigravity_receives_global_rules_and_skills
test_stop_hook_is_registered_once
test_contract_loads_at_session_start_and_only_the_length_cap_repeats
test_reread_script_is_linked_for_the_contract
test_public_mcp_servers_are_installed
test_antigravity_mcp_config_preserves_other_keys
test_empty_mcp_configs_are_populated
test_extra_skill_dirs_are_installed
test_deleted_extra_skill_is_removed

if [ "$FAILURES" -gt 0 ]; then
    echo "$FAILURES failure(s)."
    exit 1
fi
echo "All install tests passed."
