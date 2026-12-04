#!/usr/bin/env python3
"""Behavior tests for hooks/inject-contract.py, run as Claude Code runs a context hook."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "inject-contract.py"


def inject(part, event_name):
    result = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), part],
        input=json.dumps({"hook_event_name": event_name}), capture_output=True, text=True,
    )
    return result, json.loads(result.stdout)["hookSpecificOutput"]


class InjectContract(unittest.TestCase):
    def test_session_start_receives_each_numbered_block_under_the_size_cap(self):
        for part in ("1", "2"):
            with self.subTest(part=part):
                result, output = inject(part, "SessionStart")
                self.assertEqual(result.stderr, "")
                self.assertEqual(output["hookEventName"], "SessionStart")
                self.assertTrue(output["additionalContext"].startswith(f'<output_contract part="{part} of 2">'))
                self.assertLess(len(output["additionalContext"]), 10_000)

    def test_each_prompt_receives_only_the_length_cap(self):
        _, output = inject("length_cap", "UserPromptSubmit")
        self.assertEqual(output["hookEventName"], "UserPromptSubmit")
        text = output["additionalContext"]
        self.assertTrue(text.startswith("<length_cap>") and text.endswith("</length_cap>"), text)
        self.assertIn("two sentences at most", text)
        self.assertLess(len(text), 400)

    def test_contract_leaves_the_mechanical_reread_to_the_stop_hook(self):
        blocks = "".join(inject(part, "SessionStart")[1]["additionalContext"] for part in ("1", "2"))
        self.assertNotIn("reread.py", blocks)


if __name__ == "__main__":
    unittest.main()
