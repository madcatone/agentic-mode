#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mechanical half of the doc-linter protocol.

The rule catalog in ``SKILL.md`` mixes two kinds of rules: rules a machine can
decide (a hedge word is present or it is not) and rules that need judgment (is
this sentence an instruction or explanatory prose?). Reading alone cannot tell
the two apart, so a reader who misses a line reports the category as *passed* --
the user hears "checked, clean" instead of "not found". This script removes the
miss: every mechanically detectable pattern is found by grep-grade matching, and
only the judgment half is left to the reader.

Run it before the reading pass::

    python3 scripts/doc_lint.py <target> [--type skill|claude-md|handoff|readme|runbook|generic]

``python3 scripts/doc_lint.py --selftest`` runs the built-in rule cases instead,
and exits non-zero if any of them regressed.

Output has three parts:

``VIOLATIONS``
    Deterministic. The pattern alone proves the rule is broken (an approximate
    numeric threshold, a condition on the agent's own uncertainty, stacked
    negations, identifier case drift, a skill without frontmatter, an oversize
    body). Each one is a finding. Exit status is 1 when this list is non-empty.

``CANDIDATES``
    Detected mechanically, decided by the reader. The pattern is present; only a
    human or an agent can say whether the sentence is an instruction (finding)
    or explanatory prose (acceptable). Every candidate must be adjudicated and
    then either reported as a finding or dropped -- never left silent.

``COVERAGE``
    Which rule IDs this script decides, which it only detects, and which it does
    not touch at all. The last group is what the report must list under
    ``Not checked``.

Each finding prints as::

    <file>:<line>: [<rule-id>] <message>

Exit status: 0 = no violations, 1 = at least one violation, 2 = usage or I/O
error. Candidates never change the exit status.

Skipped text: fenced code blocks, blockquote lines (``>``), inline code spans,
and quoted strings (``"..."``, ``「...」``, ``『...』``). Deliberate bad examples
belong in one of those. To silence one line, end it with ``<!-- doc-lint:ignore
-->``; to silence a region, wrap it in ``<!-- doc-lint:ignore-start -->`` and
``<!-- doc-lint:ignore-end -->``.

Pure standard library, Python 3.8+.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from typing import List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------
# Rule inventory. coverage: "decide" = violation-grade, "detect" = candidate
# only (reader adjudicates), "none" = no mechanical coverage at all.
# --------------------------------------------------------------------------

RULES: List[Tuple[str, str, str]] = [
    ("T1", "one name per concept", "none"),
    ("T2", "define on first use", "detect"),
    ("T3", "identifiers match between prose and code", "decide"),
    ("S1", "imperative active voice", "detect"),
    ("S2", "one action per step", "detect"),
    ("S3", "sentence length (25 words / 40 chars)", "detect"),
    ("S4", "number every procedure", "detect"),
    ("H1", "no hedge words in instructions", "detect"),
    ("H2", "conditions have testable criteria", "decide"),
    ("H3", "no vague quantifiers", "detect"),
    ("N1", "prohibitions carry a positive alternative", "detect"),
    ("N2", "no stacked negations", "decide"),
    ("P1", "warnings before the step they guard", "none"),
    ("P2", "split files only when the split survives distribution", "none"),
    ("P3", "deletion test", "none"),
    ("P4", "no duplicate or conflicting instructions", "detect"),
    ("E1", "good/bad pairs for critical behavior", "none"),
    ("E2", "examples use the rules' terminology", "none"),
]

TYPE_RULES = {
    "skill": [
        ("D-SK1", "triggering information lives in the frontmatter", "decide"),
        ("D-SK2", "description names concrete trigger phrases", "detect"),
        ("D-SK3", "body opens with the workflow", "detect"),
        ("D-SK4", "body under 500 lines", "decide"),
    ],
    "claude-md": [
        ("D-CM1", "every line is an imperative rule or a needed fact", "none"),
        ("D-CM2", "rules grouped by topic with headers", "decide"),
    ],
    "handoff": [
        ("D-HO1", "every state claim is verifiable", "detect"),
        ("D-HO2", "next actions are imperative and self-contained", "none"),
        ("D-HO3", "entries are timestamped and appended", "decide"),
        ("D-HO4", "open questions listed explicitly", "none"),
    ],
    "readme": [
        ("D-RM1", "first screen answers what/who/how", "none"),
        ("D-RM2", "setup commands are complete and copy-pasteable", "none"),
        ("D-RM3", "stable parts marked against descriptive prose", "none"),
    ],
    "runbook": [
        ("D-RB1", "trigger condition is explicit", "decide"),
        ("D-RB2", "side-effect steps state precondition and rollback", "detect"),
        ("D-RB3", "expected end state is stated", "decide"),
    ],
    "technical-writing": [
        ("TW1", "no semicolon, em dash, or slash in a sentence", "detect"),
        ("TW2", "serial comma in a series", "detect"),
        ("TW3", "no etc.", "decide"),
        ("TW4", "one h1 per page", "decide"),
        ("TW5", "no skipped heading levels", "decide"),
        ("TW6", "this names its antecedent", "detect"),
        ("TW7", "sentence-case headings", "detect"),
    ],
    "generic": [],
}

BODY_LINE_LIMIT = 500
TRIGGER_WINDOW = 30  # D-RB1: trigger wording must appear in the first N body lines.
ROLLBACK_WINDOW = 3  # D-RB2: rollback/abort token within N lines of the side-effect step.

# --------------------------------------------------------------------------
# Patterns
# --------------------------------------------------------------------------

CJK = "\u4e00-\u9fff"

EN_HEDGES = [
    "it might be necessary", "should ideally", "when appropriate",
    "as appropriate", "feel free to", "if possible", "attempt to",
    "appears to", "if needed", "as needed", "seems to", "generally",
    "typically", "ideally", "usually", "consider", "attempt", "might",
    "prefer", "could", "try to", "may",
]

ZH_HEDGES = [
    "建議可以", "一般來說", "如有需要", "儘可能", "應該要", "視情況", "必要時",
    "適當地", "原則上", "基本上", "看起來", "或許", "可能", "適時", "盡量",
    "通常", "似乎", "考慮",
]


def _en_alt(words: Sequence[str]) -> str:
    return "|".join(r"\b" + re.escape(w).replace(" ", r"\s+") + r"\b" for w in words)


HEDGE_RE = re.compile(_en_alt(EN_HEDGES) + "|" + "|".join(re.escape(w) for w in ZH_HEDGES),
                      re.IGNORECASE)

# H2 -- a condition on the agent's own uncertainty can never be tested.
UNDECIDABLE_RE = re.compile(
    r"\b(?:if|when|whenever)\b[^.;:]{0,30}?\b"
    r"(?:unsure|uncertain|unclear|not\s+sure|in\s+doubt|ambiguous)\b"
    r"|(?:若|如果|當)[^。；]{0,15}?(?:不確定|不清楚|不明確)"
    r"|(?:不確定|不清楚|不明確)(?:時|的話)",
    re.IGNORECASE,
)

# H2 -- an approximate number is not a threshold.
APPROX_RE = re.compile(
    r"~\s*\d+|\b(?:about|around|roughly|approximately)\s+\d+|約\s*\d+|大約|左右",
    re.IGNORECASE,
)

