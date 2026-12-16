#!/usr/bin/env python3
"""Behavior tests for hooks/check-reply.py, run as Claude Code runs a Stop hook."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "check-reply.py"
CLEAN = "The migration is complete. All 14 tables use the new index."
FAULTY = "The migration has finished; all 14 tables use the new index."


def stop(message, log=None, **fields):
    event = {"hook_event_name": "Stop", "stop_hook_active": False, "last_assistant_message": message, **fields}
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT)],
        input=json.dumps(event), capture_output=True, text=True,
        env={**os.environ, "CLAUDE_REPLY_FAULT_LOG": str(log or os.devnull)},
    )


class CheckReply(unittest.TestCase):
    def test_clean_reply_lets_claude_stop(self):
        result = stop(CLEAN)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_faulty_reply_blocks_with_each_fault_in_the_reason(self):
        result = stop(FAULTY)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["decision"], "block")
        self.assertIn("semicolon", output["reason"])
        self.assertIn("present perfect", output["reason"])
        self.assertIn("Send the whole reply again", output["reason"])
        self.assertIn("Rewrite only the sentences listed below", output["reason"])
        self.assertIn("repeat every other sentence word for word", output["reason"])

    def test_rewrite_after_a_block_lets_claude_stop(self):
        result = stop(FAULTY, stop_hook_active=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_request_for_detail_lifts_the_sentence_cap(self):
        long_reply = "The build passed. The tests passed. The deploy finished. The alarm stayed quiet."
        cases = {
            "Explain the deploy in detail.": "",
            "Did the deploy finish?": "4 sentences outside lists",
        }
        for prompt, expected in cases.items():
            with self.subTest(prompt=prompt), tempfile.TemporaryDirectory() as folder:
                transcript = Path(folder) / "session.jsonl"
                entries = [
                    {"type": "user", "message": {"role": "user", "content": prompt}},
                    {"type": "user", "isMeta": True, "message": {"role": "user", "content": [{"type": "text", "text": "Skill text with detail."}]}},
                    {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "more detail"}]}},
                ]
                transcript.write_text("".join(json.dumps(e) + "\n" for e in entries))
                result = stop(long_reply, transcript_path=str(transcript))
                self.assertEqual(result.returncode, 0, result.stderr)
                if expected:
                    self.assertIn(expected, json.loads(result.stdout)["reason"])
                else:
                    self.assertEqual(result.stdout.strip(), "")

    def test_requested_draft_is_neither_blocked_nor_logged(self):
        draft = "Subject: Launch update\n\nHello team,\n\nThe tests passed. We shipped.\n\n" + FAULTY
        for prompt in ("Draft an email to the team.", "Create a clear, helpful draft submission."):
            with self.subTest(prompt=prompt), tempfile.TemporaryDirectory() as folder:
                transcript = Path(folder) / "session.jsonl"
                log = Path(folder) / "faults.jsonl"
                transcript.write_text(json.dumps({"type": "user", "message": {"content": prompt}}))
                result = stop(draft, log=log, transcript_path=str(transcript))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertFalse(log.exists())

    def test_draft_requests_are_distinct_from_commentary_about_drafts(self):
        cases = {
            "I need a draft for the team.": False,
            "Write a review of this draft.": True,
            "Why did the hook fire on draft output?": True,
            "Do not draft a response. Explain the problem.": True,
        }
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder) / "session.jsonl"
            for prompt, blocked in cases.items():
                with self.subTest(prompt=prompt):
                    transcript.write_text(json.dumps({"type": "user", "message": {"content": prompt}}))
                    result = stop(FAULTY, transcript_path=str(transcript))
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(bool(result.stdout), blocked)

    def test_evaluate_skips_only_the_selected_draft_turn(self):
        command = "<command-name>/evaluate</command-name>\n<command-args>Draft a report.</command-args>"
        proposal = "```\nCreate a clear, helpful draft report.\n```\n\nRun the improved prompt? (yes or no)"
        turns = [
            ("user", command, True),
            ("assistant", proposal, None),
            ("user", "yes", False),
            ("user", "Did the draft change?", True),
        ]
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder) / "session.jsonl"
            for role, text, blocked in turns:
                with transcript.open("a") as stream:
                    content = [{"type": "text", "text": text}]
                    print(json.dumps({"type": role, "message": {"content": content}}), file=stream)
                if blocked is not None:
                    with self.subTest(text=text):
                        result = stop(FAULTY, transcript_path=str(transcript))
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(bool(result.stdout), blocked)

    def test_evaluate_uses_the_selected_prompt_after_edits(self):
        turns = [
            ("user", "/evaluate Explain the delay."),
            ("assistant", "```\nExplain the delay.\n```\nRun the improved prompt? (yes or no)"),
            ("user", "Make it an email instead."),
            ("assistant", "```\nDraft an email.\n```\nRun the improved prompt? (yes or no)"),
        ]
        for answer, blocked in [("yes", False), ("no", True)]:
            with self.subTest(answer=answer), tempfile.TemporaryDirectory() as folder:
                transcript = Path(folder) / "session.jsonl"
                transcript.write_text("".join(
                    json.dumps({"type": role, "message": {"content": text}}) + "\n"
                    for role, text in turns + [("user", answer)]
                ))
                result = stop(FAULTY, transcript_path=str(transcript))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(bool(result.stdout), blocked)

    def test_each_checked_reply_adds_one_record_to_the_fault_log(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "logs" / "reply-faults.jsonl"
            stop(FAULTY, log=log, session_id="abc")
            stop(CLEAN, log=log, session_id="abc")
            first, second = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual(first["session"], "abc")
        self.assertFalse(first["rewrite"])
        self.assertTrue(any(fault.startswith("semicolon") for fault in first["faults"]))
        self.assertEqual(second["faults"], [])

    def test_rewrite_is_logged_with_its_remaining_faults(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "reply-faults.jsonl"
            result = stop(FAULTY, log=log, stop_hook_active=True)
            entry = json.loads(log.read_text())
        self.assertEqual(result.stdout.strip(), "")
        self.assertTrue(entry["rewrite"])
        self.assertTrue(any(fault.startswith("semicolon") for fault in entry["faults"]))


if __name__ == "__main__":
    unittest.main()
