#!/usr/bin/env python3
"""Check that a goals ledger's measures are runnable and produce readings.

Usage:
    goals_check.py <goals.md>
    goals_check.py --selftest

Ledger format (owned by the project-goals skill, ../SKILL.md): each goal is
a `###` section carrying the three field lines (Predicate, Reading,
Limiter) and exactly one labeled shell fence (```shell / ```sh / ```bash)
whose content is the measure. The script runs every measure from the
caller's cwd and fails on a goal whose measure exits nonzero or prints
nothing. It never judges the number; the judgment stays with the reader.
"""

from __future__ import annotations

import os
import re
import tempfile
import subprocess
import sys
from pathlib import Path

FIELDS = ("Predicate:", "Reading:", "Limiter:")


def split_goals(text):
    """Split a ledger into (heading, body) per `###` section.

    Line-based and fence-aware: a heading (`#` to `###`) ends the current
    goal only when it sits outside a fenced block, so a `#` shell comment
    inside a measure fence cannot split a goal, and a trailing prose
    section never joins the last goal's body.
    """
    goals = []
    heading = None
    body = []
    in_fence = False
    for line in text.splitlines():
        m = re.match(r"^(#{1,3}) (.+)$", line) if not in_fence else None
        if m:
            if heading is not None:
                goals.append((heading, "\n".join(body)))
                heading = None
            if len(m.group(1)) == 3:
                heading = m.group(2).strip()
                body = []
            continue
        if re.match(r"^```", line):
            in_fence = not in_fence
        if heading is not None:
            body.append(line)
    if heading is not None:
        goals.append((heading, "\n".join(body)))
    return goals


def measure_command(body):
    """Return (cmd, err): the one labeled shell fence in a goal body.

    Unlabeled fences carry no measure, so quoting multi-line measure
    output in a bare fence cannot be mistaken for a second measure.
    """
    blocks = [b for b in re.findall(r"(?ms)```(?:shell|sh|bash)\n(.*?)```", body) if b.strip()]
    if len(blocks) == 1:
        return blocks[0].strip(), None
    if not blocks:
        return None, "no labeled shell fence (```shell) with the measure"
    return None, f"{len(blocks)} measure blocks, want exactly 1"


def run_measure(cmd, cwd):
    """Run one measure with sh; return (ok, first_output_line, detail)."""
    try:
        proc = subprocess.run(["sh", "-c", cmd], cwd=cwd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return False, "", "timed out after 600s"
    except OSError as exc:
        return False, "", f"cannot spawn: {exc}"
    out = (proc.stdout or "").strip()
    if proc.returncode != 0:
        return False, "", f"exit {proc.returncode}: {(proc.stderr or '').strip()[:200]}"
    if not out:
        return False, "", "measure printed nothing"
    lines = out.splitlines()
    return True, lines[0], ""


def check_ledger(path, cwd):
    """Check every goal; return list of (heading, ok, first_line, detail)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        print(f"cannot read {path}: {exc}", file=sys.stderr)
        return None
    goals = split_goals(text)
    if not goals:
        print(f"no ### goal sections found in {path}", file=sys.stderr)
        return None
    results = []
    for heading, body in goals:
        missing = [f for f in FIELDS if f not in body]
        if missing:
            results.append((heading, False, "", f"missing field line(s): {', '.join(f[:-1] for f in missing)}"))
            continue
        cmd, err = measure_command(body)
        if cmd is None:
            results.append((heading, False, "", err))
            continue
        ok, first, detail = run_measure(cmd, cwd)
        results.append((heading, ok, first, detail))
    return results


def main(argv):
    if "--selftest" in argv:
        return selftest()
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    results = check_ledger(argv[1], os.getcwd())
    if results is None:
        return 2
    failed = 0
    for heading, ok, first, detail in results:
        if ok:
            print(f"OK  {heading}: {first}")
        else:
            print(f"FAIL  {heading}: {detail}")
            failed += 1
    return 1 if failed else 0


def selftest():
    """Prove parse, pass and fail classification on temp fixtures."""
    with tempfile.TemporaryDirectory() as tmp:
        fixture = os.path.join(tmp, "goals.md")
        good = (
            "### Alpha\n\n"
            "Predicate: exits clean.\n\n"
            "```shell\n"
            "printf 'reading 42\\n'\n"
            "```\n\n"
            "Reading: 2026-12-30 reading 42.\n\n"
            "Limiter: none known.\n"
        )
        bad_no_block = (
            "### Beta\n\nPredicate: whatever.\n\nReading: none.\n\nLimiter: none.\n"
        )
        bad_fails = (
            "### Gamma\n\nPredicate: p.\n\n```shell\nexit 3\n```\n\nReading: r.\n\nLimiter: l.\n"
        )
        bad_empty = (
            "### Delta\n\nPredicate: p.\n\n```shell\ntrue\n```\n\nReading: r.\n\nLimiter: l.\n"
        )
        two_blocks = (
            "### Epsilon\n\nPredicate: p.\n\n```shell\necho a\n```\n\n```shell\necho b\n```\n\nReading: r.\n\nLimiter: l.\n"
        )
        bare_fence = (
            "### Zeta\n\nPredicate: p.\n\n"
            "```\necho raw\n```\n\n"
            "```shell\nprintf 'reading 7\\n'\n```\n\nReading: r.\n\nLimiter: l.\n"
        )
        trailing_section = (
            "### Theta\n\nPredicate: p.\n\n```shell\nprintf 'reading 9\\n'\n```\n\nReading: r.\n\nLimiter: l.\n\n"
            "## Notes\n\nTrailing prose with a labeled fence:\n\n```shell\necho stray\n```\n"
        )
        shell_comment = (
            "### Kappa\n\nPredicate: p.\n\n```shell\n# a comment\nprintf 'reading 13\\n'\n```\n\nReading: r.\n\nLimiter: l.\n"
        )
        missing_field = (
            "### Iota\n\nPredicate: p.\n\n```shell\nprintf 'reading 11\\n'\n```\n\nLimiter: l.\n"
        )
        with open(fixture, "w", encoding="utf-8") as fh:
            fh.write(good + bad_no_block + bad_fails + bad_empty + two_blocks + bare_fence + trailing_section + shell_comment + missing_field)
        results = check_ledger(fixture, tmp)
        assert results is not None
        got = {h: ok for h, ok, _, _ in results}
        expected = {
            "Alpha": True,
            "Beta": False,
            "Gamma": False,
            "Delta": False,
            "Epsilon": False,
            "Zeta": True,
            "Theta": True,
            "Kappa": True,
            "Iota": False,
        }
        assert got == expected, got
        print("selftest ok")
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