# H2 -- a condition whose test is a vague adjective.
COND_RE = re.compile(r"\b(?:if|unless|when|whenever)\b|若|如果|除非|當", re.IGNORECASE)
VAGUE_RE = re.compile(
    r"\b(?:large|small|long|short|slow|fast|big|heavy|complex|simple|messy|"
    r"enough|appropriate|necessary|reasonable|significant|too\s+\w+)\b"
    r"|太大|太長|太多|太少|過大|過長|適當|必要|足夠|合理|複雜",
    re.IGNORECASE,
)

# H3 -- vague quantifiers.
QUANTIFIER_RE = re.compile(
    r"\b(?:some|a\s+few|several|a\s+couple|multiple|as\s+many\s+as\s+needed|"
    r"various|numerous)\b|若干|幾個|一些|數個|許多",
    re.IGNORECASE,
)

# N2 -- stacked negation.
# Implicit negators are listed in the bare form only. The stack this rule hunts
# always governs them with a preceding negator ("do not fail to check"), and
# English requires the bare infinitive in exactly that position, so the bare form
# loses no true positive. The finite forms are descriptive instead of governed --
# "if even that fails to execute, the IDE can't run bundled shell" is a
# conditional whose two halves negate different predicates, not a polarity the
# reader has to unwind -- so they stay out. `omit` is excluded for the mirror
# reason: its bare form is also the free imperative documents use constantly
# ("omit it when there is no ticket"), where the neighbouring negator states the
# condition rather than stacking with it, so the free imperative cannot be told
# apart from the governed "never omit Y" without a reader-level judgement.
NEG_RE = re.compile(
    r"\bnot\b|\bnever\b|\bno\b|\bnone\b|\bcannot\b|\bwithout\b|\bunless\b|n't\b"
    r"|\bfail\s+to\b|\bneglect\s+to\b|\brefrain\s+from\b"
    r"|不|沒|未|勿|別|非|除非",
    re.IGNORECASE,
)
# Compounds that contain a negation character without negating.
NEG_FALSE_FRIENDS = ["非常", "非同步", "未來", "不僅", "不但", "不只", "無論"]
# CJK clause boundaries. A negation on each side of one of these negates its own
# predicate: a further enumerated item (、), the next table cell (|), a coordinate
# predicate (不修 bug 也不加功能), an aside, or the exception a prohibition hangs
# off (不加作者行，除非使用者明確要求). Only negations inside one clause stack into
# a polarity the reader has to compute, so N2 counts each clause on its own.
# `除非` opens its clause instead of ending one, so 除非不 still stacks.
CJK_CLAUSE_BREAK_RE = re.compile(
    r"[、|；：（）()【】\[\]／/]|——|[且並也又而或]|(?=除非)"
)
# English clause boundaries, same principle as the CJK ones but deliberately
# narrower: only the exception opener, which is the English 除非. A prohibition
# and the exception it hangs off negate different predicates (do not merge
# unless the build is green), so each side is its own clause. The opener stays
# with the clause it introduces, so "unless ... not ..." still stacks.
EN_CLAUSE_BREAK_RE = re.compile(
    r"(?=\bunless\b)|(?=\bexcept\s+(?:when|if)\b)", re.IGNORECASE
)

# N1 -- a prohibition with no stated alternative.
PROHIBIT_RE = re.compile(r"\b(?:do\s+not|don't|never|avoid)\b|不要|不得|禁止|勿",
                         re.IGNORECASE)
ALTERNATIVE_RE = re.compile(r"\binstead\b|\brather\s+than\b|改用|請改|改成|應改|改為",
                            re.IGNORECASE)

# S1 -- passive voice.
PASSIVE_RE = re.compile(
    r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+ed|done|made|given|taken|"
    r"written|known|shown|kept|held|sent|built|found|left|set)\b",
    re.IGNORECASE,
)

# S2 -- a step that carries more than one action.
COMPOUND_RE = re.compile(r",\s*(and|then)\s+\w|，\s*(?:並|然後|再)|、\s*(?:並|然後)",
                         re.IGNORECASE)

# S4 -- sequential prose that hides a numbered procedure.
SEQ_EN_RE = re.compile(r"\bfirst(?:ly)?\b[^.!?。！？]{0,200}?\bthen\b", re.IGNORECASE)
SEQ_ZH_RE = re.compile(r"先[^。；！？]{0,60}?(?:再|然後|接著)")
ORDERED_LIST_RE = re.compile(r"^\s*\d+[.)]\s+")

# T2 -- an acronym whose first use carries no expansion. The expansion is the
# long form in parentheses next to the acronym, either order; the parenthetical
# must contain lowercase words (the long form), so "(see)" does not count.
ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,7}\b")
ACRONYM_SKIP = {
    "OK", "ID", "TODO", "README", "API", "CLI", "URL", "URI", "HTTP", "HTTPS",
    "JSON", "YAML", "XML", "CSV", "SQL", "HTML", "CSS", "UTF",
    "ASCII", "UUID", "IP", "TCP", "UDP", "DNS", "SSH", "CPU", "RAM",
    "IO", "I", "II", "III", "IV", "AI", "PR", "MR", "CI", "CD", "EOF", "RFC",
    "ISO", "UTC", "AKA", "EG", "IE", "GET", "PUT", "POST", "PATCH", "HEAD",
}
LOWER_IN_PAREN_RE = re.compile(r"\([^()]*[a-z]{3}[^()]*\)|（[^（）]*[a-z]{3}[^（）]*）")

# D-SK2 -- the frontmatter description carries trigger phrases: a quoted phrase
# or trigger wording. Quotes are matched on the raw frontmatter, unmasked.
DESC_TRIGGER_RE = re.compile(
    r"triggers?\s+on|\buse\b\s+(?:this|when|for)|使用時機|觸發時機", re.IGNORECASE
)

# D-SK3 -- the first body heading carries workflow vocabulary.
SKILL_WORKFLOW_RE = re.compile(
    r"\b(?:workflow|step|steps|run|usage|how|use|using|when|apply|install|"
    r"setup|guide|procedure|quick\s*start|start|工作流|步驟|流程|用法|執行|"
    r"使用|安裝|套用|開始)\b",
    re.IGNORECASE,
)

# D-HO1 -- a hedge applied to a past-tense completion claim: hedge and
# completion token in the same sentence.
CLAIM_HEDGE_RE = re.compile(
    r"\b(?:mostly|nearly|almost|basically|largely|roughly|probably)\b"
    r"|\bi\s+think\b|\bi\s+believe\b|\bshould\s+be\b|\bpretty\s+much\b"
    r"|大致|大部分|差不多|基本(上)?完成|應該(完成|沒問題|快)",
    re.IGNORECASE,
)
CLAIM_DONE_RE = re.compile(
    r"\b(?:done|finished|completed|implemented|migrated|shipped|merged|"
    r"landed|fixed|refactored|rewrote|built|wrote)\b"
    r"|完成|搞定|做完|寫完|改完",
    re.IGNORECASE,
)

# D-HO3 -- a handoff entry carries a leading ISO date.
ISO_ENTRY_RE = re.compile(
    r"^\s*(?:[-*+]\s+|#{1,6}\s+|\d+\.\s+)?\**\s*\d{4}-\d{2}-\d{2}\b"
)

# D-RB1 -- trigger wording in the first TRIGGER_WINDOW body lines.
RUNBOOK_TRIGGER_HEADING_RE = re.compile(
    r"^#{1,6}\s.*\b(?:when|trigger|scenario|時機|適用|觸發)\b", re.IGNORECASE
)
RUNBOOK_TRIGGER_LINE_RE = re.compile(
    r"\b(?:use\s+when|when\s+to\s+(?:use|run)|triggers?\b|適用時機|觸發條件|"
    r"使用時機|何時使用)\b",
    re.IGNORECASE,
)

