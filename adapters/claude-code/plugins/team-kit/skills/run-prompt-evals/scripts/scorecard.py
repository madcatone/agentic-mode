#!/usr/bin/env python3
"""scorecard.py — the mechanical half of the run-prompt-evals skill.

Two jobs the SKILL.md protocol cannot trust to hand arithmetic:

  score    Given a scores fixture (JSONL rows {"condition": str, "score":
           number}), print per-condition medians and the verdict of the
           standard prune rule: drop the larger text set unless its median
           beats the best of the rest by at least --margin points.

  sanitize Blind an artifact for the judge: replace commit-hash-like hex runs
           (7-40 hex chars) with <sha> so branch names baked into SHAs and
           note files cannot identify a condition.

  --selftest  Assert-based checks for both; exit 0 only when all pass.

Pure stdlib. Run from anywhere; paths are arguments.
"""

import argparse
import json
import re
import sys
from statistics import median

SHA_RUN = re.compile(r"[0-9a-f]{7,40}")


def read_scores(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                sys.exit(f"scorecard: {path}:{lineno}: bad JSON: {exc}")
            if not isinstance(row, dict) or "condition" not in row or "score" not in row:
                sys.exit(f"scorecard: {path}:{lineno}: need {{condition, score}}")
            if not isinstance(row["score"], (int, float)):
                sys.exit(f"scorecard: {path}:{lineno}: score must be a number")
            rows.append((str(row["condition"]), row["score"]))
    if not rows:
        sys.exit(f"scorecard: {path}: no score rows")
    return rows


def condition_medians(rows):
    by_cond = {}
    for cond, score in rows:
        by_cond.setdefault(cond, []).append(score)
    return {c: median(v) for c, v in sorted(by_cond.items())}


def prune_verdict(medians, larger, margin):
    """Standard rule: drop `larger` unless its median beats the best of the
    rest by >= margin. Returns (fires, reason)."""
    if larger not in medians:
        sys.exit(f"scorecard: condition {larger!r} not in scores")
    others = [m for c, m in medians.items() if c != larger]
    best_other = max(others)
    ours = medians[larger]
    keep = ours >= best_other + margin
    reason = (f"median({larger})={ours:g} vs best-other={best_other:g}, "
              f"margin={margin:g} -> {'keep' if keep else 'drop'}")
    return keep, reason


def sanitize(text):
    return SHA_RUN.sub("<sha>", text)


def selftest():
    rows = [("A", 86), ("A", 84), ("A", 88),
            ("B", 85), ("B", 85), ("B", 87),
            ("C", 83), ("C", 85), ("C", 87)]
    m = condition_medians(rows)
    assert m == {"A": 86.0, "B": 85.0, "C": 85.0}, m
    # even-count median
    assert condition_medians([("A", 1), ("A", 2)]) == {"A": 1.5}
    keep, reason = prune_verdict(m, "A", 2)
    assert keep is False and "-> drop" in reason, reason  # 86 < 85+2
    keep, _ = prune_verdict(m, "A", 1)
    assert keep is True, "86 >= 85+1 must keep"
    try:
        prune_verdict(m, "Z", 2)
        raise SystemExit("selftest: missing condition must exit")
    except SystemExit:
        pass
    text = "Compare abc1234abcd..def4567efg and 0123456789abcdef0123456789abcdef01234567 now"
    out = sanitize(text)
    assert "<sha>" in out and "abc1234" not in out, out
    assert sanitize("plain prose stays") == "plain prose stays"
    print(f"scorecard selftest: ok")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p_score = sub.add_parser("score", help="medians + prune verdict")
    p_score.add_argument("scores", help="JSONL: {\"condition\", \"score\"}")
    p_score.add_argument("--larger", required=True,
                         help="condition holding the larger text set")
    p_score.add_argument("--margin", type=float, default=2)
    p_san = sub.add_parser("sanitize", help="blind hex SHAs in an artifact")
    p_san.add_argument("file", help="text file, - for stdin")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()
    if args.cmd == "score":
        rows = read_scores(args.scores)
        medians = condition_medians(rows)
        counts = {}
        for c, _ in rows:
            counts[c] = counts.get(c, 0) + 1
        pretty = " ".join(f"{c}={medians[c]:g}(n={counts[c]})" for c in medians)
        print("medians:", pretty)
        keep, reason = prune_verdict(medians, args.larger, args.margin)
        print("rule:", f"drop {args.larger} unless median >= best-other + {args.margin:g}")
        print("verdict:", reason)
        return 0 if keep else 1
    if args.cmd == "sanitize":
        src = sys.stdin if args.file == "-" else open(args.file, encoding="utf-8")
        sys.stdout.write(sanitize(src.read()))
        return 0
    ap.error("need --selftest or a subcommand")


if __name__ == "__main__":
    sys.exit(main())
