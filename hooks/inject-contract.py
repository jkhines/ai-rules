#!/usr/bin/env python3
"""Context hook: load the output contract once per session and repeat its length cap on every prompt.

AGENTS.md (copied to ~/.claude/CLAUDE.md) loads once, at the top of the context window, where a long
session buries it. This hook restates the AGENTS.md output rules in positive form. Pure standard
library, so the hook needs no install step.

settings.json registers this script twice. `inject-contract.py` is a SessionStart hook, so a session
holds one copy of the <output_contract> block, and Claude Code adds the block again after a compaction.
`inject-contract.py length_cap` is a UserPromptSubmit hook that repeats only the <length_cap> block, so
the two-sentence plain-text reminder sits next to the tokens the model is about to generate.

Claude Code replaces any additionalContext string over 10,000 characters with a file path and a
2,000-character preview. The contract block stays well under that cap.
"""
import json
import re
import sys
from pathlib import Path

CONTRACT = Path(__file__).resolve().parent / "output-contract.md"
CAP = 10_000
BLOCK = re.compile(r"<output_contract\b.*?</output_contract>", re.S)


def select(contract, part):
    """Return the numbered <output_contract> block, or the block inside the named tag."""
    if part.isdigit():
        blocks = BLOCK.findall(contract)
        return blocks[int(part) - 1].strip() if 1 <= int(part) <= len(blocks) else ""
    found = re.search(rf"<{re.escape(part)}>.*?</{re.escape(part)}>", contract, re.S)
    return found.group(0) if found else ""


def main():
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return
    part = sys.argv[1] if len(sys.argv) > 1 else "1"
    try:
        text = select(CONTRACT.read_text(), part)
    except OSError:
        return  # A missing contract must never block the prompt.
    if not text:
        return
    if len(text) > CAP:
        print(f"output-contract.md block {part} is {len(text)} characters; Claude Code truncates it above {CAP}.", file=sys.stderr)
    print(json.dumps({
        "suppressOutput": True,
        "hookSpecificOutput": {
            "hookEventName": event.get("hook_event_name") or "UserPromptSubmit",
            "additionalContext": text,
        },
    }))


if __name__ == "__main__":
    main()