# D-RB2 -- a side-effect step needs a rollback or abort token nearby.
SIDE_EFFECT_RE = re.compile(
    r"\b(?:deploy|delete|drop|truncate|rm|send|publish|push|overwrite|"
    r"destroy|migrate)\b"
    r"|刪除|部署|發布|推送|寄出|覆寫|清空",
    re.IGNORECASE,
)
ROLLBACK_RE = re.compile(
    r"\b(?:rollback|roll\s+back|abort|undo|revert|restore|dry.?run|backup|"
    r"re.?run)\b|復原|回滾|還原|中止|備份",
    re.IGNORECASE,
)

# D-RB3 -- the expected end state is stated: a verify/expected heading or a
# bold `**Expected:**` list label.
RUNBOOK_VERIFY_RE = re.compile(
    r"^\s*(?:#{1,6}\s.{0,80}|\s*[-*+]\s+\*\*)"
    r".*\b(?:verify|verification|expected|acceptance|done\s+when|"
    r"驗證|預期|驗收|完成條件)\b",
    re.IGNORECASE,
)

# TW1 -- punctuation the instruction style bans. The slash stays a candidate:
# a path or a date is legitimate prose, the reader adjudicates.
TW_PUNCT_RE = re.compile(r"[;；—–]|/")
TW_SERIES_RE = re.compile(r",\s*[A-Za-z]+\s+and\b")
TW_ETC_RE = re.compile(r"\betc\.|等等|之類")
TW_THIS_RE = re.compile(
    r"\b[Tt]his\s+(?:is|was|will|can|should|would|makes|allows|means)\b"
)
TW_TITLE_CASE_RE = re.compile(r"\b[A-Z][a-z]+\s+[A-Z][a-z]+\b")

HEADINGS_RE = re.compile(r"^(#{1,6})\s+(.*)$")

LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)")
SENTENCE_SPLIT_RE = re.compile(r"[.!?;。！？；]+\s*")
WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\-]*")
WS_RE = re.compile(r"\s+")
CJK_RE = re.compile("[" + CJK + "]")
CODE_TOKEN_RE = re.compile(r"`([^`]+)`")
IDENT_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]{3,}$")

MASK_RE = re.compile(r"`[^`]*`|\"[^\"]*\"|\u201c[^\u201d]*\u201d"
                     r"|\u300c[^\u300d]*\u300d|\u300e[^\u300f]*\u300f")

IGNORE_LINE = "<!-- doc-lint:ignore -->"
IGNORE_START = "<!-- doc-lint:ignore-start"
IGNORE_END = "<!-- doc-lint:ignore-end"

SENTENCE_WORD_LIMIT = 25
SENTENCE_CHAR_LIMIT = 40

# --------------------------------------------------------------------------
# Scanning
# --------------------------------------------------------------------------


class Finding:
    def __init__(self, line: int, rule: str, message: str) -> None:
        self.line = line
        self.rule = rule
        self.message = message


class Block:
    """One logical unit of prose: a list item, or a paragraph.

    Hard-wrapped documents break a sentence across several source lines, so a
    line-by-line scan misses every pattern that straddles the break. Blocks join
    the wrapped lines back together and map each match to the source line it
    came from.
    """

    def __init__(self, is_item: bool) -> None:
        self.is_item = is_item
        self.text = ""
        self.starts: List[Tuple[int, int]] = []

    def add(self, line_no: int, masked: str) -> None:
        self.starts.append((len(self.text), line_no))
        self.text += masked.strip() + " "

    def locate(self, pos: int) -> int:
        line = self.starts[0][1]
        for offset, line_no in self.starts:
            if offset > pos:
                break
            line = line_no
        return line

    def span(self) -> Tuple[int, int]:
        """First and last source line of the block."""
        return self.starts[0][1], self.starts[-1][1]


def mask(text: str) -> str:
    """Blank out code spans and quoted strings, keeping the line length."""
    return MASK_RE.sub(lambda m: " " * len(m.group(0)), text)


def classify(path: str, explicit: Optional[str]) -> str:
    if explicit:
        return explicit
    name = path.rsplit("/", 1)[-1].lower()
    if name == "skill.md":
        return "skill"
    if name == "claude.md" or name == "agents.md":
        return "claude-md"
    if name.startswith("handoff"):
        return "handoff"
    if name.startswith("readme"):
        return "readme"
    if name.startswith("runbook"):
        return "runbook"
    return "generic"


def split_sentences(text: str) -> List[Tuple[int, str]]:
    """Sentences as (offset in text, sentence)."""
    out = []
    pos = 0
    for match in SENTENCE_SPLIT_RE.finditer(text):
        if text[pos:match.start()].strip():
            out.append((pos, text[pos:match.start()]))
        pos = match.end()
    if text[pos:].strip():
        out.append((pos, text[pos:]))
    return out


def sentence_too_long(sentence: str) -> Optional[str]:
    cjk = len(CJK_RE.findall(sentence))
    if cjk >= 4:
        if cjk > SENTENCE_CHAR_LIMIT:
            return "%d Chinese characters (limit %d)" % (cjk, SENTENCE_CHAR_LIMIT)
        return None
    words = len(WORD_RE.findall(sentence))
    if words > SENTENCE_WORD_LIMIT:
        return "%d words (limit %d)" % (words, SENTENCE_WORD_LIMIT)
    return None


def count_negations(sentence: str) -> List[str]:
    """Negations that force the reader to compute the polarity.

    A repeated ASCII negator is an enumeration ("no network, no installs"), so
    those count once. Mixed negators stack ("do not run it without a review").

    CJK negators count every time *within one clause*, because a repeated one
    there is the double negative itself (不要不做). Across clause boundaries
    (CJK_CLAUSE_BREAK_RE) they are separate statements -- an enumerated list of
    prohibitions, one table row after another -- so the sentence is scored by
    its worst clause rather than by its total.

    ASCII negators are scored the same way across the exception openers of
    EN_CLAUSE_BREAK_RE, so "do not merge unless the build is green" reads as a
    prohibition plus its exception rather than as a stack, matching how the CJK
    side reads 不要合併，除非 build 是綠的. Both sides are counted per clause but
    on their own clause boundaries, so a sentence with neither opener is scored
    exactly as before.

    An implicit negator ("do not fail to check") is a multi-word form, so its
    inner spacing is collapsed before it joins the set: a line-wrapped "fail to"
    and a single-spaced one are the same negator and must dedupe to one. Every
    single-word negator is unaffected.
    """
    cleaned = sentence
    for friend in NEG_FALSE_FRIENDS:
        cleaned = cleaned.replace(friend, " ")
    worst_ascii = set()
    for clause in EN_CLAUSE_BREAK_RE.split(cleaned):
        ascii_forms = {WS_RE.sub(" ", m.lower()) for m in NEG_RE.findall(clause)
                       if not CJK_RE.search(m)}
        if len(ascii_forms) > len(worst_ascii):
            worst_ascii = ascii_forms
    worst_cjk = []
    for clause in CJK_CLAUSE_BREAK_RE.split(cleaned):
        cjk_forms = [m for m in NEG_RE.findall(clause) if CJK_RE.search(m)]
        if len(cjk_forms) > len(worst_cjk):
            worst_cjk = cjk_forms
    return sorted(worst_ascii) + worst_cjk


