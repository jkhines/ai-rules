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
