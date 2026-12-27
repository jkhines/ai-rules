# AI Rules

Custom rules and commands for AI coding assistants including Claude Code, Cursor, OpenCode, Pi, Google Antigravity, and ChatGPT.

## Contents

### Global Rules
- **AGENTS.md** - Global behavior, generation, and formatting rules following the [AGENTS.md](https://agents.md) standard. Applied automatically to all interactions.
  - Note: These settings can also be copy-pasted into the Cursor IDE in order to apply globally.
- **CHATGPT.md** - Concise rules for ChatGPT emphasizing direct, brief responses.

### Statusline
- **scripts/claude-statusline.js** - Claude Code `statusLine` command: model name, current directory, and a context-usage bar. `install.sh` links it to `~/.claude/statusline.js` and points `~/.claude/settings.json`'s `statusLine` key at it.

### Output style and conformance hooks

`AGENTS.md` (copied to `~/.claude/CLAUDE.md`) loads once, at the top of the context window. To keep Claude Code aligned with `AGENTS.md` from the first turn without post-turn rewrites or conflicting built-in style rules, `install.sh` installs a custom output style alongside two prompt-time context hooks:

- **output-styles/direct.md** - custom Claude Code `Direct` output style (`keep-coding-instructions: true`), linked into `~/.claude/output-styles/direct.md` and selected as `outputStyle` in `~/.claude/settings.json` in place of the built-in `Concise` preset.
- **hooks/output-contract.md** - the `AGENTS.md` output and question rules restated in positive form with before-and-after examples. `AGENTS.md` stays the source of truth, and the single `<output_contract>` block stays well under Claude Code's 10,000-character hook context cap.
- **hooks/inject-contract.py** - context hook with two registrations, using only the Python standard library. As a `SessionStart` hook (`inject-contract.py`), it loads `<output_contract>` when a session starts, resumes, clears, or compacts, including in directories that override `outputStyle` locally. As a `UserPromptSubmit` hook (`inject-contract.py length_cap`), it appends only `<length_cap>` to every prompt so the two-sentence plain-text reminder sits beside the tokens being generated. `tests/inject-contract-test.py` covers the script.

Editing `output-styles/direct.md` or `hooks/output-contract.md` takes effect immediately for new sessions and prompts because `install.sh` links both files rather than copying them. Any retired `check-reply.py` `Stop` hook registration is pruned automatically when `install.sh` runs.

### Skills
- **skills/agent-instructions/** - The AGENTS.md open standard for portable AI agent instructions.
- **skills/ask-questions/** - Critiques a problem and the proposed approach, then ranks alternative approaches.
- **skills/browser-tools/** - Browser tool selection and persistent Google Chrome `browser-harness` automation (`scripts/attach-chrome.sh`, `scripts/chrome-harness`, and `scripts/chrome-harness-mcp.py` linked into `~/.local/bin/`, plus `scripts/agent_helpers.py` linked into `~/.config/browser-harness/agent-workspace/`).
- **skills/clipboard/** - Copies the deliverable from the previous reply to the system clipboard, without the explanation around it.
- **skills/commit-push/** - Commits and pushes changes following Conventional Commits v1.0.0.
- **skills/evaluate/** - Evaluates a draft prompt before it runs, proposes an improved prompt, and asks which one to run.
- **skills/explicit-gemini/** - Rewrites text against the Explicit rules using Gemini 4 Neon Medium through Google Antigravity.
- **skills/explicit/** - Rewrites text so that every reference, reasoning step, and claim can be understood from visible text.
- **skills/external-services/** - Credentials, environment variables, and API conventions for third-party services.
- **skills/humanize/** - Audits writing for AI patterns; detect, rewrite, or edit modes.
- **skills/masticulate/** - Walks through an existing numbered list one item at a time.
- **skills/quiz/** - Builds a mnemonic recall scaffold and quizzes one prompt at a time.

---

## Setup Instructions

The easiest way to configure all supported assistants is to run the install script. It creates symlinks so future updates to this repository apply automatically.

```bash
# Clone the repository
git clone https://github.com/jkhines/ai-rules.git ~/src/ai-rules
cd ~/src/ai-rules

# Configure Claude Code, Cursor, OpenCode, Pi, and Google Antigravity
./install.sh
```

To add MCP servers or skills that must stay out of this repository, pass them to `install.sh` in two environment variables. `MCP_EXTRA_SOURCES` lists extra `mcp.json` files, and `SKILL_EXTRA_DIRS` lists extra folders of skills. Both take colon-separated absolute paths. A later run without the variables drops the extra servers from the managed MCP configurations, including Pi and Google Antigravity, and drops the OpenCode adapters for the extra skills. Run the extra repository's installer instead of `install.sh`.

After a change to `install.sh`, run `tests/install-test.sh`. It installs a copy of this repository into a temporary home directory and checks the result.

### Claude Code

[Claude Code](https://docs.anthropic.com/en/docs/claude-code) reads configuration from the `~/.claude/` directory and `~/.claude.json`. `install.sh` automatically:
- Writes global rules to `~/.claude/CLAUDE.md` (see [Global rules file](#global-rules-file))
- Symlinks all skills into `~/.claude/skills/` and the `Direct` output style into `~/.claude/output-styles/`
- Configures the custom statusline, `Direct` output style, and prompt-time output-conformance hooks in `~/.claude/settings.json`
- Enables Remote Control for every interactive Claude Code session through `remoteControlAtStartup` in `~/.claude/settings.json`
- Links `~/.claude.json` to configure MCP servers from `mcp.json`

### Cursor

[Cursor](https://cursor.com/) uses a similar structure. `install.sh` automatically:
- Symlinks all skills into `~/.cursor/skills/`
- Links `~/.cursor/mcp.json` to configure MCP servers from `mcp.json`

For global rules in Cursor, you must apply them manually:
1. Open `Cursor Settings > General > Rules for AI`
2. Paste the contents of the generated `~/.claude/CLAUDE.md`, which includes any appended rules

### OpenCode

[OpenCode](https://opencode.ai/) keeps its global configuration in `~/.config/opencode/`. `install.sh` writes the global rules to `~/.config/opencode/AGENTS.md`, which is the global rules file OpenCode reads, and merges the MCP servers from `mcp.json` into the `mcp` key of `~/.config/opencode/opencode.json`. The merge touches only the keys it manages, so your providers, permissions, and other settings survive a rerun.

Skills need no link of their own. OpenCode auto-loads every skill in `~/.claude/skills/`, which `install.sh` already fills. The install script also creates thin command adapters in `~/.config/opencode/commands/` so you can trigger any repository skill as a custom command (e.g. `/humanize`).

The same merge sets the default model to `openrouter/openai/gpt-5.6-sol`. OpenCode reads the OpenRouter credential from the `OPENROUTER_API_KEY` environment variable, so the provider itself needs no entry in the config file.

```bash
# Confirm OpenCode sees the servers
opencode mcp list
```

OpenCode loads its configuration once at startup, so restart it after a rerun.

The output style and output-conformance hooks do not carry over. They are registered as a Claude Code `outputStyle` plus `SessionStart` and `UserPromptSubmit` hooks, and OpenCode publishes no equivalent hook for a plugin to append context to each prompt.

### Pi

Install the [Pi command-line tool](https://pi.dev) separately. `install.sh` writes global rules to `~/.pi/agent/AGENTS.md`, links skills into `~/.pi/agent/skills/`, and replaces the `mcpServers` map in `~/.pi/agent/mcp.json` from the same sources used for the other assistants. Other keys in that file are preserved. Pi requires server names without spaces, so any spaces in a server name become hyphens.

If you set `PI_CODING_AGENT_DIR`, the installer and rules builder use that directory instead. Restart Pi or run `/reload` after a change.

### Google Antigravity

[Google Antigravity](https://antigravity.google/) reads global configuration from `~/.gemini/config/`. `install.sh` writes global rules to `~/.gemini/config/AGENTS.md`, links skills into `~/.gemini/config/skills/`, and replaces the `mcpServers` map in `~/.gemini/config/mcp_config.json` from the same sources used for the other assistants. Other keys in that file are preserved.

```bash
# Confirm Antigravity sees the servers
agy mcp list
```

### ChatGPT

[ChatGPT](https://chat.openai.com/) does not support file-based configuration. Instead, copy rules into the Custom Instructions setting:

1. Open ChatGPT and go to `Settings > Personalization > Customize ChatGPT`
2. Ensure "Enable customization" is toggled ON
3. Paste the contents of `CHATGPT.md` into the Custom Instructions field
4. Instructions apply to all new conversations (1,500 character limit)

---

## Global rules file

`scripts/build-rules.sh` writes `~/.claude/CLAUDE.md`, `~/.config/opencode/AGENTS.md`, `~/.pi/agent/AGENTS.md`, and `~/.gemini/config/AGENTS.md` as read-only copies, not links. Each copy holds `AGENTS.md`, then every Markdown file in `~/.config/agent-rules/append.d/`, in name order, with nothing added between them. Put only rules in an appended file, because every line loads into every session.

- To add rules that must stay out of this repository, link a file into `~/.config/agent-rules/append.d/` and rerun `scripts/build-rules.sh`.
- To change the rules, edit `AGENTS.md` or the appended file, never the copy. The copy is read-only, so an edit to it fails instead of being lost on the next build.
- The `post-commit` and `post-merge` hooks in `.githooks/` rerun the build, so a committed or pulled change takes effect at once. After an uncommitted edit, run `scripts/build-rules.sh` yourself.

---

## Keeping Rules Updated

Pulling updates from this repository updates your configurations for Claude Code, Cursor, OpenCode, Pi, and Google Antigravity: skills and hooks through their links, and the global rules file through the `post-merge` hook. Note that when adding new skills or updating MCP servers, you should re-run `./install.sh`.

```bash
cd ~/src/ai-rules
git pull
```

---

## License

This work is dedicated to the public domain under CC0 1.0 Universal.