def scan_frontmatter(lines: Sequence[str]) -> Tuple[List[str], int]:
    """Return the frontmatter lines and the index of the first body line."""
    if not lines or lines[0].strip() != "---":
        return [], 0
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return list(lines[1:i]), i + 1
    return [], 0


def frontmatter_description(front: Sequence[str]) -> str:
    """The frontmatter description value, as one string, unmasked."""
    value = []
    in_desc = False
    for line in front:
        match = re.match(r"^description:\s*(.*)$", line)
        if match:
            in_desc = True
            if match.group(1).strip():
                value.append(match.group(1))
        elif in_desc:
            if not line.strip():
                continue
            if line[:1] in (" ", "\t") or line.startswith("-"):
                value.append(line.strip())
    return " ".join(value)


def headings(raw: Sequence[str]) -> List[Tuple[(int, int, str)]]:
    """(0-based index, level, text) for headings outside fences."""
    out = []
    in_fence = False
    for index, text in enumerate(raw):
        stripped = text.strip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADINGS_RE.match(stripped)
        if match:
            out.append((index, len(match.group(1)), match.group(2)))
    return out


def acronym_findings(blocks: Sequence[Block]) -> List[Tuple[int, str, int]]:
    """(line, acronym, uses) for acronyms with no expansion at first use."""
    uses = {}
    first = {}
    for block in blocks:
        for token in ACRONYM_RE.findall(block.text):
            uses[token] = uses.get(token, 0) + 1
            first.setdefault(token, block)
    out = []
    for token, count in uses.items():
        if count < 2 or token in ACRONYM_SKIP or re.match(r"^[A-Z]\d+$", token):
            continue
        if LOWER_IN_PAREN_RE.search(first[token].text):
            continue
        out.append((first[token].locate(0), token, count))
    return out


