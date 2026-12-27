#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PI_AGENT_DIR="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}"
ANTIGRAVITY_DIR="$HOME/.gemini/config"

# Skills come from this repository and from every folder in SKILL_EXTRA_DIRS (colon-separated absolute
# paths). Another repository passes its skill folders here instead of copying this script's install code.
SKILL_ROOTS=("$REPO_DIR/skills")
IFS=':' read -ra EXTRA_SKILL_ROOTS <<< "${SKILL_EXTRA_DIRS:-}"
for root in "${EXTRA_SKILL_ROOTS[@]}"; do
    [ -n "$root" ] || continue
    SKILL_ROOTS+=("${root%/}")
done
SKILL_DIRS=()
for root in "${SKILL_ROOTS[@]}"; do
    for dir in "$root"/*/; do
        [ -d "$dir" ] || continue
        SKILL_DIRS+=("$dir")
    done
done

link() {
    local src="$1"
    local dest="$2"
    mkdir -p "$(dirname "$dest")"

    # No-op when destination already points to the intended source.
    if [ -L "$dest" ] && [ "$(readlink "$dest")" = "$src" ]; then
        echo "OK: $dest already -> $src"
        return 0
    fi

    if [ -L "$dest" ]; then
        rm "$dest"
    elif [ -e "$dest" ]; then
        # Create a single backup copy and avoid cascading backups on reruns.
        if [ ! -e "${dest}.bak" ]; then
            echo "Backing up existing $dest to ${dest}.bak"
            mv "$dest" "${dest}.bak"
        else
            echo "WARN: $dest exists and ${dest}.bak already exists; skipping."
            return 0
        fi
    fi
    ln -s "$src" "$dest"
    echo "Linked $dest -> $src"
}

# Remove symlinks previously installed from this repository or a skill folder (including stale names/layouts).
cleanup_repo_symlinks() {
    local dir="$1"
    local entry target

    [ -d "$dir" ] || return 0

    for entry in "$dir"/*; do
        [ -e "$entry" ] || [ -L "$entry" ] || continue
        [ -L "$entry" ] || continue

        target="$(readlink "$entry")"
        for root in "$REPO_DIR" "${SKILL_ROOTS[@]}"; do
            case "$target" in
                "$root"/*)
                    rm "$entry"
                    echo "Removed stale link: $entry"
                    break
                    ;;
            esac
        done
    done
}

# Remove generated OpenCode skill adapters whose skill no longer exists in any skill folder. The
# adapters are plain generated files, not symlinks, so cleanup_repo_symlinks cannot reach them.
cleanup_opencode_adapters() {
    local dir="$1"
    local marker="<!-- Managed by ai-rules/install.sh; do not edit. -->"
    local entry skill root

    [ -d "$dir" ] || return 0

    for entry in "$dir"/*.md; do
        [ -f "$entry" ] || continue
        grep -Fqx "$marker" "$entry" || continue

        skill="$(basename "$entry" .md)"
        for root in "${SKILL_ROOTS[@]}"; do
            [ -d "$root/$skill" ] && continue 2
        done

        rm "$entry"
        echo "Removed stale OpenCode skill adapter: $entry"
    done
}

create_opencode_skill_adapter() {
    local skill="$1"
    local dest="$2"
    local marker="<!-- Managed by ai-rules/install.sh; do not edit. -->"
    local tmp="${dest}.tmp"

    if ([ -e "$dest" ] || [ -L "$dest" ]) && ! grep -Fqx "$marker" "$dest"; then
        echo "WARN: $dest already exists and is not managed by this repository; skipping."
        return 0
    fi

    {
        printf '%s\n' '---'
        printf 'description: Run the %s skill workflow\n' "$skill"
        printf '%s\n\n' '---'
        printf '%s\n\n' "$marker"
        printf 'Load the `%s` skill using the skill tool, then follow it for this request:\n\n' "$skill"
        printf '%s\n' '$ARGUMENTS'
    } > "$tmp"

    if [ -f "$dest" ] && cmp -s "$tmp" "$dest"; then
        rm "$tmp"
        echo "OK: $dest already contains the $skill skill adapter"
        return 0
    fi

    mv "$tmp" "$dest"
    echo "Created OpenCode skill adapter: $dest"
}

restart_idle_antigravity_daemon() {
    local agy_bin="$HOME/.local/bin/agy"
    command -v systemctl >/dev/null 2>&1 || return 0
    [ -x "$agy_bin" ] || return 0
    systemctl --user is-active --quiet antigravity-cli-daemon.service 2>/dev/null || return 0
    if timeout 5s "$agy_bin" server status 2>/dev/null | grep -qx 'Active turns: 0'; then
        if systemctl --user restart antigravity-cli-daemon.service; then
            echo "Restarted idle antigravity-cli-daemon.service to reload MCP configuration"
        else
            echo "WARN: failed to restart antigravity-cli-daemon.service" >&2
        fi
    else
        echo "OK: antigravity-cli-daemon.service has active turns; new MCP config will load on next daemon restart"
    fi
}

PREV_AGY_MCP="$(cat "$ANTIGRAVITY_DIR/mcp_config.json" 2>/dev/null || true)"

# Sync MCP servers from mcp.json into generated app configs.
"$REPO_DIR/mcp.sh"

# Ensure repository hooks are active for this clone.
if git -C "$REPO_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    git -C "$REPO_DIR" config core.hooksPath .githooks
    echo "Configured git hooks path: .githooks"
fi

# ~/.claude.json (Claude Code application config)
link "$REPO_DIR/.claude.json" "$HOME/.claude.json"

# ~/.claude
mkdir -p "$HOME/.claude/skills"
cleanup_repo_symlinks "$HOME/.claude/skills"
for dir in "${SKILL_DIRS[@]}"; do
    link "$dir" "$HOME/.claude/skills/$(basename "$dir")"
done

# Statusline: link the script, then point Claude Code's statusLine setting at
# it via a jq merge so the rest of ~/.claude/settings.json (hooks, model, etc.)
# is left untouched.
STATUSLINE_LINK="$HOME/.claude/statusline.js"
link "$REPO_DIR/scripts/claude-statusline.js" "$STATUSLINE_LINK"

# Output style and output-conformance hooks: link the custom Direct style into
# ~/.claude/output-styles/ (replacing built-in "Concise") and link the contract
# hook into ~/.claude/hooks/. SessionStart loads the contract once per session
# and again after each compaction, and UserPromptSubmit repeats only <length_cap>.
# Prune any retired Stop hook registration for check-reply.py while preserving
# unrelated Stop hooks.
STYLES_DIR="$HOME/.claude/output-styles"
mkdir -p "$STYLES_DIR"
cleanup_repo_symlinks "$STYLES_DIR"
for style in "$REPO_DIR"/output-styles/*.md; do
    [ -f "$style" ] || continue
    link "$style" "$STYLES_DIR/$(basename "$style")"
done

HOOKS_DIR="$HOME/.claude/hooks"
mkdir -p "$HOOKS_DIR"
cleanup_repo_symlinks "$HOOKS_DIR"
for hook in inject-contract.py output-contract.md; do
    link "$REPO_DIR/hooks/$hook" "$HOOKS_DIR/$hook"
done

INJECT_CMD="python3 \"$HOOKS_DIR/inject-contract.py\""
INJECT_CMD_1="$INJECT_CMD 1"
INJECT_CMD_2="$INJECT_CMD 2"
REMIND_CMD="$INJECT_CMD length_cap"
RETIRED_STOP_CMD="python3 \"$HOOKS_DIR/check-reply.py\""

CLAUDE_SETTINGS="$HOME/.claude/settings.json"
if command -v jq >/dev/null 2>&1; then
    [ -f "$CLAUDE_SETTINGS" ] || echo '{}' > "$CLAUDE_SETTINGS"
    jq --arg cmd "node \"$STATUSLINE_LINK\"" \
        --arg style "Direct" \
        --arg inject "$INJECT_CMD" \
        --arg inject1 "$INJECT_CMD_1" \
        --arg inject2 "$INJECT_CMD_2" \
        --arg remind "$REMIND_CMD" \
        --arg stop "$RETIRED_STOP_CMD" \
        '
        # Drop any earlier registration of the same command so reruns do not stack duplicates.
        def prune($cmd):
            map(.hooks |= map(select(.command != $cmd)))
            | map(select((.hooks // []) | length > 0));
        .statusLine = {"type": "command", "command": $cmd}
        | .outputStyle = $style
        | .remoteControlAtStartup = true
        | .hooks //= {}
        | .hooks.UserPromptSubmit = ((.hooks.UserPromptSubmit // []) | prune($inject) | prune($inject1) | prune($inject2) | prune($remind))
            + [{"hooks": [{"type": "command", "command": $remind, "timeout": 5}]}]
        | .hooks.SessionStart = ((.hooks.SessionStart // []) | prune($inject) | prune($inject1) | prune($inject2))
            + [{"hooks": [{"type": "command", "command": $inject, "timeout": 5}]}]
        | if (.hooks | has("Stop")) then
            .hooks.Stop |= prune($stop)
            | if (.hooks.Stop | length) == 0 then del(.hooks.Stop) else . end
          else . end
        ' \
        "$CLAUDE_SETTINGS" > "${CLAUDE_SETTINGS}.tmp"
    mv "${CLAUDE_SETTINGS}.tmp" "$CLAUDE_SETTINGS"
    echo "Configured statusLine in $CLAUDE_SETTINGS -> $STATUSLINE_LINK"
    echo "Configured Direct outputStyle and SessionStart/UserPromptSubmit hooks in $CLAUDE_SETTINGS"
    echo "Enabled Remote Control for every interactive session in $CLAUDE_SETTINGS"
else
    echo "WARN: jq not found; skipping statusLine, outputStyle, Remote Control, and hook configuration in $CLAUDE_SETTINGS"
fi

# ~/.cursor
mkdir -p "$HOME/.cursor/skills"
cleanup_repo_symlinks "$HOME/.cursor/skills"
link "$REPO_DIR/.cursor.mcp.json" "$HOME/.cursor/mcp.json"
for dir in "${SKILL_DIRS[@]}"; do
    link "$dir" "$HOME/.cursor/skills/$(basename "$dir")"
done

mkdir -p "$PI_AGENT_DIR/skills"
cleanup_repo_symlinks "$PI_AGENT_DIR/skills"
for dir in "${SKILL_DIRS[@]}"; do
    link "$dir" "$PI_AGENT_DIR/skills/$(basename "$dir")"
done

# ~/.gemini/config (Google Antigravity)
mkdir -p "$ANTIGRAVITY_DIR/skills"
cleanup_repo_symlinks "$ANTIGRAVITY_DIR/skills"
for dir in "${SKILL_DIRS[@]}"; do
    link "$dir" "$ANTIGRAVITY_DIR/skills/$(basename "$dir")"
done

# The global rules builder writes read-only copies for Claude Code, OpenCode, Pi, and Google Antigravity.
"$REPO_DIR/scripts/build-rules.sh"

# ~/.config/opencode
# OpenCode reads its global rules from AGENTS.md in this directory, which the build above writes, and it
# already auto-loads every skill in ~/.claude/skills, so the skills linked above need no second link here.
OPENCODE_DIR="$HOME/.config/opencode"
mkdir -p "$OPENCODE_DIR"

# opencode.json holds user settings such as providers and permissions next to the MCP servers, so
# merge the managed keys instead of replacing the whole file.
#
# OpenCode reaches OpenRouter through the OPENROUTER_API_KEY environment variable, so the provider
# needs no entry here. Only the default model does.
OPENCODE_CONFIG="$OPENCODE_DIR/opencode.json"
OPENCODE_MODEL="openrouter/openai/gpt-5.6-sol"
if command -v jq >/dev/null 2>&1; then
    [ -f "$OPENCODE_CONFIG" ] || echo '{}' > "$OPENCODE_CONFIG"
    jq --slurpfile generated "$REPO_DIR/.opencode.mcp.json" --arg model "$OPENCODE_MODEL" \
        '.["$schema"] = $generated[0]["$schema"] | .model = $model | .mcp = $generated[0].mcp' \
        "$OPENCODE_CONFIG" > "${OPENCODE_CONFIG}.tmp"
    mv "${OPENCODE_CONFIG}.tmp" "$OPENCODE_CONFIG"
    echo "Set model $OPENCODE_MODEL and merged MCP servers into $OPENCODE_CONFIG"
else
    echo "WARN: jq not found; skipping model and MCP configuration in $OPENCODE_CONFIG"
fi

# OpenCode discovers the linked skills above but does not register each skill as a custom command.
# Add thin command adapters so every repository skill is also available as /<skill-name>.
OPENCODE_COMMANDS_DIR="$OPENCODE_DIR/commands"
mkdir -p "$OPENCODE_COMMANDS_DIR"
cleanup_opencode_adapters "$OPENCODE_COMMANDS_DIR"
for dir in "${SKILL_DIRS[@]}"; do
    skill="$(basename "$dir")"
    create_opencode_skill_adapter "$skill" "$OPENCODE_COMMANDS_DIR/$skill.md"
done

# ~/.local/bin and ~/.config/browser-harness/agent-workspace
# The browser-tools skill owns the persistent Google Chrome connection, CLI, MCP server, and preloaded helpers.
link "$REPO_DIR/skills/browser-tools/scripts/attach-chrome.sh" "$HOME/.local/bin/attach-chrome.sh"
link "$REPO_DIR/skills/browser-tools/scripts/chrome-harness" "$HOME/.local/bin/chrome-harness"
link "$REPO_DIR/skills/browser-tools/scripts/chrome-harness-mcp.py" "$HOME/.local/bin/chrome-harness-mcp"
link "$REPO_DIR/skills/browser-tools/scripts/agent_helpers.py" "$HOME/.config/browser-harness/agent-workspace/agent_helpers.py"
OLD_CHROME_LINK="$HOME/.local/bin/open-google-chrome-cdp.sh"
if [ -L "$OLD_CHROME_LINK" ] && [ "$(readlink "$OLD_CHROME_LINK")" = "$REPO_DIR/scripts/open-google-chrome-cdp.sh" ]; then
    rm "$OLD_CHROME_LINK"
    echo "Removed retired link: $OLD_CHROME_LINK"
fi

if [ "$(cat "$ANTIGRAVITY_DIR/mcp_config.json" 2>/dev/null || true)" != "$PREV_AGY_MCP" ]; then
    restart_idle_antigravity_daemon
fi

echo "Done."
