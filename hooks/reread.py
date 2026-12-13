#!/usr/bin/env python3
"""Check a reply against the mechanical rules of the output contract. The Stop hook, check-reply.py, imports faults().

Usage: reread.py [--detail] [FILE]   (reads standard input when FILE is absent)
Prints one line per fault and exits 1, or prints "No faults." and exits 0.
--detail lifts the three-sentence cap, for a reply to a request for detail.
Numbered items and their indented continuations do not count toward the cap.
Blockquotes and labeled excerpts keep their own wording and style.
"""
import re
import sys
from pathlib import Path

CAP = 3
MAX_WORDS = 33
FENCED_CODE = re.compile(r"^\s*```.*?^\s*```[^\n]*$", re.S | re.M)
INLINE_CODE = re.compile(r"`[^`\n]+`")
HEADING = re.compile(r"^\s*#{1,6}\s")
BLOCKQUOTE = re.compile(r"^\s*>")
EXCERPT = re.compile(
    r"(?:draft|original|revision|rewrite|(?:original|revised|recommended|proposed|requested|draft) "
    r"(?:bullet|content|copy|draft|edit|email|excerpt|message|paragraph|sentence|text|version|wording))"
    r"(?::.*)?", re.I,
)
# The contract ends a reply that changed files with one absolute path per line.
PATH_LINE = re.compile(r"^\s*[~/]\S*\s*$")
LIST_ITEM = re.compile(r"^\s*(?:\d+\.|\d+(?:\.\d+)+\.?)\s")
TOP_LABEL = re.compile(r"^\s*(\d+)\.\s")
PARTICIPLE = (
    r"been|\w{2,}ed|done|gone|seen|taken|given|written|made|sent|built|found|left|kept|brought|"
    r"bought|thought|told|said|got|gotten|become|begun|known|shown|grown|chosen|spoken|broken|run"
)
# After a modal or "to", "have" starts a future, past, or infinitive form, as in "will have limited access."
NOT_AFTER_A_MODAL = "".join(rf"(?<!\b{m}\s)" for m in ("will", "would", "shall", "should", "can", "could", "may", "might", "must", "to"))
NOT_A_VERB = r"(?!(?:nothing|something|anything|everything|during|thing|string|spring|morning|evening|ceiling)\b)"
RULES = [
    ("semicolon", re.compile(r";")),
    ("em dash", re.compile(r"—")),
    ("double hyphen", re.compile(r"\s--\s")),
    ("bold", re.compile(r"\*\*|__")),
    ("present perfect", re.compile(rf"{NOT_AFTER_A_MODAL}\b(?:has|have)\s+(?:not\s+)?(?:{PARTICIPLE})\b", re.I)),
    ("-ing clause after a comma", re.compile(rf",\s+{NOT_A_VERB}\w+ing\b")),
    ("mid-sentence if or when", re.compile(r"\s(?:if|when)\s")),
    ("clauses joined with so or but", re.compile(r",\s+(?:so|but)\s")),
    ("label and value note", re.compile(r"^[A-Z][\w-]*(?: [\w-]+){0,2}:\s")),
    ("this or that as a standalone noun",
     re.compile(r"^(?:This|That)\s+(?:is|was|means|meant|matters|shows|makes|helps|works)\b")),
]
SENTENCE_END =re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"”)]))\s+(?=[A-Z0-9\"“(])")


def sentences(text):
    return [s for s in SENTENCE_END.split(text.strip()) if s]


def faults(draft, detail=False):
    # Code is untouchable, and a backticked span counts as one word.
    draft = INLINE_CODE.sub("code", FENCED_CODE.sub("", draft))
    prose, items, labels = [], [], []
    in_list = False
    excerpt = None
    for line in draft.splitlines():
        if not line.strip():
            if excerpt == "paragraph":
                excerpt = None
            continue
        marker = LIST_ITEM.match(line)
        heading = HEADING.match(line)
        in_list = bool(marker) or (in_list and line[0].isspace())
        if label := TOP_LABEL.match(line):
            labels.append(int(label.group(1)))
        if marker or heading or (excerpt == "item" and not in_list):
            excerpt = None
        text = line[(marker or heading).end():].strip() if marker or heading else line.strip()
        if EXCERPT.fullmatch(text):
            if marker:
                excerpt = "item"
            else:
                excerpt = "paragraph" if text.partition(":")[2].strip() else "pending"
            continue
        if excerpt == "pending":
            excerpt = "paragraph"
        if excerpt or heading or BLOCKQUOTE.match(line) or PATH_LINE.match(line):
            continue
        (items if in_list else prose).extend(sentences(text))
    every = prose + items
    found = []
    if not detail and len(prose) > CAP:
        found.append(f"{len(prose)} sentences outside lists; the cap is {CAP}.")
    if labels != list(range(1, len(labels) + 1)):
        found.append(f"list labels {labels} must rise from 1 with no repeats across the whole reply.")
    for s in every:
        words = len(s.split())
        if words > MAX_WORDS:
            found.append(f"{words} words, over {MAX_WORDS}: {s}")
        for rule, pattern in RULES:
            if pattern.search(s):
                found.append(f"{rule}: {s}")
    return found


def main(argv):
    detail = "--detail" in argv
    paths = [a for a in argv if a != "--detail"]
    draft = Path(paths[0]).read_text() if paths else sys.stdin.read()
    found = faults(draft, detail)
    print("\n".join(found) if found else "No faults.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