def scan(path: str, doc_type: str) -> Tuple[List[Finding], List[Finding], int]:
    with open(path, "r", encoding="utf-8") as handle:
        raw = handle.read().splitlines()

    violations: List[Finding] = []
    candidates: List[Finding] = []

    front, body_start = scan_frontmatter(raw)
    body_lines = len(raw) - body_start

    if doc_type == "skill":
        joined = "\n".join(front)
        if not front:
            violations.append(Finding(1, "D-SK1", "no YAML frontmatter: a skill "
                                      "carries its triggering information there"))
        else:
            for field in ("name", "description"):
                if not re.search(r"^%s:\s*\S" % field, joined, re.MULTILINE):
                    violations.append(Finding(1, "D-SK1", "frontmatter has no "
                                              "non-empty `%s` field" % field))
            desc = frontmatter_description(front)
            if desc and not (MASK_RE.search(desc) or DESC_TRIGGER_RE.search(desc)):
                candidates.append(Finding(1, "D-SK2", "frontmatter description "
                                          "carries no quoted trigger phrase and "
                                          "no trigger wording -- name the phrases "
                                          "a user would type"))
        if body_lines > BODY_LINE_LIMIT:
            violations.append(Finding(body_start + 1, "D-SK4", "body is %d lines "
                                      "(limit %d)" % (body_lines, BODY_LINE_LIMIT)))

    in_fence = False
    in_ignore = False
    code_tokens = {}
    blocks: List[Block] = []
    current: Optional[Block] = None

    for index, text in enumerate(raw, start=1):
        stripped = text.strip()

        if stripped.startswith(IGNORE_START):
            in_ignore, current = True, None
            continue
        if stripped.startswith(IGNORE_END):
            in_ignore, current = False, None
            continue
        if in_ignore or IGNORE_LINE in text:
            current = None
            continue

        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            current = None
            continue
        if in_fence or stripped.startswith(">"):
            current = None
            continue

        # T3 needs the code spans, so read them before masking.
        for token in CODE_TOKEN_RE.findall(text):
            token = token.strip()
            if IDENT_RE.match(token):
                key = token.lower().replace("_", "").replace("-", "")
                seen = code_tokens.setdefault(key, {})
                seen.setdefault(token, index)

        line = mask(text)
        if not line.strip() or line.lstrip().startswith("#") or stripped == "---":
            current = None
            continue

        if LIST_ITEM_RE.match(line) or current is None:
            current = Block(bool(LIST_ITEM_RE.match(line)))
            blocks.append(current)
        current.add(index, line)

    for block in blocks:
        body = block.text

        for match in UNDECIDABLE_RE.finditer(body):
            violations.append(Finding(block.locate(match.start()), "H2",
                                      "condition tests the agent's own certainty and "
                                      "can never be decided: %r"
                                      % match.group(0).strip()))
        for match in APPROX_RE.finditer(body):
            violations.append(Finding(block.locate(match.start()), "H2",
                                      "approximate threshold %r is not testable: "
                                      "state the exact number"
                                      % match.group(0).strip()))

        for offset, sentence in split_sentences(body):
            line_no = block.locate(offset)
            negations = count_negations(sentence)
            if len(negations) > 1:
                violations.append(Finding(line_no, "N2", "%d negations in one sentence "
                                          "(%s): rewrite as a positive statement"
                                          % (len(negations),
                                             ", ".join(repr(n) for n in negations))))
            if block.is_item:
                too_long = sentence_too_long(sentence)
                if too_long:
                    candidates.append(Finding(line_no, "S3", "%s -- split it, unless "
                                              "this sentence is explanatory prose"
                                              % too_long))
            prohibition = PROHIBIT_RE.search(sentence)
            if prohibition and not ALTERNATIVE_RE.search(sentence[prohibition.end():]):
                candidates.append(Finding(line_no, "N1", "prohibition %r with no "
                                          "alternative after it: check whether the "
                                          "next sentence states what to do instead"
                                          % prohibition.group(0).strip()))
            if doc_type == "handoff":
                hedge = CLAIM_HEDGE_RE.search(sentence)
                if hedge and CLAIM_DONE_RE.search(sentence):
                    candidates.append(Finding(line_no, "D-HO1", "completion claim "
                                              "carries a hedge %r -- state what is "
                                              "done and what remains, with the "
                                              "evidence"
                                              % hedge.group(0).strip()))
            if doc_type == "technical-writing":
                for pattern, rule, message in (
                    (TW_SERIES_RE, "TW2", "%r missing the serial comma -- "
                     "write 'A, B, and C'"),
                    (TW_THIS_RE, "TW6", "%r points this at a clause -- name "
                     "the antecedent instead"),
                ):
                    hit = pattern.search(sentence)
                    if hit:
                        candidates.append(Finding(line_no, rule,
                                                  message % hit.group(0).strip()))


        for match in HEDGE_RE.finditer(body):
            candidates.append(Finding(block.locate(match.start()), "H1",
                                      "hedge word %r -- a finding in an instruction "
                                      "sentence, acceptable in explanatory prose"
                                      % match.group(0).strip()))

        if not block.is_item:
            if doc_type == "technical-writing":
                punct = TW_PUNCT_RE.search(body)
                if punct:
                    candidates.append(Finding(block.locate(punct.start()), "TW1",
                                              "banned punctuation %r -- a period "
                                              "separates sentences; adjudicate a "
                                              "slash (a path, a date)"
                                              % punct.group(0).strip()))
            seq = SEQ_EN_RE.search(body) or SEQ_ZH_RE.search(body)
            if seq:
                start_line, end_line = block.span()
                window = raw[max(0, start_line - 1 - ROLLBACK_WINDOW):
                             end_line + ROLLBACK_WINDOW]
                if not any(ORDERED_LIST_RE.match(line) for line in window):
                    candidates.append(Finding(block.locate(seq.start()), "S4",
                                              "sequential prose with no numbered "
                                              "list within three lines -- number "
                                              "the steps"))
        for match in QUANTIFIER_RE.finditer(body):
            candidates.append(Finding(block.locate(match.start()), "H3",
                                      "vague quantifier %r -- replace it with a number "
                                      "when the quantity changes behavior"
                                      % match.group(0).strip()))
        vague = VAGUE_RE.search(body)
        if COND_RE.search(body) and vague:
            candidates.append(Finding(block.locate(vague.start()), "H2",
                                      "condition rests on a vague term %r -- check "
                                      "that the agent can test it"
                                      % vague.group(0).strip()))
        for match in PASSIVE_RE.finditer(body):
            candidates.append(Finding(block.locate(match.start()), "S1",
                                      "passive construction %r -- name the actor if "
                                      "this line is an instruction"
                                      % match.group(0).strip()))
        if block.is_item:
            match = COMPOUND_RE.search(body)
            if match:
                candidates.append(Finding(block.locate(match.start()), "S2",
                                          "step carries more than one action -- split "
                                          "it into one action per step"))

    for key, spellings in code_tokens.items():
        if len(spellings) > 1:
            names = sorted(spellings)
            violations.append(Finding(min(spellings.values()), "T3",
                                      "identifier spelled %s -- one spelling per "
                                      "identifier" % " and ".join(repr(n) for n in names)))

    # P4 -- the same instruction stated twice.
    seen_items = {}
    in_fence = False
    in_ignore = False
    for index, text in enumerate(raw, start=1):
        stripped = text.strip()
        if stripped.startswith(IGNORE_START):
            in_ignore = True
            continue
        if stripped.startswith(IGNORE_END):
            in_ignore = False
            continue
        if in_ignore or IGNORE_LINE in text:
            continue
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or stripped.startswith(">"):
            continue
        if not LIST_ITEM_RE.match(text):
            continue
        norm = re.sub(r"[\s*`_]+", " ", LIST_ITEM_RE.sub("", text)).strip().lower()
        if len(norm) < 20:
            continue
        if norm in seen_items:
            candidates.append(Finding(index, "P4", "repeats the instruction on line "
                                      "%d -- state each rule once, or state the "
                                      "precedence" % seen_items[norm]))
        else:
            seen_items[norm] = index

    # T2 -- acronyms with no expansion at first use.
    for line, token, count in acronym_findings(blocks):
        candidates.append(Finding(line, "T2", "acronym %r used %d times with no "
                                  "expansion at first use -- expand it once, or "
                                  "drop the term if it is not project-specific"
                                  % (token, count)))

    body_headings = [h for h in headings(raw) if h[0] >= body_start]
    if doc_type == "skill":
        for index, _, text in body_headings[:1]:
            if not SKILL_WORKFLOW_RE.search(text):
                candidates.append(Finding(index + 1, "D-SK3", "first body heading "
                                          "%r carries no workflow vocabulary -- "
                                          "the body should open with the workflow"
                                          % text[:40]))

    if doc_type == "claude-md":
        level2 = [h for h in body_headings if h[1] >= 2]
        if not level2 and body_lines >= 10:
            violations.append(Finding(body_start + 1, "D-CM2", "no topic headers "
                                      "in a %d-line body -- group the rules by "
                                      "topic under ## headings" % body_lines))

    if doc_type == "handoff":
        has_content = any(line.strip() for line in raw[body_start:])
        has_date = any(ISO_ENTRY_RE.match(line) for line in raw[body_start:])
        if has_content and not has_date:
            violations.append(Finding(body_start + 1, "D-HO3", "no entry carries "
                                      "a leading ISO date -- append each entry "
                                      "under an ISO date header"))

    if doc_type == "runbook":
        window = raw[body_start:body_start + TRIGGER_WINDOW]
        if not any(RUNBOOK_TRIGGER_HEADING_RE.match(line)
                   or RUNBOOK_TRIGGER_LINE_RE.search(mask(line))
                   for line in window):
            violations.append(Finding(body_start + 1, "D-RB1", "no trigger "
                                      "wording (a when/trigger heading, or "
                                      "'use when' wording) in the first %d body "
                                      "lines" % TRIGGER_WINDOW))
        if not any(RUNBOOK_VERIFY_RE.match(line) for line in raw[body_start:]):
            violations.append(Finding(body_start + 1, "D-RB3", "no verify or "
                                      "expected heading -- state the end state "
                                      "the executor checks against"))
        fence = False
        in_ignore = False
        masked = [mask(text) for text in raw]
        for index, text in enumerate(raw, start=1):
            stripped = text.strip()
            if stripped.startswith(IGNORE_START):
                in_ignore = True
                continue
            if stripped.startswith(IGNORE_END):
                in_ignore = False
                continue
            if in_ignore or IGNORE_LINE in text:
                continue
            if stripped.startswith("```") or stripped.startswith("~~~"):
                fence = not fence
                continue
            if fence or stripped.startswith(">"):
                continue
            if SIDE_EFFECT_RE.search(masked[index - 1]):
                lo = max(0, index - 1 - ROLLBACK_WINDOW)
                hi = index + ROLLBACK_WINDOW
                context = " ".join(masked[lo:hi])
                if not ROLLBACK_RE.search(context):
                    candidates.append(Finding(index, "D-RB2", "side-effect step "
                                              "with no rollback, abort, or 復原 "
                                              "token within three lines"))

    if doc_type == "technical-writing":
        h1s = [h for h in headings(raw) if h[1] == 1]
        if len(h1s) != 1:
            at = h1s[1][0] + 1 if len(h1s) > 1 else 1
            violations.append(Finding(at, "TW4", "%d h1 headings (one per page)"
                                      % len(h1s)))
        prev = 0
        for index, level, _ in headings(raw):
            if prev and level > prev + 1:
                violations.append(Finding(index + 1, "TW5",
                                          "heading level jump from %d to %d"
                                          % (prev, level)))
            prev = level
        for index, level, text in headings(raw):
            if TW_TITLE_CASE_RE.search(mask(text)):
                candidates.append(Finding(index + 1, "TW7", "heading %r looks "
                                          "Title Case -- headings are sentence "
                                          "case" % text[:40]))
        fence = False
        in_ignore = False
        for index, text in enumerate(raw, start=1):
            stripped = text.strip()
            if stripped.startswith(IGNORE_START):
                in_ignore = True
                continue
            if stripped.startswith(IGNORE_END):
                in_ignore = False
                continue
            if in_ignore or IGNORE_LINE in text:
                continue
            if stripped.startswith("```") or stripped.startswith("~~~"):
                fence = not fence
                continue
            if fence or stripped.startswith(">"):
                continue
            hit = TW_ETC_RE.search(mask(text))
            if hit:
                violations.append(Finding(index, "TW3", "%r is a finding -- name "
                                          "the items or end the list"
                                          % hit.group(0).strip()))

    violations.sort(key=lambda f: (f.line, f.rule))
    candidates.sort(key=lambda f: (f.line, f.rule))
    return violations, candidates, body_lines


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------


