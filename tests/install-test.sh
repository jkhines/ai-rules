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
        [ "$(jq -r '.mcpServers["chrome-devtools"].args[1]' "$config")" = "chrome-devtools-mcp@1.17.0" ] ||
            fail "chrome-devtools is not pinned to 1.17.0 in $config"
        [ "$(jq -r '.mcpServers["chrome-harness"].command' "$config")" = "chrome-harness-mcp" ] ||
            fail "chrome-harness MCP server is missing from $config"
        for removed in "Microsoft 365" Pendo k6; do
            jq -e --arg s "$removed" '.mcpServers[$s] | not' "$config" >/dev/null 2>&1 ||
                fail "$removed is still present in $config"
        done
    done
    [ "$(jq -r '.mcp.Notion.url' "$WORK/home/.config/opencode/opencode.json")" = "https://mcp.notion.com/mcp" ] ||
        fail "Notion is missing from opencode.json"
    [ "$(jq -r '.mcp["chrome-devtools"].command[2]' "$WORK/home/.config/opencode/opencode.json")" = "chrome-devtools-mcp@1.17.0" ] ||
        fail "chrome-devtools is not pinned to 1.17.0 in opencode.json"
    [ "$(jq -r '.mcp["chrome-harness"].command[0]' "$WORK/home/.config/opencode/opencode.json")" = "chrome-harness-mcp" ] ||
        fail "chrome-harness MCP server is missing from opencode.json"
    for removed in "Microsoft 365" Pendo k6; do
        jq -e --arg s "$removed" '.mcp[$s] | not' "$WORK/home/.config/opencode/opencode.json" >/dev/null 2>&1 ||
            fail "$removed is still present in opencode.json"
    done
    jq -e '.mcpServers.Notion.url == "https://mcp.notion.com/mcp"
        and .mcpServers["chrome-devtools"].args[1] == "chrome-devtools-mcp@1.17.0"
        and .mcpServers["chrome-harness"].command == "chrome-harness-mcp"
        and (.mcpServers["Microsoft-365"] | not)
        and (.mcpServers.Pendo | not)
        and (.mcpServers.k6 | not)' "$WORK/home/.pi/agent/mcp.json" >/dev/null 2>&1 ||
        fail "Pi is missing expected public servers or still includes a removed server"
    jq -e '.mcpServers.Notion.url == "https://mcp.notion.com/mcp"
        and .mcpServers["chrome-devtools"].args[1] == "chrome-devtools-mcp@1.17.0"
        and .mcpServers["chrome-harness"].command == "chrome-harness-mcp"
        and (.mcpServers["Microsoft 365"] | not)
        and (.mcpServers.Pendo | not)
        and (.mcpServers.k6 | not)' "$WORK/home/.gemini/config/mcp_config.json" >/dev/null 2>&1 ||
        fail "Antigravity is missing expected public servers or still includes a removed server"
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
    jq -e '.mcpServers.Notion.url == "https://mcp.notion.com/mcp" and .mcpServers.Context7.url == "https://mcp.context7.com/mcp"' \
        "$WORK/home/.gemini/config/mcp_config.json" >/dev/null 2>&1 ||
        fail "Antigravity mcp_config.json remained empty after install"
    jq -e '.mcpServers.Notion.url == "https://mcp.notion.com/mcp" and .mcpServers.Context7.url == "https://mcp.context7.com/mcp"' \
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

test_custom_output_style_replaces_concise() {
    fresh_repo
    local settings="$WORK/home/.claude/settings.json"
    mkdir -p "$WORK/home/.claude"
    printf '%s\n' '{"outputStyle": "Concise"}' > "$settings"
    install
    install
    [ "$(readlink "$WORK/home/.claude/output-styles/direct.md")" = "$WORK/ai-rules/output-styles/direct.md" ] ||
        fail "the Direct output style is not linked into ~/.claude/output-styles"
    grep -q '^name: Direct$' "$WORK/home/.claude/output-styles/direct.md" 2>/dev/null ||
        fail "direct.md does not declare name: Direct"
    grep -q '^keep-coding-instructions: true$' "$WORK/home/.claude/output-styles/direct.md" 2>/dev/null ||
        fail "direct.md does not keep Claude Code coding instructions"
    [ "$(jq -r '.outputStyle' "$settings")" = "Direct" ] ||
        fail "settings.json does not set outputStyle to Direct"
}

