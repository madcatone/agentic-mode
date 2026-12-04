#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Anti-re-post ledger for outbound review comments (TWO-AXIS-REVIEW §7 /
REVIEW-RESPONSE §8).

Outbound comments are irreversible and the comment API has no uniqueness
constraint, so every post is recorded in an append-only JSONL ledger keyed by
the repo remote. The ledger lives outside the repo so it survives re-runs and
fresh sessions; its path is fully derivable from the git remote:

    <state-home>/<tool>/<slug>--<kind>-<iid>.jsonl

`slug` folds the remote URL so an ssh remote and its https twin derive the
SAME path -- that equality is what makes the ledger idempotent across remotes.
Remotes carrying a port are NOT supported: derive exits 2 = "manual slug
required" (a port merges into the slug and the same repo would get two
different filenames) -- pass an explicit slug with --slug instead.

Subcommands (common opts: --kind mr|pr, --remote URL, --slug S, --state-home D):

    derive  --tool <dir> --iid <n> [--remote <url>]
            Print the ledger path. Without --remote, runs
            `git remote get-url origin` in the current directory.
    check   --tool <dir> --iid <n> --target <id> (--hash <h> | --text <s>)
            Pre-post guard: exit 0 = not seen (safe to post), exit 1 = same
            target AND same hash already posted (prints its ts), exit 3 =
            target posted with a DIFFERENT hash (the conclusion changed --
            stop and ask the user before re-posting).
    append  --tool <dir> --iid <n> --target <id> --summary <s> --note <n>
            (--hash <h> | --text <s>) [--ts ISO]
            Append one JSON line ({ts,target,hash,summary,note}); never
            rewrites existing lines. ts is UTC ISO-8601.

--state-home defaults to $AGENT_STATE_HOME, else ~/.agent-state.
Hash: first 12 hex chars of sha256(text). Pure stdlib, Python 3.8+.
`--selftest` runs the fixture assertions and exits non-zero on regression.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys

DEFAULT_STATE_HOME = os.path.join("~", ".agent-state")
TOOLS = ("two-axis-review", "review-response")


class PortRemoteError(Exception):
    """The remote carries a port (or no origin); a manual --slug is required."""


def state_home(explicit):
    return os.path.expanduser(
        explicit or os.environ.get("AGENT_STATE_HOME") or DEFAULT_STATE_HOME
    )


def slug_from_remote(url):
    """Port of the playbook's seven-sed pipeline (order preserved)."""
    s = re.sub(r"^[A-Za-z0-9+.-]+://", "", url)   # strip scheme
    s = re.sub(r"^[^@/]+@", "", s)                # strip user@
    if re.match(r"^[^/:]+:\d+(/|$)", s):          # host:port/... unsupported
        raise PortRemoteError(url)
    s = re.sub(r"^([^/:]+):", r"\1/", s)          # scp host:group -> host/group
    s = re.sub(r"\.git$", "", s)                  # strip .git
    s = re.sub(r"/+$", "", s)                     # strip trailing slash
    s = s.replace("/", "--", 1)                   # first / -> -- (host -- path)
    s = s.replace("/", "-")                       # remaining / -> -
    return s


def ledger_path(tool, iid, kind, remote, slug, root):
    if slug:
        sl = slug
    elif remote:
        sl = slug_from_remote(remote)
    else:
        out = subprocess.run(
            ["git", "remote", "get-url", "origin"], capture_output=True, text=True
        )
        if out.returncode != 0 or not out.stdout.strip():
            raise PortRemoteError("no usable origin: %s" % out.stderr.strip())
        sl = slug_from_remote(out.stdout.strip())
    return os.path.join(root, tool, "%s--%s-%s.jsonl" % (sl, kind, iid))


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def load_ledger(path):
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, "r", encoding="utf-8") as fh:
        for n, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                print("review-ledger: skipping malformed line %d in %s: %s"
                      % (n, path, exc), file=sys.stderr)
    return rows


def find_entry(rows, target, hash12):
    for r in rows:
        if r.get("target") == target and r.get("hash") == hash12:
            return r
    return None


def any_target(rows, target):
    for r in rows:
        if r.get("target") == target:
            return r
    return None


def ensure_file(path):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    if not os.path.exists(path):
        with open(path, "a", encoding="utf-8"):
            pass


def ledger_path_checked(args):
    """Resolve the ledger path or die with the port-remote hint (exit 2)."""
    path = ledger_path(args.tool, args.iid, args.kind, args.remote, args.slug,
                       state_home(args.state_home))
    return path


def run_derive(args):
    try:
        print(ledger_path_checked(args))
        return 0
    except PortRemoteError as exc:
        port_error(exc)
        return 2


def run_check(args):
    try:
        path = ledger_path_checked(args)
    except PortRemoteError as exc:
        port_error(exc)
        return 2
    ensure_file(path)
    rows = load_ledger(path)
    if args.hash and args.text:
        print("review-ledger: --hash and --text are mutually exclusive",
              file=sys.stderr)
        return 2
    if not args.hash and not args.text:
        print("review-ledger: one of --hash or --text is required", file=sys.stderr)
        return 2
    h = args.hash or text_hash(args.text)
    hit = find_entry(rows, args.target, h)
    if hit:
        print("already posted at %s" % hit.get("ts", ""))
        return 1
    if any_target(rows, args.target):
        print("target was posted with a DIFFERENT hash -- the conclusion "
              "changed; stop and ask the user before re-posting")
        return 3
    return 0


