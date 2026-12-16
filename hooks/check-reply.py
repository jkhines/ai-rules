#!/usr/bin/env python3
"""Stop hook: run the reread checks on the finished reply.

This hook runs the reread.py checks on the reply that Claude Code shows, and blocks the stop once
when the reply has faults, so the agent sends a corrected reply. The first reply stays on screen
above the corrected reply. The agent does not run the checks itself, so a reply that passes costs
no tool call.

The hook blocks once per turn. When stop_hook_active is true, the reply is already a rewrite, and
the hook lets Claude stop, so a rewrite that still has faults does not start a chain of replies.
A request for detail lifts the three-sentence cap, as `reread.py --detail` does.
Explicit draft requests, including those selected through /evaluate, skip checks and logging.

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


DRAFT_REQUEST = re.compile(
    r"(?:^|[.!?]\s+|\b(?:please|can you|could you|would you|you to|then|and)\s+)draft\s+\w"
    r"|\b(?:write|create|prepare|compose|give me|send me|show me|return|provide|produce|generate|revise|rewrite|I need|I want)"
    r"\s+(?:only\s+)?(?:a|an|the|my|this|another|your)\s+(?:(?!(?:of|on|about|for|to)\b)[\w-]+,?\s+){0,5}draft\b",
    re.I | re.M,
)


def last_prompt(transcript_path):
    """Resolve the current request, including the user's selection after /evaluate."""
    prompt = ""
    original = proposal = None
    try:
        lines = Path(transcript_path).read_text().splitlines()
    except (OSError, TypeError):
        return prompt
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        role = entry.get("type")
        if entry.get("isMeta") or not (role == "user" or (role == "assistant" and original is not None)):
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, list):
            content = "\n".join(b.get("text", "") for b in content if b.get("type") == "text")
        if not isinstance(content, str) or not content.strip():
            continue
        text = content.strip()
        if role == "assistant":
            if text.endswith("Run the improved prompt? (yes or no)"):
                block = re.search(r"```[^\n]*\n(.*?)```", text, re.S)
                proposal = block.group(1).strip() if block else original
            elif text.endswith("Run the draft? (yes or no)"):
                proposal = original
            continue
        if "<command-name>/evaluate</command-name>" in text or text.startswith("/evaluate "):
            original = text.partition("<command-args>")[2].partition("</command-args>")[0] or text.partition(" ")[2]
            prompt, proposal = "", None
        elif proposal is not None:
            if text.lower() in ("yes", "no"):
                prompt = proposal if text.lower() == "yes" else original
                original = None
            else:
                prompt = ""
            proposal = None
        else:
            prompt = text
            original = None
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
    prompt = last_prompt(event.get("transcript_path"))
    if DRAFT_REQUEST.search(prompt):
        return
    detail = bool(DETAIL.search(prompt))
    found = faults(event.get("last_assistant_message") or "", detail)
    record(event, detail, found)
    if found and not event.get("stop_hook_active"):
        reason = (
            "The reply breaks the output contract. Send the whole reply again. Rewrite only the sentences listed "
            "below, and repeat every other sentence word for word. Split a long sentence or cut a detail before "
            "you rephrase it. If the reply has too many sentences, delete the least useful ones. "
            "Do not apologize or mention this check.\n" + "\n".join(found)
        )
        print(json.dumps({"decision": "block", "reason": reason}))


if __name__ == "__main__":
    main()
