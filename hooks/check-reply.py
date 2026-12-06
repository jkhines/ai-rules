#!/usr/bin/env python3
"""Stop hook: run the reread checks on the finished reply.

This hook runs the reread.py checks on the reply that Claude Code shows, and blocks the stop once
when the reply has faults, so the agent sends a corrected reply. The first reply stays on screen
above the corrected reply. The agent does not run the checks itself, so a reply that passes costs
no tool call.

The hook blocks once per turn. When stop_hook_active is true, the reply is already a rewrite, and
the hook lets Claude stop, so a rewrite that still has faults does not start a chain of replies.
A request for detail in the user's last prompt lifts the three-sentence cap, as `reread.py --detail` does.

The hook appends one JSON line per checked reply to ~/.claude/reply-faults.jsonl, or to the path in
CLAUDE_REPLY_FAULT_LOG. The share of first replies with faults is the block rate, which measures
whether a change to the contract or to the hooks made replies conform more often.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reread import faults  # noqa: E402

# The contract lifts the cap "when the user asks for detail, depth, or a full explanation."
DETAIL = re.compile(r"\b(?:detail(?:s|ed)?|depth|full explanation)\b", re.I)


def last_prompt(transcript_path):
    """Return the text of the last prompt that the user typed, or an empty string."""
    prompt = ""
    try:
        lines = Path(transcript_path).read_text().splitlines()
    except (OSError, TypeError):
        return prompt
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get("type") != "user" or entry.get("isMeta"):
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, str):
            prompt = content
        elif isinstance(content, list) and content and all(b.get("type") == "text" for b in content):
            prompt = "\n".join(b.get("text", "") for b in content)
    return prompt


def record(event, detail, found):
    """Append one line for this reply to the fault log."""
    path = Path(os.environ.get("CLAUDE_REPLY_FAULT_LOG") or Path.home() / ".claude" / "reply-faults.jsonl")
    entry = {
        "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "session": event.get("session_id"),
        "rewrite": bool(event.get("stop_hook_active")),
        "detail": detail,
        "faults": found,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as log:
            log.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # A log that cannot be written must never block the reply.


def main():
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return
    detail = bool(DETAIL.search(last_prompt(event.get("transcript_path"))))
    found = faults(event.get("last_assistant_message") or "", detail)
    record(event, detail, found)
    if found and not event.get("stop_hook_active"):
        reason = (
            "The reply breaks the output contract. Send the whole reply again with these faults fixed. "
            "Do not apologize or mention this check.\n" + "\n".join(found)
        )
        print(json.dumps({"decision": "block", "reason": reason}))


if __name__ == "__main__":
    main()
