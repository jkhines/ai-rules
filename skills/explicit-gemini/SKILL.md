---
name: explicit-gemini
description: Rewrites text against the Explicit rules using Gemini 4 Neon Medium through Google Antigravity, without switching the model of this conversation.
disable-model-invocation: true
---

# Explicit Gemini

Run this skill only when the user invokes `explicit-gemini` by name. Rewrite text against the rules in the `explicit` skill, using Gemini 4 Neon Medium through Google Antigravity (`agy`).

Do not rewrite the text yourself. The `agy` call uses the Antigravity plan and starts a fresh headless session, so this conversation is never re-sent and a long session costs no more than a short one.

Write the text to a file, then run:

```bash
IN="$(mktemp)"; WS="$(mktemp -d)"
cat > "$IN" <<'TEXT'
Paste the text to rewrite here, unchanged.
TEXT
S="$HOME/.gemini/config/skills/explicit/SKILL.md"
[ -f "$S" ] || S="$HOME/.claude/skills/explicit/SKILL.md"
[ -f "$S" ] || S="$HOME/.cursor/skills/explicit/SKILL.md"
[ -f "$S" ] || { echo "explicit skill not found; run install.sh" >&2; exit 1; }
(cd "$WS" && agy --model gemini-4-neon-medium --output-format text --disable-slash-commands \
  -p "$(printf 'Rewrite the text below so it follows every rule in the instructions. Return only the rewritten text, with no preamble and no commentary.\n\n<instructions>\n%s\n</instructions>\n\n<text>\n%s\n</text>\n' \
     "$(cat "$S")" "$(cat "$IN")")")
rm -rf "$WS" "$IN"
```

Return the command output verbatim. Never edit it.
