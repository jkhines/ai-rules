#!/usr/bin/env python3
"""Behavior tests for hooks/inject-contract.py, run as Claude Code runs a context hook."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "inject-contract.py"


def inject(event_name, *args):
    result = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *args],
        input=json.dumps({"hook_event_name": event_name}), capture_output=True, text=True,
    )
    return result, json.loads(result.stdout)["hookSpecificOutput"]


class InjectContract(unittest.TestCase):
    def test_session_start_receives_single_agents_aligned_contract_under_size_cap(self):
        result, output = inject("SessionStart")
        self.assertEqual(result.stderr, "")
        self.assertEqual(output["hookEventName"], "SessionStart")
        text = output["additionalContext"]
        self.assertTrue(text.startswith("<output_contract>") and text.endswith("</output_contract>"), text[:80])
        self.assertLess(len(text), 10_000)
        for required in (
            "two sentences at most",
            "conversational American English",
            "zero emojis",
            "zero em dashes",
            "zero semicolons",
            "bold text",
            "single top-level sequence",
            "absolute path, one path per line",
        ):
            self.assertIn(required, text)
        for dropped in (
            "34 words",
            "present perfect",
            '"-ing" clause',
            "Label: value",
            'clauses with "and", "so", or "but"',
            "reread.py",
        ):
            self.assertNotIn(dropped, text)

    def test_each_prompt_receives_only_the_length_cap(self):
        _, output = inject("UserPromptSubmit", "length_cap")
        self.assertEqual(output["hookEventName"], "UserPromptSubmit")
        text = output["additionalContext"]
        self.assertTrue(text.startswith("<length_cap>") and text.endswith("</length_cap>"), text)
        self.assertIn("two sentences at most", text)
        self.assertLess(len(text), 400)


if __name__ == "__main__":
    unittest.main()