def emit(path: str, findings: Sequence[Finding]) -> None:
    for finding in findings:
        print("  %s:%d: [%s] %s" % (path, finding.line, finding.rule, finding.message))


def plural(count: int, word: str) -> str:
    return "%d %s%s" % (count, word, "" if count == 1 else "s")


def report(path: str, doc_type: str) -> int:
    violations, candidates, body_lines = scan(path, doc_type)
    rules = RULES + TYPE_RULES.get(doc_type, [])

    print("doc-lint: %s (type: %s, %d body lines)" % (path, doc_type, body_lines))
    print("")
    print("VIOLATIONS (deterministic -- each one is a finding)")
    if violations:
        emit(path, violations)
    else:
        print("  none")
    print("  %s" % plural(len(violations), "violation"))
    print("")
    print("CANDIDATES (detected here, decided by you -- adjudicate every one)")
    if candidates:
        emit(path, candidates)
    else:
        print("  none")
    print("  %s" % plural(len(candidates), "candidate"))
    print("")
    print("COVERAGE")
    decided = [r for r in rules if r[2] == "decide"]
    detected = [r for r in rules if r[2] == "detect"]
    uncovered = [r for r in rules if r[2] == "none"]
    print("  decided by this script: %s" % ", ".join(r[0] for r in decided))
    print("  detected here, you decide: %s" % ", ".join(r[0] for r in detected))
    print("  NOT CHECKED -- read for these yourself, or report them as not checked:")
    for rule_id, name, _ in uncovered:
        print("    %s -- %s" % (rule_id, name))
    return 1 if violations else 0


# --------------------------------------------------------------------------
# Self-test
# --------------------------------------------------------------------------

# (sentence, expected negation count). The count is what N2 reports; N2 fires
# above 1. These pin the boundary between an enumeration of separately negated
# items, which reads fine, and a stack the reader has to unwind.
N2_CASES = [
    # Enumerations and coordinate predicates -- one negation per statement.
    ("不接受括號 scope、不接受 `ops` type、另接受 `release` type", 1),
    ("| `refactor` | 重寫／重組程式碼，不修 bug 也不加功能 | | `style` | 純格式，不改語意 |", 1),
    ("以上皆非且不動 src/test 檔", 1),
    ("無 type、非祈使、未大寫", 1),
    ("只有 CI 設定歸 ci，不歸 build——兩型不重疊", 1),
    # A prohibition plus the exception it hangs off.
    ("不加作者行，除非使用者明確要求", 1),
    # False friends stay invisible.
    ("非常重要，所以不要略過", 1),
    # Real stacks -- the reader has to compute the polarity.
    ("不要不做已經排程的檢查", 2),
    ("不要不去不做這件事", 3),
    ("非做不可", 2),
    ("不得不改寫這段", 2),
    ("不要提交，除非測試沒失敗", 2),
    # ASCII enumerations behave as before.
    ("no network, no installs", 1),
    # A prohibition plus the exception it hangs off -- the English 不要 X，除非 Y.
    ("do not merge unless the build is green", 1),
    ("do not commit unless the reviewer asked for the change", 1),
    ("do not deploy except when there is no rollback plan", 1),
    # Real ASCII stacks -- the reader has to compute the polarity.
    ("never not run the scheduled check", 2),
    ("do not leave the branch without a review", 2),
    ("you cannot merge without a second approval", 2),
    # The stack sits inside the exception clause, so it still counts.
    ("do not commit unless the tests did not fail", 2),
    # Implicit negators. Alone they are the sentence's own single polarity.
    ("fail to check the manifest and the release breaks", 1),
    ("refrain from merging on a red build", 1),
    # Governed by a negator, they are the double negative this rule hunts.
    ("do not fail to check the manifest before you tag", 2),
    ("never refrain from filing the incident note", 2),
    ("do not neglect to update the changelog", 2),
    # Finite forms are descriptive, so they are not negators: the only negation
    # here is the consequent's, and the conditional is not a stack.
    ("if even that fails to execute, the IDE can't run bundled shell", 1),
    # `omit` stays out -- the free imperative reads as a condition, not a stack.
    ("omit the ticket id when there is no ticket", 1),
]


# --------------------------------------------------------------------------
# Report contract (Step 4 of the playbook) -- `--check-report`
# --------------------------------------------------------------------------

REPORT_HEADER_RE = re.compile(
    r"^\*\*Type\*\*:\s*.+?\|\s*\*\*Language\*\*:\s*.+?\|\s*\*\*Findings\*\*:\s*"
    r"(\d+)\s*\(\s*(\d+)\s*error\s*,\s*(\d+)\s*warning\s*,\s*(\d+)\s*info\s*\)\s*$",
    re.IGNORECASE)
REPORT_FINDING_TITLE_RE = re.compile(
    r"^###\s+\[([A-Za-z0-9-]+)\s*·\s*(error|warning|info)\]", re.IGNORECASE)
# A Passed entry names its evidence: the script run, or what you read.
REPORT_EVIDENCE_RE = re.compile(
    r"doc_lint|scripts?|command|read|§|讀|執行|機械|命令", re.IGNORECASE)
REPORT_RULE_ID_RE = re.compile(r"\b(?:D-[A-Z]{2}\d|TW\d|[A-Z]\d)\b")


def _report_section(lines: Sequence[str], name: str) -> Optional[List[str]]:
    """Body lines of a `## <name>` section, or None when it is absent."""
    start = None
    for i, line in enumerate(lines):
        if line.strip() == "## " + name:
            start = i + 1
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start, len(lines)):
        if lines[j].strip().startswith("## "):
            end = j
            break
    return lines[start:end]