test_remote_control_starts_with_every_session() {
    fresh_repo
    local settings="$WORK/home/.claude/settings.json"
    mkdir -p "$WORK/home/.claude"
    printf '%s\n' '{"theme": "dark"}' > "$settings"
    install
    install
    jq -e '.remoteControlAtStartup == true and .theme == "dark"' "$settings" >/dev/null ||
        fail "settings.json does not enable remoteControlAtStartup while preserving other keys"
}

test_stop_hook_is_removed_while_preserving_other_stop_hooks() {
    fresh_repo
    local settings="$WORK/home/.claude/settings.json"
    local retired_stop="python3 \"$WORK/home/.claude/hooks/check-reply.py\""
    mkdir -p "$WORK/home/.claude/hooks"
    ln -s "$WORK/ai-rules/hooks/check-reply.py" "$WORK/home/.claude/hooks/check-reply.py"
    ln -s "$WORK/ai-rules/hooks/reread.py" "$WORK/home/.claude/hooks/reread.py"
    jq -n --arg stop "$retired_stop" '{
        hooks: {
            Stop: [
                {hooks: [{type: "command", command: "/usr/local/bin/notify-done"}]},
                {hooks: [{type: "command", command: $stop, timeout: 10}]}
            ]
        }
    }' > "$settings"
    install
    install
    for retired in "$WORK/home/.claude/hooks/check-reply.py" "$WORK/home/.claude/hooks/reread.py"; do
        { [ -e "$retired" ] || [ -L "$retired" ]; } && fail "$retired remains linked after install"
    done
    jq -e '[.hooks.Stop[]?.hooks[]?.command] == ["/usr/local/bin/notify-done"]' "$settings" >/dev/null ||
        fail "settings.json did not prune check-reply.py while preserving other Stop hooks"

    # When check-reply.py was the sole Stop hook, .hooks.Stop is removed cleanly.
    jq -n --arg stop "$retired_stop" '{hooks: {Stop: [{hooks: [{type: "command", command: $stop, timeout: 10}]}]}}' > "$settings"
    install
    jq -e '.hooks | has("Stop") | not' "$settings" >/dev/null ||
        fail "settings.json kept an empty Stop hook key after pruning check-reply.py"
}

test_contract_loads_at_session_start_and_only_the_length_cap_repeats() {
    fresh_repo
    local settings="$WORK/home/.claude/settings.json"
    local inject="python3 \"$WORK/home/.claude/hooks/inject-contract.py\""
    # Earlier installs registered two numbered blocks at SessionStart or UserPromptSubmit.
    mkdir -p "$WORK/home/.claude"
    jq -n --arg one "$inject 1" --arg two "$inject 2" '{
        hooks: {
            SessionStart: [{hooks: [{type: "command", command: $one}, {type: "command", command: $two}]}],
            UserPromptSubmit: [{hooks: [{type: "command", command: $one}, {type: "command", command: $two}]}]
        }
    }' > "$settings"
    install
    install
    local contract='[.[]?.hooks[].command | select(contains("inject-contract.py"))]'
    jq -e --arg cmd "$inject" "(.hooks.SessionStart | $contract) == [\$cmd]" "$settings" >/dev/null ||
        fail "settings.json does not register inject-contract.py once as a SessionStart hook"
    jq -e --arg cap "$inject length_cap" "(.hooks.UserPromptSubmit | $contract) == [\$cap]" "$settings" >/dev/null ||
        fail "settings.json does not register only the length cap as the UserPromptSubmit hook"
}

