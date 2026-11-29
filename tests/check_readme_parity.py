#!/usr/bin/env python3
"""Mechanical parity gate for README.md (EN) and README-ZH.md (ZH).

A unit is a paragraph, a list item, a table row, or a fenced code block.
Sections pair by position and units pair by position inside a section, so one
missing unit shows up as a run of mismatches rather than silence. Each pair is
compared on shape and on the anchors a reader could look up: inline code, link
targets, numbers stated in words or digits, acronyms, HTML tags, fenced code.

One normalization runs before the scans, silent by design. Within a pair, the
cross-links in the standard form, written exactly [other file](other file) and
outside inline code and HTML comments, are matched by count and each matched one
is cut from both sides, a space left in its place. A cross-link in any other
form stays in the text, compared and reported like any other text, and so does
a standard one left unpaired. Inline code is compared as written, full path
against full path.

What still differs and is meant to be is listed in EXCEPTIONS, one entry per
difference, each pinned to text found in exactly one EN unit and carrying its
reason. An entry that no longer removes a difference, or whose pin is gone or
sits in more than one unit, fails the gate with an "exception:" line. While the
two files differ in outline or unit count the pairing is unreliable, so the
no-longer-differs check waits for a run with matching structure; a pin that is
gone, or that sits in more than one unit, is reported whatever the structure.
Anything else that differs fails the gate too. Bold counts are reported but not
gated, because emphasis is not information.

Known limits. Section titles are compared by level and count only, never by
wording. An in-page link, one whose target starts with "#", is compared only as
an in-page link, not by anchor name. Prose wording is out of scope: this gate
compares only what a reader can look up. A mistranslation that keeps every
anchor passes it, so the wording still needs a read-back by a reader.

usage: python3 tests/check_readme_parity.py             print the report, exit 1 on any unlisted difference
       python3 tests/check_readme_parity.py --selftest  seed one known-bad change per check into a miniature
                                                        pair of READMEs, exit 1 if one goes unreported
"""
import argparse
import collections
import contextlib
import difflib
import io
import pathlib
import re
import sys
import tempfile
from typing import NamedTuple, Optional

REPO = pathlib.Path(__file__).resolve().parent.parent

FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
INLINE_CODE = r"`[^`\n]+`"
LINK = r"\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)"
DIGITS = r"\d+(?:\.\d+)*"
ACRONYM = r"\b[A-Z][a-z]+(?:[A-Z][A-Za-z0-9]*)+\b|\b[A-Z]{2,}[A-Za-z0-9]*\b"
BOLD = r"\*\*[^*\n]+\*\*"
BULLET = re.compile(r"^\s*([-*+])\s+\S")
ORDERED = re.compile(r"^\s*(\d+)[.)]\s+\S")
TABLE_ROW = re.compile(r"^\s*\|")
TAG = r"</?[A-Za-z][^>]*>"
SHELL_COMMENT = re.compile(r"\s#.*$")
CODE_OR_COMMENT = re.compile(INLINE_CODE + r"|<!--.*?-->", re.S)
EN_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}
EN_SMALL = {**EN_UNITS, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
            "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "both": 2, "twice": 2,
            "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
            "eighth": 8, "ninth": 9, "tenth": 10}
EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
EN_NUMBER_RE = re.compile(
    r"(?<![A-Za-z])(" + "|".join(EN_TENS) + r")(?:-(" + "|".join(EN_UNITS) + r"))?(?![A-Za-z])"
    r"|(?<![A-Za-z])(" + "|".join(EN_SMALL) + r")(?![A-Za-z])", re.I)
ZH_NUMBER = re.compile(r"[一二兩三四五六七八九十]+")
# Fixed compounds whose numeral is not a count in either language.
ZH_STOPWORDS = ["一般", "一起", "一樣", "一下", "統一", "唯一", "一致", "一旦", "一併", "一同", "另一",
                "第一", "之一", "一律", "一切", "十分", "單一", "進一步", "第三方", "雙軸", "兩軸", "兩者", "二者"]