def check_report(text: str) -> List[Tuple[str, str]]:
    """Mechanical checks on a lint report against the playbook's Step 4 contract.

    Each violation prints as ``[code] message``. Codes: ``header`` (the Type /
    Language / Findings count line, present and consistent with the body),
    ``summary`` (the Summary section carries prose), ``finding-format``
    (verbatim quote + Problem + Rewrite per finding), ``finding-count`` (cap of
    15), ``passed-evidence`` (every Passed entry names its rule IDs and its
    evidence), ``not-checked`` (the section exists and is non-empty), and
    ``overlap`` (a rule ID under both Passed and Not checked).
    """
    lines = text.splitlines()
    violations = []

    header = None
    for line in lines:
        match = REPORT_HEADER_RE.match(line.strip())
        if match:
            header = match
            break
    if header is None:
        violations.append(("header", "no header line of the form "
                           "'**Type**: ... | **Language**: ... | **Findings**: "
                           "N (x error, y warning, z info)'"))

    summary = _report_section(lines, "Summary")
    if summary is None or not any(line.strip() for line in summary):
        violations.append(("summary", "no non-empty Summary section"))

    finding_lines = _report_section(lines, "Findings")
    if finding_lines is None:
        violations.append(("finding-format", "no Findings section"))
        finding_lines = []

    blocks = []
    current = None
    for line in finding_lines:
        if line.startswith("### "):
            if current:
                blocks.append(current)
            current = [line]
        elif current is not None:
            current.append(line)
    if current:
        blocks.append(current)

    n_findings = len(blocks)
    if n_findings > 15:
        violations.append(("finding-count", "%d findings in the report (cap 15)"
                           % n_findings))

    severities = {"error": 0, "warning": 0, "info": 0}
    for block in blocks:
        title = REPORT_FINDING_TITLE_RE.match(block[0].strip())
        if title:
            severities[title.group(2).lower()] += 1
        joined = "\n".join(block)
        if not re.search(r"^\s*>", joined, re.MULTILINE):
            violations.append(("finding-format", "finding %r carries no verbatim "
                               "quote (a blockquote of the offending text)"
                               % block[0].strip()[:40]))
        if "**Problem**:" not in joined:
            violations.append(("finding-format", "finding %r carries no "
                               "**Problem** line"
                               % block[0].strip()[:40]))
        if "**Rewrite**:" not in joined:
            violations.append(("finding-format", "finding %r carries no "
                               "**Rewrite** line"
                               % block[0].strip()[:40]))

    if header is not None:
        n_, x_, y_, z_ = (int(g) for g in header.groups())
        got = (n_findings, severities["error"], severities["warning"],
               severities["info"])
        if (n_, x_, y_, z_) != got:
            violations.append(("header", "header counts %d/%d/%d/%d disagree "
                               "with the body (%d findings, %d error, %d "
                               "warning, %d info)" % ((n_, x_, y_, z_) + got)))

    passed = _report_section(lines, "Passed")
    if passed is None:
        violations.append(("passed-evidence", "no Passed section"))
        passed_ids = set()
    else:
        passed_ids = set()
        for line in passed:
            stripped = line.strip()
            if not stripped:
                continue
            ids = set(REPORT_RULE_ID_RE.findall(stripped))
            if not ids:
                violations.append(("passed-evidence", "passed entry names no "
                                   "rule ID: %r" % stripped[:40]))
            if not REPORT_EVIDENCE_RE.search(stripped):
                violations.append(("passed-evidence", "passed entry names no "
                                   "evidence (the script run, or what you "
                                   "read): %r" % stripped[:40]))
            passed_ids |= ids

    not_checked = _report_section(lines, "Not checked")
    if not_checked is None:
        violations.append(("not-checked", "no Not checked section"))
    else:
        content = [l.strip() for l in not_checked if l.strip()]
        if not content:
            violations.append(("not-checked", "empty Not checked section (write "
                               "'none' when the list is empty)"))
        not_ids = set()
        for line in content:
            not_ids |= set(REPORT_RULE_ID_RE.findall(line))
        for rule_id in sorted(passed_ids & not_ids):
            violations.append(("overlap", "rule ID %s listed under both Passed "
                               "and Not checked" % rule_id))

    return violations


def _lint_text(text: str, doc_type: str) -> Tuple[List[Finding], List[Finding]]:
    """scan() over a temp file -- the file-case harness for the selftest."""
    handle = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False,
                                         encoding="utf-8")
    try:
        handle.write(text)
        handle.close()
        violations, candidates, _ = scan(handle.name, doc_type)
        return violations, candidates
    finally:
        os.unlink(handle.name)


def _rules(findings: Sequence[Finding]) -> set:
    return {f.rule for f in findings}


# Each new decide/detect rule carries one fire case and one clean case. Decided
# rules belong in the violations set, detected rules in the candidates set.
DOC_CASES = [
    ("T2 fire: acronym, two uses, no expansion",
     "generic",
     "The ETL job runs each night.\nThe ETL job also fails each night.\n",
     set(), {"T2"}),
    ("T2 clean: expansion at first use",
     "generic",
     "The ETL (extract, transform, load) job runs.\nThe ETL job also fails.\n",
     set(), set()),
    ("S4 fire: sequential prose, no numbered list",
     "generic",
     "First parse the config, then apply the overrides.\n",
     set(), {"S4"}),
    ("S4 clean: numbered list within three lines",
     "generic",
     "First parse the config, then apply the overrides.\n\n"
     "1. Parse the config.\n2. Apply the overrides.\n",
     set(), set()),
    ("D-SK2 fire: description without trigger phrases",
     "skill",
     "---\nname: demo\ndescription: Does the thing.\n---\n\n# Demo\n\n"
     "## Run it\n\nRun the tool.\n",
     set(), {"D-SK2"}),
    ("D-SK2 clean: quoted trigger phrase",
     "skill",
     "---\nname: demo\n"
     'description: "Does the thing. Use when the repo grows."\n'
     "---\n\n# Demo\n\n## Run it\n\nRun the tool.\n",
     set(), set()),
    ("D-SK3 fire: first heading is background",
     "skill",
     "---\nname: demo\ndescription: Use when the repo grows.\n---\n\n# Demo\n\n"
     "## Background\n\nThe tool exists.\n",
     set(), {"D-SK3"}),
    ("D-SK3 clean: workflow heading",
     "skill",
     "---\nname: demo\ndescription: Use when the repo grows.\n---\n\n# Demo\n\n"
     "## Run it\n\nRun the tool.\n",
     set(), set()),
    ("D-CM2 fire: rules with no topic headers",
     "claude-md",
     "# Rules\n\n" + ("Do the thing.\n" * 12),
     {"D-CM2"}, set()),
    ("D-CM2 clean: topic headers present",
     "claude-md",
     "# Rules\n\n## Topic\n\n" + ("Do the thing.\n" * 12),
     set(), set()),
    ("D-HO1 fire: hedged completion claim",
     "handoff",
     "2026-01-01\n\nThe refactor is mostly done.\n",
     set(), {"D-HO1"}),
    ("D-HO1 clean: unhedged claims with evidence",
     "handoff",
     "2026-01-01\n\nModule A migrated; module B remains.\n",
     set(), set()),
    ("D-HO3 fire: no ISO date in the body",
     "handoff",
     "Work happened.\n",
     {"D-HO3"}, set()),
    ("D-HO3 clean: ISO-dated entry",
     "handoff",
     "- 2026-01-01 migrated module A\n",
     set(), set()),
    ("D-RB1 fire: no trigger wording near the top",
     "runbook",
     "# Deploy\n\nDeploy the service.\n",
     {"D-RB1"}, set()),
    ("D-RB1 clean: when-to-run heading",
     "runbook",
     "## When to run\n\nUse when the queue backs up.\n\nDeploy the service.\n",
     set(), set()),
    ("D-RB2 fire: side effect with no rollback nearby",
     "runbook",
     "## When to run\n\nUse when the queue backs up.\n\n## Verify\n\n"
     "- Deploy the service.\n",
     set(), {"D-RB2"}),
    ("D-RB2 clean: rollback token within three lines",
     "runbook",
     "## When to run\n\nUse when the queue backs up.\n\n## Verify\n\n"
     "- Deploy the service.\n"
     "- Rollback: re-run the previous tag.\n",
     set(), set()),
    ("D-RB3 fire: no verify heading",
     "runbook",
     "# Deploy\n\n## When to run\n\nDeploy the service.\n",
     {"D-RB3"}, set()),
    ("D-RB3 clean: verify heading",
     "runbook",
     "## When to run\n\nUse when the queue backs up.\n\n## Verify\n\n"
     "Deploy the service.\n",
     set(), set()),
    ("TW1 fire: semicolon joins two sentences",
     "technical-writing",
     "# Demo\n\nRun it; then check.\n",
     set(), {"TW1"}),
    ("TW1 clean: periods between sentences",
     "technical-writing",
     "# Demo\n\nRun it. Then check.\n",
     set(), set()),
    ("TW2 fire: series without the serial comma",
     "technical-writing",
     "# Demo\n\nBuy A, B and C.\n",
     set(), {"TW2"}),
    ("TW2 clean: serial comma present",
     "technical-writing",
     "# Demo\n\nBuy A, B, and C.\n",
     set(), set()),
    ("TW3 fire: etc. in the body",
     "technical-writing",
     "# Demo\n\nUse etc. here.\n",
     {"TW3"}, set()),
    ("TW3 clean: no etc.",
     "technical-writing",
     "# Demo\n\nUse the first two items.\n",
     set(), set()),
    ("TW4 fire: two h1 headings",
     "technical-writing",
     "# One\n\nText.\n\n# Two\n\nText.\n",
     {"TW4"}, set()),
    ("TW4 clean: one h1",
     "technical-writing",
     "# One\n\nText.\n\n## Two\n\nText.\n",
     set(), set()),
    ("TW5 fire: skipped heading level",
     "technical-writing",
     "# One\n\nText.\n\n### Deep\n\nText.\n",
     {"TW5"}, set()),
    ("TW5 clean: no skipped level",
     "technical-writing",
     "# One\n\nText.\n\n## Two\n\nText.\n",
     set(), set()),
    ("TW6 fire: this points at a clause",
     "technical-writing",
     "# Demo\n\nThis is the result.\n",
     set(), {"TW6"}),
    ("TW6 clean: this names a noun",
     "technical-writing",
     "# Demo\n\nThis guide tells you how.\n",
     set(), set()),
    ("TW7 fire: Title Case heading",
     "technical-writing",
     "# Demo\n\n## Picking Mode Names\n\nText.\n",
     set(), {"TW7"}),
    ("TW7 clean: sentence-case heading",
     "technical-writing",
     "# Demo\n\n## Pick the mode\n\nText.\n",
     set(), set()),
    # Existing rules, sampled.
    ("H1 detect: hedge word",
     "generic",
     "Run the tool. Ideally run it twice.\n",
     set(), {"H1"}),
    ("H2 decide: approximate threshold",
     "generic",
     "Wait about 5 seconds, then check.\n",
     {"H2"}, set()),
    ("N2 decide: stacked negation",
     "generic",
     "Do not fail to check the manifest.\n",
     {"N2"}, set()),
    ("S3 detect: long list-item sentence",
     "generic",
     "- " + ("word " * 26) + "\n",
     set(), {"S3"}),
]