test_browser_tools_links_and_frontmatter_budget() {
    fresh_repo
    install
    [ "$(readlink "$WORK/home/.local/bin/attach-chrome.sh")" = "$WORK/ai-rules/skills/browser-tools/scripts/attach-chrome.sh" ] ||
        fail "attach-chrome.sh is not linked into ~/.local/bin"
    [ "$(readlink "$WORK/home/.local/bin/chrome-harness")" = "$WORK/ai-rules/skills/browser-tools/scripts/chrome-harness" ] ||
        fail "chrome-harness is not linked into ~/.local/bin"
    [ "$(readlink "$WORK/home/.local/bin/chrome-harness-mcp")" = "$WORK/ai-rules/skills/browser-tools/scripts/chrome-harness-mcp.py" ] ||
        fail "chrome-harness-mcp is not linked into ~/.local/bin"
    [ "$(readlink "$WORK/home/.config/browser-harness/agent-workspace/agent_helpers.py")" = "$WORK/ai-rules/skills/browser-tools/scripts/agent_helpers.py" ] ||
        fail "agent_helpers.py is not linked into ~/.config/browser-harness/agent-workspace"
    python3 -c '
import pathlib, sys
for rel in ("skills/browser-tools/SKILL.md", "skills/external-services/SKILL.md"):
    txt = pathlib.Path(sys.argv[1], rel).read_text()
    fm = txt.split("---", 2)[1]
    desc = " ".join(
        line for line in fm.splitlines()
        if not line.startswith("name:") and not line.startswith("disable-")
    ).replace("description:", "").replace(">-", "").strip()
    desc = " ".join(desc.split())
    if len(desc) > 120:
        sys.exit(f"{rel} description too long ({len(desc)} > 120): {desc}")
' "$WORK/ai-rules" || fail "browser-tools or external-services frontmatter description exceeds 120-char Antigravity catalog budget"
}

test_antigravity_daemon_restarts_only_when_mcp_changes_and_idle() {
    fresh_repo
    local stub_bin="$WORK/stub-bin"
    local log_file="$WORK/systemctl.log"
    mkdir -p "$stub_bin" "$WORK/home/.local/bin"
    cat > "$WORK/home/.local/bin/agy" <<'EOF'
#!/usr/bin/env bash
printf 'Active turns: %s\n' "${FAKE_ACTIVE_TURNS:-0}"
EOF
    cat > "$stub_bin/systemctl" <<EOF
#!/usr/bin/env bash
if [ "\$1 \$2 \$3" = "--user is-active --quiet" ]; then
    exit 0
fi
printf '%s\n' "\$*" >> "$log_file"
EOF
    chmod +x "$WORK/home/.local/bin/agy" "$stub_bin/systemctl"

    # First install changes mcp_config.json while daemon is idle -> restarts once.
    PATH="$stub_bin:$PATH" FAKE_ACTIVE_TURNS=0 HOME="$WORK/home" "$WORK/ai-rules/install.sh" >"$WORK/install.log" 2>&1 ||
        fail "install.sh failed with idle agy daemon"
    [ "$(grep -c 'restart antigravity-cli-daemon.service' "$log_file" 2>/dev/null || true)" = "1" ] ||
        fail "install.sh did not restart idle antigravity-cli-daemon.service when mcp_config.json changed"

    # Second install with unchanged mcp_config.json -> does not restart again.
    PATH="$stub_bin:$PATH" FAKE_ACTIVE_TURNS=0 HOME="$WORK/home" "$WORK/ai-rules/install.sh" >>"$WORK/install.log" 2>&1 ||
        fail "second install.sh failed"
    [ "$(grep -c 'restart antigravity-cli-daemon.service' "$log_file" 2>/dev/null || true)" = "1" ] ||
        fail "install.sh restarted antigravity-cli-daemon.service when mcp_config.json did not change"

    # Change mcp_config.json while an active turn is running -> skips restart.
    printf '%s\n' '{"mcpServers":{}}' > "$WORK/home/.gemini/config/mcp_config.json"
    PATH="$stub_bin:$PATH" FAKE_ACTIVE_TURNS=1 HOME="$WORK/home" "$WORK/ai-rules/install.sh" >>"$WORK/install.log" 2>&1 ||
        fail "install.sh failed with active turn"
    [ "$(grep -c 'restart antigravity-cli-daemon.service' "$log_file" 2>/dev/null || true)" = "1" ] ||
        fail "install.sh restarted antigravity-cli-daemon.service during an active turn"
}

test_pi_receives_global_rules_and_skills
test_antigravity_receives_global_rules_and_skills
test_custom_output_style_replaces_concise
test_remote_control_starts_with_every_session
test_stop_hook_is_removed_while_preserving_other_stop_hooks
test_contract_loads_at_session_start_and_only_the_length_cap_repeats
test_public_mcp_servers_are_installed
test_antigravity_mcp_config_preserves_other_keys
test_empty_mcp_configs_are_populated
test_extra_skill_dirs_are_installed
test_deleted_extra_skill_is_removed
test_browser_tools_links_and_frontmatter_budget
test_antigravity_daemon_restarts_only_when_mcp_changes_and_idle

if [ "$FAILURES" -gt 0 ]; then
    echo "$FAILURES failure(s)."
    exit 1
fi
echo "All install tests passed."
