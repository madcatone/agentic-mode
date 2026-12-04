#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ledger statistics + circuit-breaker / graduation verdicts for commander.

Reads the commander ledger (LEDGER.md — append-only markdown table with the
columns ``run | 日期 | 任務 | 模型 | 裁決 | 失敗分類 | 時長 | 備註``) and
prints the running accept rate plus the two rules COMMANDER.md §4 states in
prose only:

    circuit breaker: accept rate <50% over the last 6 runs -> pause dispatch,
    report to the user, reassess (exit 1).
    graduation: a task family (same 任務 value) whose last 3 runs are all
    ACCEPT moves to routine execution (L1 auto + spot-check L3) — printed as
    a notice, exit stays 0.

usage:  oc-ledger-stats.py <LEDGER.md>
        oc-ledger-stats.py --selftest

exit:   0 = healthy (circuit breaker clear; graduation notice may print)
        1 = circuit breaker tripped (pause and ask the user)
        2 = usage / unreadable ledger / no parseable rows

REJECT and INCONCLUSIVE both count as non-accepts in the denominator — an
INCONCLUSIVE run never hid behind the accept rate (SKILL.md hard rule).
Pure stdlib; `--selftest` exits non-zero on regression.
"""

import os
import sys
import tempfile

def parse_ledger(path):
    """Return (rows, error). rows = list of dicts with run/task/verdict."""
    if not os.path.isfile(path):
        return [], "ledger not found: %s" % path
    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    rows = []
    header = None
    for ln in lines:
        if not ln.strip().startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if header is None:
            if "裁決" in cells and "run" in cells:
                header = cells
            continue
        if all(set(c) <= set("-: ") and c for c in cells):
            continue  # separator row
        if len(cells) != len(header):
            continue  # malformed row: skip, counted neither way
        rows.append({
            "run": cells[header.index("run")],
            "task": cells[header.index("任務")],
            "verdict": cells[header.index("裁決")].upper(),
        })
    if header is None:
        return [], "no ledger table header (need a | run | ... | 裁決 | row)"
    return rows, None


def stats(rows):
    runs = len(rows)
    accepted = sum(1 for r in rows if r["verdict"] == "ACCEPT")
    rate = accepted / runs if runs else 0.0
    return runs, accepted, rate


def breaker(rows):
    """(tripped, rate-over-last-6). Not evaluated under 6 runs."""
    last = rows[-6:]
    if len(last) < 6:
        return False, None
    acc = sum(1 for r in last if r["verdict"] == "ACCEPT")
    return acc / 6 < 0.5, acc / 6


def graduated_families(rows):
    """Families whose last 3 runs (in ledger order) are all ACCEPT."""
    fams = {}
    for r in rows:
        fams.setdefault(r["task"], []).append(r["verdict"])
    return sorted(
        f for f, vs in fams.items() if len(vs) >= 3 and all(v == "ACCEPT" for v in vs[-3:])
    )


def render(runs, accepted, rate, tripped, b_rate, grads, err=None):
    out = []
    if err:
        out.append("error: %s" % err)
        return "\n".join(out)
    out.append("runs: %d  accepted: %d  accept rate: %.1f%%" % (runs, accepted, rate * 100))
    if b_rate is None:
        out.append("circuit-breaker: n/a (needs 6 runs, have %d)" % runs)
    else:
        out.append("circuit-breaker: %s (last 6 runs: %.1f%%)"
                   % ("TRIPPED" if tripped else "clear", b_rate * 100))
    if grads:
        out.append("graduation: %s — 3 consecutive ACCEPT → routine execution"
                   % ", ".join(grads))
    else:
        out.append("graduation: none")
    return "\n".join(out)


def selftest():
    HDR = "| run | 日期 | 任務 | 模型 | 裁決 | 失敗分類 | 時長 | 備註 |\n|---|---|---|---|---|---|---|---|\n"
    failures = []

    def check(name, cond, detail=""):
        if cond:
            print("ok   %s" % name)
        else:
            failures.append(name)
            print("FAIL %s: %s" % (name, detail))

    def ledger(rows):
        return HDR + "".join(
            "| r%d | 2026-08-01 | %s | m | %s | — | 5m | |\n" % (i, t, v)
            for i, (t, v) in enumerate(rows, start=1)
        )

    with tempfile.TemporaryDirectory() as td:
        # healthy: 4 runs, 3 accepts, no breaker (fewer than 6 runs)
        p = os.path.join(td, "ok.md")
        open(p, "w").write(ledger([("t1", "ACCEPT"), ("t1", "ACCEPT"),
                                   ("t1", "REJECT"), ("t2", "ACCEPT")]))
        rows, err = parse_ledger(p)
        ok = err is None
        r, a, rate = stats(rows)
        tripped, br = breaker(rows)
        g = graduated_families(rows)
        txt = render(r, a, rate, tripped, br, g)
        ok = ok and (r, a) == (4, 3) and abs(rate - 0.75) < 1e-9 and tripped is False and not g
        check("healthy-no-breaker", ok, txt)

        # breaker: last 6 runs 2/6 = 33% < 50%
        p = os.path.join(td, "breaker.md")
        seq = [("t1", "ACCEPT")] * 4 + [("t1", "REJECT")] * 4
        open(p, "w").write(ledger(seq))
        rows, err = parse_ledger(p)
        tripped, br = breaker(rows)
        check("breaker-trips-at-under-50pct", err is None and tripped is True and br == 2 / 6,
              "tripped=%r br=%r" % (tripped, br))

        # no breaker when total < 6 runs even with 0 accepts
        p = os.path.join(td, "few.md")
        open(p, "w").write(ledger([("t1", "REJECT")] * 5))
        rows, _ = parse_ledger(p)
        tripped, br = breaker(rows)
        check("breaker-needs-6", tripped is False and br is None, "tripped=%r br=%r" % (tripped, br))

        # graduation: family with last 3 ACCEPT; another family blocked by a REJECT
        p = os.path.join(td, "grad.md")
        seq = [("fix-tests", "ACCEPT"), ("fix-tests", "REJECT"), ("fix-tests", "ACCEPT"),
               ("fix-tests", "ACCEPT"), ("fix-tests", "ACCEPT"),
               ("ship", "ACCEPT"), ("ship", "ACCEPT"), ("ship", "INCONCLUSIVE")]
        open(p, "w").write(ledger(seq))
        rows, err = parse_ledger(p)
        g = graduated_families(rows)
        check("graduation-needs-3-consecutive", g == ["fix-tests"], "g=%r" % g)

        # empty / missing ledger -> error
        _, err = parse_ledger(os.path.join(td, "missing.md"))
        check("missing-ledger-error", err is not None)
        p = os.path.join(td, "empty.md")
        open(p, "w").write("# Ledger\n")
        _, err = parse_ledger(p)
        check("no-table-error", err is not None)

    total = 6
    print("----\nselftest: %d passed, %d failed (total %d)"
          % (total - len(failures), len(failures), total))
    return 1 if failures else 0


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if "--selftest" in argv:
        return selftest()
    if len(argv) != 1 or argv[0] in ("-h", "--help"):
        print("usage: oc-ledger-stats.py <LEDGER.md> | --selftest", file=sys.stderr)
        return 2
    rows, err = parse_ledger(argv[0])
    if err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    if not rows:
        print("error: ledger table has no run rows yet", file=sys.stderr)
        return 2
    r, a, rate = stats(rows)
    tripped, br = breaker(rows)
    grads = graduated_families(rows)
    print(render(r, a, rate, tripped, br, grads))
    return 1 if tripped else 0


if __name__ == "__main__":
    sys.exit(main())