EN_STOPWORDS = ["third-party", "dual-axis", "two-axis"]
ZH_DIGIT = {"一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


class Diff(NamedTuple):
    """A difference between one paired EN and ZH unit: for the counted checks, each side's whole
    count of that anchor; for shape and code, the text alone with both Counters None."""
    label: str
    en: Optional[collections.Counter]
    zh: Optional[collections.Counter]
    text: str


def difference(label, left, right):
    return f"{label}: EN {dict(sorted(left.items()))} | ZH {dict(sorted(right.items()))}"


def counted(label, en, zh):
    return Diff(label, en, zh, difference(label, en, zh))


class Listed(NamedTuple):
    pin: str
    label: str
    en_more: collections.Counter
    zh_more: collections.Counter
    reason: str


# The differences the two files are meant to have.
EXCEPTIONS = [
    Listed("Stable IDs for every behavior", "acronym", collections.Counter({"id": 1}), collections.Counter(),
           'README.md says "IDs" twice in this unit; README-ZH.md renders the second, "PREFIX-001 IDs", '
           "as the verb 編號"),
    Listed("Nine workflow skills joined the existing 36", "inline-code",
           collections.Counter({"`adapters/claude-code/plugins/pstack/docs/new-skills.md`": 1,
                                "`new-skills-zh.md`": 1}),
           collections.Counter({"`adapters/claude-code/plugins/pstack/docs/new-skills-zh.md`": 1,
                                "`new-skills.md`": 1}),
           "Each file gives the full path of its own language's doc and the bare name of the other; "
           "both files spell both link targets in full"),
]


def unit_text(unit):
    return "\n".join(line for _, line in unit["lines"])


def listed(diff, en_text, pin_lines):
    """The EXCEPTIONS entry that lists this counted difference in this EN unit, or None. pin_lines
    holds, per entry, the first lines of the EN units that carry its pin; a pin that is not in
    exactly one unit lists nothing."""
    if diff.en is None:
        return None
    for number, entry in enumerate(EXCEPTIONS):
        if len(pin_lines[number]) == 1 and entry.pin in en_text and entry.label == diff.label \
                and diff.en - diff.zh == entry.en_more and diff.zh - diff.en == entry.zh_more:
            return number
    return None


def exception_issue(entry, pin_lines, spot, listed_lines, aligned, en_name):
    """The Issue an EXCEPTIONS entry raises, or None while it holds. spot is the section and the first
    lines of the paired EN and ZH units that carry its pin, all None until the pin's unit is paired."""
    what = f'"{entry.pin}" {difference(entry.label, entry.en_more, entry.zh_more)}'
    if not pin_lines:
        return Issue(None, None, None,
                     f"exception: {what}: {en_name} no longer carries that text; delete the entry", None)
    if len(pin_lines) > 1:
        lines = ", ".join(str(line) for line in pin_lines)
        return Issue(None, None, None, f"exception: {what}: that text is in {len(pin_lines)} units of {en_name} "
                                        f"(lines {lines}); use text found in one unit", None)
    if not listed_lines and aligned:
        # Where the two files differ in outline or unit count, this unit sits beside the wrong ZH
        # unit, so an empty listing says nothing about the entry. That difference already fails
        # the gate.
        return Issue(*spot, f"exception: {what}: no longer has that difference; delete the entry", None)
    return None


# (label, ZH wordings, EN words that name the same term)
TERMS = [
    ("checker", ["檢查器", "檢查工具", "檢查程式", r"(?<![A-Za-z_./-])checker(?![A-Za-z_])"],
     r"(?<![A-Za-z_./-])checkers?(?![A-Za-z_])"),
    ("template", ["模板", "範本", "樣板", r"(?<![A-Za-z_./-])templates?(?![A-Za-z_])"],
     r"(?<![A-Za-z_./-])templates?(?![A-Za-z_])"),
    ("doctrine", ["教義", "學說", "信條", r"(?<![A-Za-z_./-])doctrine(?![A-Za-z_])"],
     r"(?<![A-Za-z_./-])doctrine(?![A-Za-z_])"),
    ("gate", ["閘門", "門檻", "關卡", "閘", r"(?<![A-Za-z_./-])gates?(?![A-Za-z_])"],
     r"(?<![A-Za-z_./-])gates?(?![A-Za-z_])"),
    ("canon", ["正典", "規範", r"(?<![A-Za-z_./-])canon(?:ical)?(?![A-Za-z_])"],
     r"(?<![A-Za-z_./-])canon(?:ical)?(?![A-Za-z_])"),
    ("dual-axis review", ["雙軸", "兩軸"], r"dual[- ]axis|two[- ]axis"),
    ("state contract", ["狀態面契約", "狀態契約"], r"state contract"),
]


def zh_value(token):
    if "十" in token:
        left, _, right = token.partition("十")
        return (ZH_DIGIT.get(left, 1) if left else 1) * 10 + (ZH_DIGIT.get(right, 0) if right else 0)
    return ZH_DIGIT[token[-1]]


def en_numbers(text):
    """Counts an English sentence states in digits or words. A lone "one" reads as "a" in Chinese, so it is dropped."""
    for word in EN_STOPWORDS:
        text = re.sub(word, " ", text, flags=re.I)
    out = re.findall(DIGITS, text)
    for match in EN_NUMBER_RE.finditer(text):
        if match.group(1):
            value = EN_TENS[match.group(1).lower()] + (EN_UNITS[match.group(2).lower()] if match.group(2) else 0)
        else:
            value = EN_SMALL[match.group(3).lower()]
        if value != 1:
            out.append(str(value))
    return sorted(out)


def zh_numbers(text):
    for word in ZH_STOPWORDS:
        text = text.replace(word, " ")
    counts = [str(zh_value(match)) for match in ZH_NUMBER.findall(text)]
    return sorted(re.findall(DIGITS, text) + [value for value in counts if value != "1"])


def split_cells(line):
    return [cell for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def parse(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    sections = [{"title": "(preamble)", "level": 0, "start": 1, "units": []}]
    state = {"unit": None, "in_fence": False}

    def close():
        unit = state["unit"]
        if unit and unit["lines"]:
            sections[-1]["units"].append(unit)
        state["unit"] = None

    def open_(kind, **extra):
        close()
        state["unit"] = {"kind": kind, "lines": [], "marker": None, "cells": None, **extra}

    for number, line in enumerate(lines, 1):
        if state["in_fence"]:
            state["unit"]["lines"].append((number, line))
            if FENCE.match(line):
                state["in_fence"] = False
                close()
            continue
        heading = HEADING.match(line)
        item = BULLET.match(line) or ORDERED.match(line)
        if heading:
            close()
            sections.append({"title": heading.group(2), "level": len(heading.group(1)), "start": number, "units": []})
            continue
        if FENCE.match(line):
            open_("code")
            state["in_fence"] = True
        elif not line.strip():
            close()
            continue
        elif item:
            open_("item", marker=item.group(1))
        elif TABLE_ROW.match(line):
            open_("row", cells=len(split_cells(line)))
        else:
            unit = state["unit"]
            same_unit = unit and (
                (unit["kind"] == "item" and line[:1].isspace())
                or (unit["kind"] == "para" and not line[:1].isspace()))
            if not same_unit:
                open_("para")
        state["unit"]["lines"].append((number, line))
    close()
    return lines, sections


def shape(unit):
    return unit["kind"], unit["marker"], unit["cells"]


def code_text(unit):
    return [SHELL_COMMENT.sub("", line).rstrip() for _, line in unit["lines"][1:-1]]


def prose(unit, strip_code):
    pairs = [(number, line) for number, line in unit["lines"] if not FENCE.match(line)]
    return without_code(pairs) if strip_code else pairs


def without_code(pairs):
    return [(number, re.sub(INLINE_CODE, " ", line)) for number, line in pairs]


def joined(pairs):
    return " ".join(text for _, text in pairs)


def count(text, pattern, group=0, norm=None):
    found = collections.Counter()
    for match in re.finditer(pattern, text):
        value = match.group(group)
        found[norm(value) if norm else value] += 1
    return found


def masked(text):
    """The text with inline code and HTML comments blanked, so that a cross-link is looked for
    only where a reader can follow one. Its length must not change: a span found in the masked
    text is cut from the original."""
    return CODE_OR_COMMENT.sub(lambda match: " " * len(match.group(0)), text)


def cross_links(pairs, target):
    """The standard cross-links in these lines, each as (start, end) in the joined text. Standard
    means written exactly [target](target): any other form, another text, a title, a prefix, a line
    break, is not a cross-link here and stays in the text to be compared like any other text. The
    search runs on the masked text, so one inside inline code or a comment is not found."""
    text = joined(pairs)
    return [match.span() for match in re.finditer(re.escape(f"[{target}]({target})"), masked(text))]


def without_spans(pairs, spans):
    """The pairs with each (start, end) of their joined text replaced by one space, line numbers
    kept. A space and not nothing: nothing would glue the neighbours on each side into one token,
    a 1 and a 2 into 12, wherever only one file has neighbours there."""
    cut, offset = [], 0
    for number, line in pairs:
        pieces, cursor = [], 0
        for start, end in spans:
            start, end = max(start - offset, 0), min(end - offset, len(line))
            if start < end:
                pieces.append(line[cursor:start] + " ")
                cursor = end
        cut.append((number, "".join(pieces) + line[cursor:]))
        offset += len(line) + 1
    return cut


def uncrossed(en_lines, zh_lines, en_name, zh_name):
    """A link left unpaired stays in the text and is reported like any other, so it cannot pass by accident.
    Each side gives up only as many links as the other side has, so an extra one on either side stays."""
    en_links, zh_links = cross_links(en_lines, zh_name), cross_links(zh_lines, en_name)
    paired = min(len(en_links), len(zh_links))
    return without_spans(en_lines, en_links[:paired]), without_spans(zh_lines, zh_links[:paired])


def unit_differences(en, zh, en_name, zh_name):
    """The differences between one paired EN and ZH unit: those that gate, then the emphasis ones."""
    gated, emphasis = [], []
    if shape(en) != shape(zh):
        gated.append(Diff("shape", None, None, f"shape: EN {shape(en)} | ZH {shape(zh)}"))
    en_code, zh_code = code_text(en), code_text(zh)
    if en["kind"] == "code" and zh["kind"] == "code" and en_code != zh_code:
        gated.append(Diff("code", None, None, "code:"))
        gated.extend(Diff("code", None, None, "  " + line)
                     for line in difflib.unified_diff(en_code, zh_code, "EN", "ZH", lineterm="", n=0))
    en_prose, zh_prose = prose(en, False), prose(zh, False)
    # Lines join before matching so a link whose text wraps over two lines is still one link.
    en_pairs, zh_pairs = uncrossed(en_prose, zh_prose, en_name, zh_name)
    en_raw, zh_raw = joined(en_pairs), joined(zh_pairs)
    en_text, zh_text = joined(without_code(en_pairs)), joined(without_code(zh_pairs))
    en_inline, zh_inline = count(en_raw, INLINE_CODE), count(zh_raw, INLINE_CODE)
    if en_inline != zh_inline:
        gated.append(counted("inline-code", en_inline, zh_inline))
    checks = (
        ("link", LINK, en_raw, zh_raw, 1, lambda target: "#" if target.startswith("#") else target),
        ("acronym", ACRONYM, en_text, zh_text, 0, lambda token: token.rstrip("s").lower()),
        ("tag", TAG, en_raw, zh_raw, 0, None),
    )
    for label, pattern, left_text, right_text, group, norm in checks:
        left, right = count(left_text, pattern, group, norm), count(right_text, pattern, group, norm)
        if left != right:
            gated.append(counted(label, left, right))
    left, right = collections.Counter(en_numbers(en_text)), collections.Counter(zh_numbers(zh_text))
    if left != right:
        gated.append(counted("number-words", left, right))
    left, right = sum(count(en_raw, BOLD).values()), sum(count(zh_raw, BOLD).values())
    if left != right:
        emphasis.append(f"bold: EN x{left} | ZH x{right}")
    return gated, emphasis


class Issue(NamedTuple):
    """A report line and where it sits: the section index and the first lines of the paired EN
    and ZH units, all three None for a document-level problem. number is the EXCEPTIONS entry
    that lists it, else None."""
    section: Optional[int]
    en_line: Optional[int]
    zh_line: Optional[int]
    text: str
    number: Optional[int]


class Report(NamedTuple):
    sizes: tuple
    outline: list
    issues: list
    emphasis: list
    term_rows: dict


def report(root):
    """Raises when an input file is missing."""
    root = pathlib.Path(root)
    en_path, zh_path = root / "README.md", root / "README-ZH.md"
    en_lines, en_sections = parse(en_path)
    zh_lines, zh_sections = parse(zh_path)
    issues = []
    if [s["level"] for s in en_sections] != [s["level"] for s in zh_sections]:
        issues.append(Issue(None, None, None, "outline: heading level sequence differs", None))
    if len(en_sections) != len(zh_sections):
        issues.append(Issue(None, None, None,
                            f"outline: section count EN {len(en_sections)} | ZH {len(zh_sections)}", None))
    emphasis, term_rows = [], collections.defaultdict(list)
    pin_lines = [[unit["lines"][0][0] for section in en_sections for unit in section["units"] if entry.pin in unit_text(unit)]
                 for entry in EXCEPTIONS]
    # Where each pin's unit was paired: its section and the first lines of the EN and ZH units.
    pin_spots = [(None, None, None)] * len(EXCEPTIONS)
    listed_lines = [[] for _ in EXCEPTIONS]
    for index in range(min(len(en_sections), len(zh_sections))):
        en_units, zh_units = en_sections[index]["units"], zh_sections[index]["units"]
        en_start = en_units[0]["lines"][0][0] if en_units else en_sections[index]["start"]
        zh_start = zh_units[0]["lines"][0][0] if zh_units else zh_sections[index]["start"]
        if len(en_units) != len(zh_units):
            issues.append(Issue(index, en_start, zh_start,
                                f"unit count: EN {len(en_units)} | ZH {len(zh_units)}", None))
        for en, zh in zip(en_units, zh_units):
            en_line, zh_line = en["lines"][0][0], zh["lines"][0][0]
            en_text = unit_text(en)
            for number, entry in enumerate(EXCEPTIONS):
                if entry.pin in en_text:
                    pin_spots[number] = (index, en_line, zh_line)
            gated, bold = unit_differences(en, zh, en_path.name, zh_path.name)
            for diff in gated:
                number = listed(diff, en_text, pin_lines)
                if number is not None:
                    listed_lines[number].append(en_line)
                issues.append(Issue(index, en_line, zh_line, diff.text, number))
            emphasis.extend((index, en_line, zh_line, line) for line in bold)
            en_text = joined(prose(en, True))
            en_found = {label: tuple(sorted({m.lower() for m in re.findall(en_words, en_text, re.I)}))
                        for label, _, en_words in TERMS}
            for number, text in prose(zh, True):
                for label, wordings, _ in TERMS:
                    for wording in wordings:
                        for match in re.finditer(wording, text, re.I):
                            term_rows[(label, match.group(0), en_found[label])].append(number)
    # Pairing is off wherever the two files differ in outline or unit count.
    aligned = not any(issue.text.startswith(("outline:", "unit count:")) for issue in issues)
    for number, (entry, lines, used_lines) in enumerate(zip(EXCEPTIONS, pin_lines, listed_lines)):
        issue = exception_issue(entry, lines, pin_spots[number], used_lines, aligned, en_path.name)
        if issue:
            issues.append(issue)
    outline = []
    for index in range(max(len(en_sections), len(zh_sections))):
        en = en_sections[index] if index < len(en_sections) else None
        zh = zh_sections[index] if index < len(zh_sections) else None
        left = f"L{en['start']} {'#' * en['level']} {en['title']} ({len(en['units'])}u)" if en else "--"
        right = f"L{zh['start']} {zh['title']} ({len(zh['units'])}u)" if zh else "--"
        outline.append((index, left, right))
    sizes = (len(en_lines), len(en_sections), len(zh_lines), len(zh_sections))
    return Report(sizes, outline, issues, emphasis, term_rows)


# A miniature pair of READMEs that reports nothing as it stands and holds every seed in SEEDS: the
# difference each EXCEPTIONS entry pins, a cross-link in the standard form on each side, and one of
# each anchor the checks count, an HTML tag included. Each cross-link sits tight between the same
# two anchors in both files, in opposite order: a cut off by one, on one side or on both at once,
# eats a different anchor from each file, and the control reports it.
HEAD_EN = ("# Selftest head\n\n"
           "Intro with `code`, a [link](docs/a.md), Forty-five things, **bold** text,<br>ID and one.\n"
           "A four-role kit of third-party code with a [wrapped\nlink](docs/w.md) and `s7`[README-ZH.md]"
           "(README-ZH.md)`e8`.\n\n")
LIST_EN = ("## Selftest list\n\n"
           "- Alpha item two\n- Beta item three\n\n```sh\necho hello   # comment\n```\n\n")
STABLE_EN = ("## Selftest stable\n\n"
             "Stable IDs for every behavior: the notes all cite them. The ID\n"
             "`PREFIX-001` names the first. Also API and MR.\n\n")
RESYNC_EN = ("## Selftest resync\n\n"
             "Nine workflow skills joined the existing 36. The rules are in\n"
             "[`adapters/claude-code/plugins/pstack/docs/new-skills.md`]"
             "(adapters/claude-code/plugins/pstack/docs/new-skills.md)\n"
             "(Traditional Chinese:\n"
             "[`new-skills-zh.md`](adapters/claude-code/plugins/pstack/docs/new-skills-zh.md)).\n"
             "Upstream commit `9e278fe4d4ecd8bfe98b1b79bf4be662efb338cc`.\n")
HEAD_ZH = ("# Selftest head\n\n"
           "Intro with `code`, a [link](docs/a.md), 45 個東西、**bold** text,<br>ID and one。\n"
           "四角色 kit、第三方程式碼，與一個[換行的\n連結](docs/w.md) 和 `e8`[README.md](README.md)`s7`。\n\n")
LIST_ZH = ("## Selftest list\n\n"
           "- Alpha item 二\n- Beta item 三\n\n```sh\necho hello   # comment\n```\n\n")
STABLE_ZH = ("## Selftest stable\n\n"
             "穩定 ID：每個行為的 `PREFIX-001` 編號，notes 全都引用。也有 API 和 MR。\n\n")
RESYNC_ZH = ("## Selftest resync\n\n"
             "九個工作流 skill 加進原本的 36 個。規則寫在\n"
             "[`adapters/claude-code/plugins/pstack/docs/new-skills-zh.md`]"
             "(adapters/claude-code/plugins/pstack/docs/new-skills-zh.md)\n"
             "（Traditional Chinese：\n"
             "[`new-skills.md`](adapters/claude-code/plugins/pstack/docs/new-skills.md)）。\n"
             "上游 commit `9e278fe4d4ecd8bfe98b1b79bf4be662efb338cc`。\n")
MINIATURE = {"EN": HEAD_EN + LIST_EN + STABLE_EN + RESYNC_EN,
             "ZH": HEAD_ZH + LIST_ZH + STABLE_ZH + RESYNC_ZH}


UNLISTED, EMPHASIS = "unlisted", "emphasis"


class Expect(NamedTuple):
    """What a seeded run must report: a line of this kind (UNLISTED or EMPHASIS) that starts with
    this prefix and holds this text, and no line of that kind may start with absent. placed asks
    that the line sit under a location, a section number, the way main() prints a header above
    it. A None prefix means nothing of that kind may be reported, whatever the rest says."""
    kind: str
    prefix: Optional[str]
    holds: str = ""
    absent: str = ""
    placed: bool = False


SILENT = Expect(UNLISTED, None)


class Seed(NamedTuple):
    """One known-bad change: on side "EN" or "ZH", old, which the miniature must hold exactly
    once, becomes new. also is a second change, (side, old, new), that lands with it."""
    name: str
    side: str
    old: str
    new: str
    expected: Expect
    also: Optional[tuple] = ()


SEEDS = [
    Seed("inline-code", "EN", "`code`", "`kode`", Expect(UNLISTED, "inline-code:")),
    Seed("link-target", "EN", "(docs/a.md)", "(docs/b.md)", Expect(UNLISTED, "link:")),
    Seed("wrapped-link-target", "EN", "(docs/w.md)", "(docs/x.md)", Expect(UNLISTED, "link:")),
    Seed("digits", "ZH", "45 個東西", "46 個東西", Expect(UNLISTED, "number-words:")),
    Seed("number-word-en", "EN", "item two", "item five", Expect(UNLISTED, "number-words:")),
    Seed("number-word-zh", "ZH", "item 二", "item 三", Expect(UNLISTED, "number-words:")),
    Seed("number-word-compound", "EN", "Forty-five", "Fifty-five", Expect(UNLISTED, "number-words:")),
    Seed("bold", "EN", "**bold**", "bold", Expect(EMPHASIS, "bold:")),
    Seed("code", "EN", "echo hello", "echo help", Expect(UNLISTED, "code:")),
    Seed("acronym", "EN", "ID and", "API and", Expect(UNLISTED, "acronym:")),
    Seed("marker", "EN", "- Alpha item", "1. Alpha item", Expect(UNLISTED, "shape:")),
    Seed("unit-removed", "EN", "- Alpha item two\n", "", Expect(UNLISTED, "unit count:")),
    Seed("heading-level", "EN", "## Selftest stable", "### Selftest stable",
         Expect(UNLISTED, "outline: heading level sequence differs")),
    Seed("section-removed", "EN", RESYNC_EN, "", Expect(UNLISTED, "outline: section count")),
    Seed("comment-translated", "EN", "# comment", "# 註解", SILENT),
    Seed("anchor-wording", "EN", "[link](docs/a.md)", "[a link, worded its own way](docs/a.md)", SILENT),
    Seed("cross-link-target", "EN", "(README-ZH.md)", "(docs/other.md)", Expect(UNLISTED, "link:")),
    Seed("cross-link-in-code", "EN", "[README-ZH.md](README-ZH.md)",
         "`[README-ZH.md](README-ZH.md)`", Expect(UNLISTED, "inline-code:")),
    Seed("cross-link-in-comment", "EN", "[README-ZH.md](README-ZH.md)",
         "<!-- [README-ZH.md](README-ZH.md) -->", Expect(UNLISTED, "link:")),
    Seed("cross-link-extra", "EN", "](README-ZH.md)`e8`",
         "](README-ZH.md) and again [README-ZH.md](README-ZH.md)`e8`", Expect(UNLISTED, "link:")),
    Seed("cross-link-text-code", "EN", "[README-ZH.md](README-ZH.md)", "[README-ZH.md `v9` <b>x</b>](README-ZH.md)",
         Expect(UNLISTED, "link:")),
    Seed("cross-link-text-digits", "ZH", "[README.md](README.md)", "[README.md（2026-11-30 更新，3 處修正）](README.md)",
         Expect(UNLISTED, "link:")),
    Seed("cross-link-extra-zh", "ZH", "[README.md](README.md)`s7`",
         "[README.md](README.md) and again [README.md](README.md)`s7`", Expect(UNLISTED, "link:")),
    Seed("cross-link-text-no-file-name", "EN", "[README-ZH.md](README-ZH.md)", "[see `v2`](README-ZH.md)",
         Expect(UNLISTED, "link:")),
    Seed("cross-link-text-name-in-code", "EN", "[README-ZH.md](README-ZH.md)",
         "[`README-ZH.md`](README-ZH.md)", Expect(UNLISTED, "link:")),
    Seed("cross-link-text-renamed", "ZH", "[README.md](README.md)", "[zebra.md](README.md)", Expect(UNLISTED, "link:")),
    Seed("cross-link-text-erased", "ZH", "[README.md](README.md)", "[.md](README.md)", Expect(UNLISTED, "link:")),
    Seed("cross-link-title", "EN", "[README-ZH.md](README-ZH.md)", '[README-ZH.md](README-ZH.md "繁中版")',
         Expect(UNLISTED, "link:")),
    Seed("cross-link-wrapped", "EN", "[README-ZH.md](README-ZH.md)", "[README-ZH.md\nversion](README-ZH.md)",
         Expect(UNLISTED, "link:")),
    Seed("cross-link-leaves-a-space", "EN", "`s7`[README-ZH.md](README-ZH.md)`e8`", "1[README-ZH.md](README-ZH.md)2",
         SILENT, ("ZH", "`e8`[README.md](README.md)`s7`", "1 [README.md](README.md)2")),
    Seed("exception-pin-twice", "EN", "Beta item three", "Beta item three, Stable IDs for every behavior",
         Expect(UNLISTED, "exception:", "2 units")),
    Seed("exception-unused", "ZH", "`PREFIX-001` 編號", "`PREFIX-001` ID", Expect(UNLISTED, "exception:", placed=True)),
    Seed("exception-count", "EN", "cite them. The ID", "cite them by ID. The ID", Expect(UNLISTED, "acronym:")),
    Seed("exception-pin-removed", "EN", "Stable IDs for every behavior", "Stable names for every behavior",
         Expect(UNLISTED, "exception:", "no longer carries")),
    Seed("exception-same-difference", "EN", "ID and one", "ID, ID and one", Expect(UNLISTED, "acronym:")),
    Seed("bare-file-name", "ZH", "[`new-skills.md`]", "[`other-skills.md`]", Expect(UNLISTED, "inline-code:")),
    Seed("full-path-directory", "EN", "[`adapters/claude-code/plugins/pstack/docs/new-skills.md`]",
         "[`docs/new-skills.md`]", Expect(UNLISTED, "inline-code:")),
    Seed("tag", "EN", "Forty-five things", "Forty-five <br> things", Expect(UNLISTED, "tag:")),
    Seed("section-shifted", "EN", "## Selftest stable\n\n", "## Selftest added\n\nA unit.\n\n## Selftest stable\n\n",
         Expect(UNLISTED, "outline: section count", absent="exception:")),
]


def selftest():
    fails, passed = [], 0

    def ok(name, cond, detail):
        nonlocal passed
        if cond:
            passed += 1
        else:
            fails.append(f"{name} -- {detail}")

    with tempfile.TemporaryDirectory() as folder:
        root = pathlib.Path(folder)

        def run(name, texts, expected):
            (root / "README.md").write_text(texts["EN"], encoding="utf-8")
            (root / "README-ZH.md").write_text(texts["ZH"], encoding="utf-8")
            found = report(root)
            if expected.kind == EMPHASIS:
                lines = [(text, None) for _, _, _, text in found.emphasis]
            else:
                lines = [(issue.text, issue.section) for issue in found.issues if issue.number is None]
            reported = [text for text, _ in lines]
            if expected.prefix is None:
                hit = not reported
            else:
                hit = any(text.startswith(expected.prefix) and expected.holds in text
                          and (not expected.placed or section is not None) for text, section in lines)
                if expected.absent:
                    hit = hit and not any(text.startswith(expected.absent) for text in reported)
            ok(name, hit, "; ".join(reported) or "nothing reported")

        for seed in SEEDS:
            texts = dict(MINIATURE)
            for side, old, new in [(seed.side, seed.old, seed.new)] + ([seed.also] if seed.also else []):
                times = texts[side].count(old)
                if times != 1:
                    ok(seed.name, False, f"seed text not found; update the seed ({side} has it {times} times)")
                    break
                texts[side] = texts[side].replace(old, new, 1)
            else:
                run(seed.name, texts, seed.expected)
        run("control (no seed)", MINIATURE, SILENT)

        # main() is what CI calls, so its exit codes and the lines it prints are checked here too.
        def call(argv):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    code = main(argv, root)
                except SystemExit as exc:
                    code = exc.code
            return code, out.getvalue(), err.getvalue()

        # The control run has just written the unseeded miniature.
        code, out, _ = call([])
        last = out.rstrip("\n").split("\n")[-1] if out.strip() else ""
        ok("main-clean", code == 0 and last == "== 0 unlisted difference(s)", f"exit {code}, last line {last!r}")
        code, _, _ = call(["--bogus"])
        ok("main-bad-argument", code == 2, f"exit {code}")
        (root / "README.md").write_text(MINIATURE["EN"].replace("`code`", "`kode`", 1), encoding="utf-8")
        code, out, _ = call([])
        # Only the unlisted section counts: the listed ones print "  S" lines too.
        unlisted = out.partition("== unlisted differences\n")[2].partition("\n== ")[0]
        placed = [line for line in unlisted.splitlines() if line.startswith("  S") and "README-ZH.md:" in line]
        ok("main-difference", code == 1 and placed, f"exit {code}, placed lines {placed}")
        (root / "README-ZH.md").unlink()
        code, _, err = call([])
        ok("main-missing-file", code == 2 and len(err.splitlines()) == 1, f"exit {code}, stderr {err!r}")
        try:
            report(root)
            refused = False
        except FileNotFoundError:
            refused = True
        ok("missing-file", refused, "reported a result")
    for failure in fails:
        print("FAIL " + failure, file=sys.stderr)
    print(f"check_readme_parity selftest: {passed} of {passed + len(fails)} checks passed")
    return 1 if fails else 0


def main(argv=None, root=REPO):
    """The command-line gate: 0 when the two files agree, 1 on an unlisted difference, 2 when an
    input file is missing or the arguments do not parse. root is the directory holding the two
    files; the selftest passes a temporary one."""
    ap = argparse.ArgumentParser(description="Check that README.md and README-ZH.md carry the same anchors.")
    ap.add_argument("--selftest", action="store_true",
                    help="seed one known-bad change per check into a miniature pair, exit 1 if one goes unreported")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        found = report(root)
    except FileNotFoundError as exc:
        print(f"check_readme_parity: {exc}", file=sys.stderr)
        return 2
    print(f"== outline: README.md {found.sizes[0]} lines, {found.sizes[1]} sections | README-ZH.md {found.sizes[2]} lines, {found.sizes[3]} sections")
    for index, left, right in found.outline:
        print(f"   S{index:<2} EN {left} | ZH {right}")
    print("== unlisted differences")
    unlisted = [issue for issue in found.issues if issue.number is None]
    current = None
    for issue in unlisted:
        if issue.section is not None and (issue.section, issue.en_line, issue.zh_line) != current:
            current = (issue.section, issue.en_line, issue.zh_line)
            print(f"  S{issue.section} README.md:{issue.en_line} | README-ZH.md:{issue.zh_line}")
        print(f"    {issue.text}")
    print("== listed as legitimate")
    for issue in found.issues:
        if issue.number is not None:
            print(f"  S{issue.section} README.md:{issue.en_line} | README-ZH.md:{issue.zh_line}  {issue.text}")
            print(f"    reason: {EXCEPTIONS[issue.number].reason}")
    print("== emphasis differs (reported, not gated)")
    for section, en_line, zh_line, text in found.emphasis:
        print(f"  S{section} README.md:{en_line} | README-ZH.md:{zh_line}  {text}")
    print("== term wording in README-ZH.md, with the EN words of the paired unit")
    for (label, wording, en_found), line_numbers in sorted(found.term_rows.items()):
        print(f"  {label}: 「{wording}」 x{len(line_numbers)} L{line_numbers} <- EN {list(en_found) or 'NONE'}")
    print(f"== {len(unlisted)} unlisted difference(s)")
    return 1 if unlisted else 0


if __name__ == "__main__":
    sys.exit(main())
