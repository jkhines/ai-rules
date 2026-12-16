#!/usr/bin/env python3
"""Behavior tests for hooks/reread.py, run through its command-line interface."""
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "reread.py"


def reread(draft, *args):
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *args],
        input=draft, capture_output=True, text=True,
    )


class Reread(unittest.TestCase):
    def test_clean_reply_passes(self):
        result = reread("The migration is complete. All 14 tables use the new index.\n")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_three_prose_sentences_are_allowed(self):
        result = reread("The build passed. The tests passed. The deploy finished.\n")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_fourth_prose_sentence_is_a_fault(self):
        result = reread("The build passed. The tests passed. The deploy finished. The alarm stayed quiet.\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("4 sentences outside lists; the cap is 3.", result.stdout)

    def test_list_items_do_not_count_toward_the_cap(self):
        draft = "The plan needs two changes. Items 1 and 2 list them.\n\n1. Add a forecast. Name the owner.\n2. Add a calendar.\n"
        self.assertEqual(reread(draft).returncode, 0)

    def test_list_continuations_do_not_count_as_commentary(self):
        draft = (
            "1. First option\n\n   The team owns releases. Each lead approves a build.\n"
            "2. Second option\n\n   The team shares releases. One lead approves both builds.\n"
            "\nWhich option do you prefer?"
        )
        result = reread(draft)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_labeled_excerpts_keep_their_own_style(self):
        draft = (
            "## Item 1 of 5\n\n"
            "1. Recommended edit\n\n   Led a team, managing six projects.\n\n"
            "2. Original bullet: The team has grown; the scope expanded.\n\n"
            "3. Revised bullet\n\n   Led six teams, managing two divisions.\n\n"
            "Changes? Proceed? (yes / edit / skip / stop)"
        )
        result = reread(draft)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_excerpt_without_numbering_ends_before_commentary(self):
        draft = (
            "Original text: We finished; we shipped.\n\n"
            "### Revised text\n\nWe shipped, saving time.\nWe met the date. We won. We celebrated.\n\n"
            "The meaning has changed. The date matters. Keep it. Check the title."
        )
        result = reread(draft)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines(), [
            "4 sentences outside lists; the cap is 3.",
            "present perfect: The meaning has changed.",
        ])

    def test_blockquoted_draft_is_not_checked(self):
        draft = (
            "The draft is below.\n\n"
            "> Hi Ana, I'm out Monday, so replies will be slow. Please let me know if you have questions.\n"
            "> The deploy finished. The alarm stayed quiet. The tests passed.\n"
        )
        result = reread(draft)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_sentence_of_34_words_is_allowed(self):
        sentence = " ".join(["word"] * 34) + "."
        self.assertEqual(reread(sentence).returncode, 0)

    def test_sentence_over_34_words_is_a_fault_even_in_a_list(self):
        long = " ".join(["word"] * 35) + "."
        result = reread(f"The review found one problem.\n\n1. {long}\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("35 words", result.stdout)

    def test_each_pattern_rule_flags_its_example(self):
        cases = {
            "semicolon": "The build passed; the deploy failed.",
            "em dash": "The build passed — the deploy failed.",
            "double hyphen": "The build passed -- the deploy failed.",
            "bold": "The **build** passed.",
            "present perfect": "The migration has finished.",
            "-ing clause after a comma": "The tests run in parallel, reducing the time.",
            "mid-sentence if or when": "Increase the timeout if the network is slow.",
            "clauses joined with so or but": "The repository had no changes, so I committed nothing.",
            "this or that as a standalone noun": "That is worth one table.",
            "label and value note": "Status: the migration is complete.",
        }
        for rule, sentence in cases.items():
            with self.subTest(rule=rule):
                result = reread(sentence + "\n")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(rule, result.stdout)

    def test_have_after_a_modal_is_not_the_present_perfect(self):
        for sentence in (
            "I am traveling on Monday, December 7, and will have limited access to email.",
            "The team must have tested the build.",
        ):
            with self.subTest(sentence=sentence):
                result = reread(sentence + "\n")
                self.assertEqual(result.returncode, 0, result.stdout)

    def test_conditions_first_and_series_commas_pass(self):
        draft = "If the network is slow, increase the timeout. The plan needs a forecast, a calendar, and a review.\n"
        result = reread(draft)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_code_is_untouchable(self):
        draft = (
            "Run `git commit --amend; git push` to publish it. The `__init__.py` file stays.\n\n"
            "```bash\nset -e; echo done -- ok\nfoo. bar. baz. qux.\n```\n"
        )
        result = reread(draft)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_restarted_list_label_is_a_fault(self):
        draft = "The plan needs changes.\n\n1. Add a forecast.\n2. Add a calendar.\n\nThe slide follows.\n\n1. Show the title.\n"
        result = reread(draft)
        self.assertEqual(result.returncode, 1)
        self.assertIn("list labels", result.stdout)

    def test_nested_labels_extend_their_parent(self):
        draft = "The plan needs changes.\n\n1. Add a forecast.\n1.1 Add the budget.\n2. Add a calendar.\n"
        self.assertEqual(reread(draft).returncode, 0)

    def test_closing_file_paths_do_not_count_toward_the_cap(self):
        draft = "The script now checks paths. The tests pass.\n\n/home/u/repo/hooks/reread.py\n/home/u/repo/README.md\n~/.claude/hooks/reread.py\n"
        result = reread(draft)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_detail_flag_lifts_the_cap(self):
        result = reread("The build passed. The tests passed. The deploy finished. The alarm stayed quiet.\n", "--detail")
        self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