CLEAN_REPORT = """# Lint report: demo.md

**Type**: generic | **Language**: English | **Findings**: 1 (1 error, 0 warning, 0 info)
**Mechanical pass**: `python3 scripts/doc_lint.py demo.md` -- 0 violations, 2 candidates

## Summary
Terminology drift is the biggest systemic problem.

## Findings

### [T1 · error] Two names for the output
> Generate the report. Save the document to outputs.

**Problem**: An agent may treat "document" and "report" as two files.
**Rewrite**:
> Generate the report. Save the report to outputs.

## Passed
- T3 -- decided by `doc_lint.py`.
- H1 -- read the document for it (§ sentences).

## Not checked
- P1 -- no mechanical coverage and not read for.
"""


def selftest() -> int:
    failures = 0
    for sentence, expected in N2_CASES:
        found = count_negations(sentence)
        ok = len(found) == expected
        if not ok:
            failures += 1
        print("  %-4s N2 expected %d, got %d %-28s %s"
              % ("PASS" if ok else "FAIL", expected, len(found),
                 "(" + ", ".join(found) + ")", sentence))
    for label, doc_type, text, want_violations, want_candidates in DOC_CASES:
        violations, candidates = _lint_text(text, doc_type)
        v_rules, c_rules = _rules(violations), _rules(candidates)
        ok = (want_violations <= v_rules and want_candidates <= c_rules
              and not (want_violations & c_rules)
              and not (want_candidates & v_rules))
        if not ok:
            failures += 1
        print("  %-4s %s" % ("PASS" if ok else "FAIL", label))
    report_cases = [
        ("check-report clean: compliant report",
         CLEAN_REPORT, []),
        ("check-report fire: missing header line",
         CLEAN_REPORT.replace("**Type**:", "Types:"), [("header",)]),
        ("check-report fire: header counts disagree",
         CLEAN_REPORT.replace("**Findings**: 1 (1 error",
                              "**Findings**: 2 (1 error"), [("header",)]),
        ("check-report fire: no Summary",
         CLEAN_REPORT.replace("## Summary", "## Summaries"), [("summary",)]),
        ("check-report fire: finding without a Problem line",
         CLEAN_REPORT.replace("**Problem**:", "Issue:"), [("finding-format",)]),
        ("check-report fire: more than 15 findings",
         CLEAN_REPORT.replace(
             "**Rewrite**:\n> Generate the report. Save the report to outputs.",
             "**Rewrite**:\n> Generate the report. Save the report to outputs.\n\n"
             + "\n".join(
                 "### [T1 · error] Extra %d\n> quote %d\n\n"
                 "**Problem**: drift %d.\n"
                 "**Rewrite**:\n> fix %d" % (i, i, i, i) for i in range(1, 16))),
         [("finding-count",)]),
    ]
    for label, text, want_codes in report_cases:
        got = check_report(text)
        codes = [code for code, _ in got]
        ok = all(code in codes for code, *_ in want_codes)
        if not ok:
            failures += 1
        print("  %-4s %s" % ("PASS" if ok else "FAIL", label))
    print("")
    print("doc_lint selftest: %d of %d cases passed"
          % ((len(N2_CASES) + len(DOC_CASES) + len(report_cases) - failures),
             len(N2_CASES) + len(DOC_CASES) + len(report_cases)))
    return 1 if failures else 0


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="doc_lint.py",
        description="Mechanical checks for the doc-linter rule catalog.",
    )
    parser.add_argument("paths", nargs="*", help="document(s) to lint")
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="run the built-in rule cases and exit",
    )
    parser.add_argument(
        "--type",
        dest="doc_type",
        choices=sorted(TYPE_RULES),
        default=None,
        help="document type (default: inferred from the file name)",
    )
    parser.add_argument(
        "--check-report",
        dest="check_report",
        metavar="REPORT",
        default=None,
        help="validate a lint report against the playbook's report contract",
    )
    return parser.parse_args(list(argv))


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.selftest:
        return selftest()
    if args.check_report:
        try:
            with open(args.check_report, encoding="utf-8") as handle:
                text = handle.read()
        except OSError as exc:
            print("doc_lint: I/O error: %s" % exc, file=sys.stderr)
            return 2
        except UnicodeDecodeError as exc:
            print("doc_lint: %s is not UTF-8 text: %s"
                  % (args.check_report, exc), file=sys.stderr)
            return 2
        violations = check_report(text)
        for code, message in violations:
            print("[{0}] {1}".format(code, message))
        if violations:
            print("check-report: {0} violation(s)".format(len(violations)))
            return 1
        print("check-report: clean")
        return 0
    if not args.paths:
        print("doc_lint: no document given", file=sys.stderr)
        return 2
    status = 0
    for i, path in enumerate(args.paths):
        if i:
            print("")
        try:
            status = max(status, report(path, classify(path, args.doc_type)))
        except OSError as exc:
            print("doc_lint: I/O error: %s" % exc, file=sys.stderr)
            return 2
        except UnicodeDecodeError as exc:
            print("doc_lint: %s is not UTF-8 text: %s" % (path, exc), file=sys.stderr)
            return 2
    return status


if __name__ == "__main__":
    sys.exit(main())