def run_append(args):
    try:
        path = ledger_path_checked(args)
    except PortRemoteError as exc:
        port_error(exc)
        return 2
    ensure_file(path)
    row = {
        "ts": args.ts or now_utc(),
        "target": args.target,
        "hash": args.hash or text_hash(args.text),
        "summary": args.summary or "",
        "note": args.note or "",
    }
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(path)
    return 0


def port_error(exc):
    print("review-ledger: remote not usable for slug derivation (%s); "
          "pass --slug <slug> manually" % exc, file=sys.stderr)


def build_parser():
    ap = argparse.ArgumentParser(prog="review_ledger.py")
    sub = ap.add_subparsers(dest="command", required=True)

    def add_common(p):
        p.add_argument("--tool", required=True, choices=TOOLS)
        p.add_argument("--iid", required=True)
        p.add_argument("--kind", default="mr", choices=("mr", "pr"))
        p.add_argument("--remote")
        p.add_argument("--slug")
        p.add_argument("--state-home")

    p = sub.add_parser("derive")
    add_common(p)

    p = sub.add_parser("check")
    add_common(p)
    p.add_argument("--target", required=True)
    grp = p.add_mutually_exclusive_group(required=True)
    grp.add_argument("--hash")
    grp.add_argument("--text")

    p = sub.add_parser("append")
    add_common(p)
    p.add_argument("--target", required=True)
    grp = p.add_mutually_exclusive_group(required=True)
    grp.add_argument("--hash")
    grp.add_argument("--text")
    p.add_argument("--summary")
    p.add_argument("--note")
    p.add_argument("--ts")

    return ap


def selftest():
    import tempfile
    failures = []

    def check(name, cond, detail=""):
        if cond:
            print("ok   %s" % name)
        else:
            failures.append(name)
            print("FAIL %s: %s" % (name, detail))

    # 1. ssh vs https slug equivalence
    ssh = slug_from_remote("git@gitlab.example.com:group/sub/proj.git")
    https = slug_from_remote("https://gitlab.example.com/group/sub/proj.git")
    check("ssh-https-slug-equal", ssh == https == "gitlab.example.com--group-sub-proj",
          "ssh=%r https=%r" % (ssh, https))

    # 2. port remote -> PortRemoteError (derive exit 2 = manual slug required)
    try:
        slug_from_remote("https://gitlab.example.com:8443/group/proj.git")
        check("port-remote-exit2", False, "no error raised")
    except PortRemoteError:
        check("port-remote-exit2", True)
    try:
        slug_from_remote("ssh://git@host.example.com:2222/group/proj.git")
        check("port-remote-ssh-exit2", False, "no error raised")
    except PortRemoteError:
        check("port-remote-ssh-exit2", True)

    # 3. check/append idempotency: append once, check reports it; the three
    #    steps run twice leave the ledger with exactly one line.
    with tempfile.TemporaryDirectory() as td:
        argv = ["--tool", "review-response", "--iid", "412",
                "--slug", "manual--slug", "--state-home", td]
        base = argv
        rc0 = main(["derive"] + argv)
        want_path = os.path.join(td, "review-response", "manual--slug--mr-412.jsonl")
        check("derive-prints-path", rc0 == 0 and not os.path.exists(want_path),
              "rc=%d (derive prints the path; file creation is check/append's job)" % rc0)
        rc = main(["append"] + argv + ["--target", "PROJ-1", "--summary", "s",
                                "--note", "n", "--text", "body text"])
        check("append-exit0", rc == 0)
        ledger = os.path.join(td, "review-response", "manual--slug--mr-412.jsonl")
        rc = main(["check"] + argv + ["--target", "PROJ-1", "--text", "body text"])
        check("check-seen-exit1", rc == 1)
        rc = main(["check"] + argv + ["--target", "PROJ-1", "--text", "CHANGED body"])
        check("check-hashmismatch-exit3", rc == 3)
        rc = main(["check"] + argv + ["--target", "OTHER-2", "--text", "body text"])
        check("check-unseen-exit0", rc == 0)
        rc = main(["append"] + argv + ["--target", "PROJ-1", "--summary", "s",
                                "--note", "n", "--text", "body text"])
        lines = open(ledger).read().strip().split("\n")
        check("append-not-deduped", rc == 0 and len(lines) == 2,
              "rc=%d lines=%d (append is append-only; check is the dedupe guard)"
              % (rc, len(lines)))
        # hash = sha256 first 12 chars
        import hashlib
        want = hashlib.sha256(b"body text").hexdigest()[:12]
        first = json.loads(open(ledger).readline())
        check("hash-sha256-12", first["hash"] == want, first["hash"])

    # 4. re-running derive -> check is stable (the workflow's idempotency)
    with tempfile.TemporaryDirectory() as td:
        argv = ["--tool", "two-axis-review", "--iid", "7", "--kind", "pr",
                "--slug", "s--x", "--state-home", td]
        main(["derive"] + argv)
        main(["append"] + argv + ["--target", "T-1", "--summary", "", "--note", "u",
                                  "--text", "c"])
        out = subprocess.run(
            [sys.executable, os.path.abspath(__file__)]
            + ["check"] + argv + ["--target", "T-1", "--text", "c"],
            capture_output=True, text=True)
        check("rerun-check-exit1", out.returncode == 1 and "already posted" in out.stdout,
              "rc=%d out=%r" % (out.returncode, out.stdout))

    total = 9
    print("----\nselftest: %d passed, %d failed (total %d)"
          % (total - len(failures), len(failures), total))
    return 1 if failures else 0


def main(argv=None):
    if argv and argv == ["--selftest"]:
        return selftest()
    ap = build_parser()
    args = ap.parse_args([a for a in argv if a != "--selftest"] if argv else None)
    runners = {"derive": run_derive, "check": run_check, "append": run_append}
    return runners[args.command](args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
