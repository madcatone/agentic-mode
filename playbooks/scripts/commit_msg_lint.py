#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mechanical half of the COMMIT-MESSAGES playbook.

Every rule in COMMIT-MESSAGES.md a machine can decide lives here; the rules
that need judgment (the type's semantic adjudication, the imperative-mood
self-test, whether the diff itself shows the why) stay in the playbook prose.
Run it on a prepared commit message file (or ``-`` for stdin)::

    python3 scripts/commit_msg_lint.py <msgfile|-> [--allow-footer]

Exit status: 0 = clean, 1 = at least one violation (each printed), 2 = usage
or I/O error. ``--allow-footer`` permits ``Co-Authored-By`` / ``Signed-off-by``
footer lines -- use it only when the user explicitly asked for the author line.

``--selftest`` runs the built-in fixture cases (each rule, pass and fail) and
exits non-zero if any of them regresses. Pure standard library, Python 3.8+.
"""

from __future__ import annotations

import argparse
import re
import sys
from typing import List, Optional, Sequence, Tuple

# The 12-entry type allowlist (COMMIT-MESSAGES.md type table).
TYPES: Tuple[str, ...] = (
    "build", "chore", "ci", "docs", "feat", "fix", "ops",
    "perf", "refactor", "revert", "style", "test",
)

# A ticket: uppercase-ish prefix, at least one letter, hyphen, digits
# (e.g. PROJ-123, GH-42). Lowercase or bare numbers are not tickets.
TICKET = r"[A-Z0-9]*[A-Z][A-Z0-9]*-[0-9]+"

SUBJECT_RE = re.compile(
    r"^(?P<type>[A-Za-z]+)"
    r"(?:\((?P<scope>[^()\s]+)\))?"
    r"(?: (?P<ticket>" + TICKET + r"))?"
    r": (?P<desc>\S.*)$"
)

# A parenthesized ticket is a format error even though the subject regex
# above would parse the parens as a scope.
PAREN_TICKET_RE = re.compile(r"^[A-Za-z]+\(" + TICKET + r"\):")

FOOTER_DENY = ("co-authored-by", "signed-off-by")
FOOTER_RE = re.compile(r"^(co-authored-by|signed-off-by)\b", re.IGNORECASE)

SUBJECT_MAX = 50
BODY_MAX = 72


def lint_message(text: str, allow_footer: bool = False) -> List[str]:
    """Return one human-readable violation string per broken rule."""
    bad: List[str] = []
    lines = text.rstrip("\n").split("\n")
    if not lines or not lines[0].strip():
        return ["message is empty"]

    subject = lines[0]
    if len(subject) > SUBJECT_MAX:
        bad.append(
            "subject is %d chars (max %d, including type/ticket/scope)"
            % (len(subject), SUBJECT_MAX)
        )

    if PAREN_TICKET_RE.match(subject):
        bad.append(
            "ticket must not be parenthesized -- write it space-joined "
            "between the type and the colon ('fix PROJ-123: ...')"
        )
    m = SUBJECT_RE.match(subject)
    if not m:
        if not PAREN_TICKET_RE.match(subject):
            t = re.match(r"^[A-Za-z]+", subject)
            t = t.group(0) if t else subject.split(":", 1)[0]
            if t.lower() in TYPES and t != t.lower():
                bad.append("type must be lowercase (got '%s')" % t)
            elif t.lower() not in TYPES:
                bad.append(
                    "unknown type '%s' (allowed: %s) or subject does not "
                    "match '<type>[ <TICKET>]: <description>'"
                    % (t, ", ".join(TYPES))
                )
            else:
                bad.append(
                    "subject does not match '<type>[ <TICKET>]: <description>'"
                )
    else:
        if m.group("type") != m.group("type").lower():
            bad.append("type must be lowercase (got '%s')" % m.group("type"))
        elif m.group("type") not in TYPES:
            bad.append(
                "unknown type '%s' (allowed: %s)" % (m.group("type"), ", ".join(TYPES))
            )
        if m.group("scope") and m.group("ticket"):
            bad.append(
                "ticket and scope are mutually exclusive -- prefer the ticket"
            )
        desc = m.group("desc")
        if not desc[0:1].isupper():
            bad.append("description must start with an uppercase letter")

    if subject.endswith("."):
        bad.append("subject must not end with a period")

    body = lines[1:]
    if body and body[0].strip():
        bad.append("body must be separated from the subject by one blank line")
    for i, line in enumerate(body, start=2):
        if len(line) > BODY_MAX:
            bad.append("line %d is %d chars (body max %d)" % (i, len(line), BODY_MAX))
        if not allow_footer and FOOTER_RE.match(line.lstrip()):
            bad.append(
                "footer '%s' is not allowed without --allow-footer "
                "(add author lines only when the user explicitly asks)"
                % FOOTER_RE.match(line.lstrip()).group(1)
            )
    return bad


# --------------------------------------------------------------------------
# Selftest: one fixture per rule, pass and fail.
# --------------------------------------------------------------------------
GOOD_MIN = "docs: Fix stale link in README"
GOOD_TICKET = (
    "fix PROJ-123: Prevent crash on missing config\n"
    "\n"
    "The loader assumed config.json always exists and dereferenced the\n"
    "parse result unconditionally. Return defaults instead so first-run\n"
    "users are not forced to create the file manually.\n"
)
GOOD_SCOPE = "feat(parser): Add rule for nested anchors"
GOOD_FOOTER_OK = (
    "docs: Update install guide\n"
    "\n"
    "Co-Authored-by: Some One <some.one@example.invalid>\n"
)

FIXTURES: List[Tuple[str, str, bool, bool, Optional[str]]] = [
    # (name, message, expect_clean, allow_footer, violation-substring or None)
    ("good-minimal", GOOD_MIN, True, False, None),
    ("good-ticket-body", GOOD_TICKET, True, False, None),
    ("good-scope", GOOD_SCOPE, True, False, None),
    ("good-footer-allowed", GOOD_FOOTER_OK, True, True, None),
    ("bad-no-type", "fixed the bug\n", False, False, "unknown type"),
    ("bad-unknown-type", "deploy: Ship the thing\n", False, False, "unknown type"),
    ("bad-type-uppercase", "Feat: Add export\n", False, False, "lowercase"),
    ("bad-format-no-colon-space", "fix:Prevent crash\n", False, False, "does not match"),
    ("bad-paren-ticket", "feat(PROJ-1): Add export\n", False, False, "parenthesized"),
    ("bad-ticket-and-scope", "feat(auth) PROJ-1: Add export\n", False, False, "mutually exclusive"),
    ("bad-ticket-lowercase", "fix proj-1: Crash\n", False, False, "does not match"),
    ("bad-subject-long", "fix: " + "A" * 60 + "\n", False, False, "max 50"),
    ("bad-desc-lowercase", "fix: prevent crash\n", False, False, "uppercase"),
    ("bad-desc-not-capitalized", "fix: 1 crash fixed\n", False, False, "uppercase"),
    ("bad-trailing-period", "fix: Prevent crash.\n", False, False, "period"),
    ("bad-body-no-blank-line", GOOD_MIN + "\nExtra line right away\n", False, False, "blank line"),
    ("bad-body-line-long", GOOD_MIN + "\n\n" + "B" * 73 + "\n", False, False, "body max 72"),
    ("bad-footer-deny", GOOD_FOOTER_OK, False, False, "--allow-footer"),
    ("bad-signed-off-by", "docs: Update guide\n\nSigned-off-by: X <x@example.invalid>\n",
     False, False, "Signed-off"),
    ("bad-empty", "\n", False, False, "empty"),
]


def selftest() -> int:
    failures = 0
    for name, msg, expect_clean, allow_footer, substr in FIXTURES:
        got = lint_message(msg, allow_footer=allow_footer)
        ok = (not got) if expect_clean else bool(got)
        if ok and substr is not None:
            ok = any(substr in v for v in got)
        if ok:
            print("ok   %s" % name)
        else:
            failures += 1
            print("FAIL %s: got %r (expected %s)"
                  % (name, got, "clean" if expect_clean else "a violation with '%s'" % substr))
    # hash-free sanity: every allowed type passes the format with a ticket.
    for t in TYPES:
        got = lint_message("%s PROJ-1: Do the thing\n" % t)
        if got:
            failures += 1
            print("FAIL type-sweep-%s: %r" % (t, got))
        else:
            print("ok   type-sweep-%s" % t)
    total = len(FIXTURES) + len(TYPES)
    print("----\nselftest: %d passed, %d failed (total %d)" % (total - failures, failures, total))
    return 1 if failures else 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="COMMIT-MESSAGES mechanical gate")
    ap.add_argument("file", nargs="?", help="commit message file, or - for stdin")
    ap.add_argument("--allow-footer", action="store_true",
                    help="permit Co-Authored-By / Signed-off-by footer lines")
    ap.add_argument("--selftest", action="store_true", help="run the fixture cases")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.file:
        ap.error("a message file (or -) is required unless --selftest")
    try:
        if args.file == "-":
            text = sys.stdin.read()
        else:
            with open(args.file, "r", encoding="utf-8") as fh:
                text = fh.read()
    except OSError as exc:
        print("commit-msg: cannot read %s: %s" % (args.file, exc), file=sys.stderr)
        return 2
    bad = lint_message(text, allow_footer=args.allow_footer)
    for v in bad:
        print("commit-msg: %s" % v)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
