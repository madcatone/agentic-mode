#!/bin/sh
# Fire-demo regression suite for checker/check_agentic_docs.py.
#
# Each case under tests/fire-demos/ is a self-contained doc set plus
# config.json that must make the checker exit with the declared code:
# 0 = satisfied doc set passes, 1 = violation is flagged, 2 = bad config is
# rejected. A checker change that silently stops firing (or starts firing on
# a satisfied set) turns a PASS into a FAIL here.
#
# The exit code alone proves nothing: an unhandled crash also exits 1 with
# zero findings, so expect() additionally asserts the substance of the
# output (FAIL lines say which of the two failed):
#   exit 1 -- output must carry at least one finding marker of the category
#             declared for the case (4th argument: "category", or
#             "category:message-fragment" to pin cases whose contract is one
#             specific finding among same-category neighbours);
#   exit 0 -- output must report "total: 0" (a real Summary, not a crash);
#   exit 2 -- output must name a "config error"; a 4th argument (a message
#             fragment) additionally pins it to that line.
# A traceback carries none of these, so a crash cannot masquerade as a
# satisfied contract under any expected code.
#
# The config under test is tests/fire-demos/<case>/config.json unless a 5th
# argument names another config path relative to the repo root (for cases
# that reproduce the <repo>/agentic-mode/config.json layout; an exit-0 case
# passes an empty 4th argument to reach it). --root is always the case
# directory.
#
# Case-name families (ported from the #1 hardening rounds):
#   c*  round 1 -- ported fixes C1-C7
#   r*  round 2 -- review findings (#1-#7, r1r = follow-up to #1; the r2r
#       "~~~ not exempt" follow-up was retired when #5 recognized ~~~ fences
#       -- t1 supersedes it with the flipped contract)
#   s*  follow-up fence findings (S1/S2, code spans)
#   b*  docs-only adoption findings
#   a*  surface-doc dependency by project type (type-mapped surface doc):
#       the explicit-null Lite exemption and the absent-key error (#49)
#   g*  coverage gaps found in read-back (one firing case per check family)
#   d*  resident docs switch (opt-in via checks.require_resident_docs): on and
#       complete, docs.index/readme/agents null, SELF-TEST.md missing, switch
#       absent, the switch typed as a string, and the config in an
#       agentic-mode/ subdirectory with SELF-TEST.md at the repo root instead
#       of beside the config (flagged) and beside the config (clean)
#   t*  tilde fences + fence-engine edge cases (indent leniency, fake
#       closers) (#5)
#   m*  ci-runners marker consistency (opt-in via config ci.runners):
#       marker vs config mismatch, marker without declared runners,
#       declared runners without any marker, and the satisfied control
#   x*  path/section cross-references (checks.path_crossref, default on): clean control,
#       cited path missing, cited md heading missing, the docs list mistyped, and the
#       disable switch
#
# Neutrality rule: deny words in these fixtures are fictional
# (vexide/zorpal/novera/fictool) and reach the deny list only via
# checks.harness_neutrality.extra_deny. No real product name may appear
# anywhere under tests/ -- the suite must stay harness-neutral.
#
# Usage (from anywhere; paths resolve relative to the repo root):
#   sh tests/run_fire_demos.sh    # all pass -> exit 0, any mismatch -> exit 1

set -u

REPO_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$REPO_ROOT" || exit 2

tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT INT TERM

pass=0
fail=0

expect() {
    _expected=$1
    _dir=$2
    _desc=$3
    _config=${5:-tests/fire-demos/$_dir/config.json}
    python3 checker/check_agentic_docs.py \
        --config "$_config" \
        --root "tests/fire-demos/$_dir" >"$tmp" 2>&1
    _actual=$?
    if [ "$_actual" != "$_expected" ]; then
        printf 'FAIL %-40s expected exit %s, got %s -- %s\n' \
            "$_dir" "$_expected" "$_actual" "$_desc"
        sed 's/^/    | /' "$tmp"
        fail=$((fail + 1))
        return
    fi
    _why=
    if grep -q 'Traceback' "$tmp"; then
        _why='traceback present -- a crashed run satisfies no contract'
    fi
    if [ -z "$_why" ]; then
        case $_expected in
        0)
            grep -q 'total: 0' "$tmp" || _why='no "total: 0" summary'
            ;;
        1)
            _cat=${4%%:*}
            _frag=${4#*:}
            if [ "$_cat" != "$4" ] && [ -z "$_frag" ]; then
                _why="category '$_cat' declared with an empty fragment"
            elif ! grep -q "\[$_cat\]" "$tmp"; then
                _why="no [$_cat] finding"
            elif [ "$_frag" != "$4" ] &&
                ! grep "\[$_cat\]" "$tmp" | grep -Fq -- "$_frag"; then
                _why="no [$_cat] finding matching '$_frag'"
            fi
            ;;
        2)
            grep -Eq 'config error|I/O error' "$tmp" ||
                _why='no "config error"/"I/O error" line'
            if [ -z "$_why" ] && [ -n "${4-}" ]; then
                grep 'config error' "$tmp" | grep -Fq -- "$4" ||
                    _why="no \"config error\" line matching '$4'"
            fi
            ;;
        esac
    fi
    if [ -z "$_why" ]; then
        printf 'PASS %-40s exit %s -- %s\n' "$_dir" "$_actual" "$_desc"
        pass=$((pass + 1))
    else
        printf 'FAIL %-40s exit %s ok, output assertion failed (%s) -- %s\n' \
            "$_dir" "$_actual" "$_why" "$_desc"
        sed 's/^/    | /' "$tmp"
        fail=$((fail + 1))
    fi
}

# ---- round 1: ported fixes C1-C7 ------------------------------------------
expect 2 c1a-iteration-switch-requires-requirements \
    "iteration_history.enabled=true (the switch) needs docs.requirements declared"
expect 2 c1b-id-continuity-requires-validation \
    "id-continuity has no disable switch; docs.validation must be declared"
expect 1 c2-bounded-command-match \
    "required 'make build' not satisfied by 'make build-all'/'make buildX'" \
    command-consistency
expect 0 c2-control-exact-command-clean \
    "control: exact 'make build' present -> clean"
expect 2 c3-line-limits-string-config-error \
    "line_limits.agents as string \"200\" -> config error"
expect 1 c5-deny-word-prose-fires-code-exempt \
    "deny word: prose fires; fenced block and inline code span exempt" \
    neutrality:vexide
expect 1 c6-dangling-id-cited-in-agents \
    "AGENTS.md cites DEM-099 which no doc defines" \
    id-continuity
expect 1 c7-iteration-history-starts-at-3 \
    "iteration history must start at entry 1, not 3" \
    iteration-continuity

# ---- round 2: review findings ----------------------------------------------
expect 1 r1-unit-test-not-satisfy-test \
    "'make unit-test' must not satisfy required command 'test'" \
    command-consistency
expect 0 r2-iteration-heading-null-clean \
    "iteration_history.heading: null -> built-in default, runs clean"
expect 2 r3a-must-appear-in-false \
    "commands[0].must_appear_in: false -> config error"
expect 2 r3b-deny-words-false \
    "deny_words: false -> config error"
expect 2 r3c-iteration-history-false \
    "iteration_history: false -> config error"
expect 2 r4a-bilingual-enabled-string \
    "bilingual.enabled: \"false\" string -> config error"
expect 2 r4b-harness-neutrality-enabled-string \
    "harness_neutrality.enabled: \"false\" string -> config error"
expect 2 r4c-iteration-history-enabled-string \
    "iteration_history.enabled: \"false\" string -> config error"
expect 2 r4d-forbid-ipv4-string \
    "forbid_ipv4: \"false\" string -> config error"
expect 2 r4e-forbid-local-paths-string \
    "forbid_local_paths: \"false\" string -> config error"
expect 1 r5-document-order-3-1-2 \
    "history listed 3./1./2. -> first entry 3, flagged" \
    iteration-continuity
expect 0 r6-primary-heading-null-clean \
    "bilingual.primary_heading: null -> built-in default, runs clean"
expect 1 r7-unclosed-fence-flagged \
    "unclosed fence announced; deny word after it not silently skipped" \
    neutrality:unclosed
expect 1 r1r-unclosed-marker-fence-flagged \
    "marker exempts content only; unclosed marker fence still flagged" \
    neutrality:unclosed

# ---- follow-up: marker fences and code spans -------------------------------
expect 1 s1-marker-fence-degradation-announced \
    "marker fence above deny words: degradation announced, not silent" \
    neutrality:unclosed
expect 0 s2-marked-closing-fence-balanced \
    "marked closing fence, balanced doc -> no false unclosed finding"
expect 0 code-spans-command-after-marker-fences \
    "command in a code span after marker fences still recognized"

# ---- docs-only adoption ------------------------------------------------------
expect 0 b-docs-only-user-guide-null-clean \
    "docs-only project with user_guide null runs clean"
expect 2 b-project-type-misspelled \
    "project.type \"docsonly\" (misspelled) -> enum config error"

# ---- surface doc by project type (type-mapped; #49 explicit-null Lite) ------
expect 0 a1-library-api-reference-clean \
    "library project with api_reference declared (user_guide null) runs clean"
expect 0 a2-library-api-reference-null \
    "library Lite: api_reference explicit null = surface exemption, runs clean"
expect 0 a3-cli-user-guide-null \
    "cli Lite: user_guide explicit null = exemption; command rule's user_guide target withdraws"
expect 1 a4-api-reference-declared-missing \
    "declared api_reference file missing while config is valid -> flagged" \
    doc-presence
expect 2 a5-cli-user-guide-absent \
    "cli with the user_guide key absent (not null) -> still a config error"
expect 2 a6-library-api-reference-absent \
    "library with the api_reference key absent (not null) -> still a config error"
expect 1 a7-lite-dangling-ref-still-fires \
    "Lite exemption narrows to the surface doc: dangling ref in AGENTS still fires" \
    id-continuity:DEM-099

# ---- coverage gaps: one firing case per check family -------------------------
expect 1 g1-line-limit-exceeded \
    "AGENTS.md has 5 lines against line_limits.agents 3 -> flagged" \
    line-limit
expect 1 g2-entrypoint-missing \
    "declared entrypoint absent from the tree -> flagged" \
    entrypoint
expect 1 g3-declared-doc-missing \
    "declared user_guide file missing while config is valid -> flagged" \
    doc-presence

# ---- resident docs switch (opt-in via checks.require_resident_docs) ----------
expect 0 d1-resident-docs-clean \
    "control: switch on, index/readme/agents declared, SELF-TEST.md beside the config -> clean"
expect 2 d2-resident-index-null \
    "require_resident_docs=true (the switch) and docs.index null -> config error: docs.index is not declared" \
    "docs.index is not declared"
expect 1 d3-resident-self-test-missing \
    "switch on, resident docs declared, no SELF-TEST.md beside the config -> flagged" \
    doc-presence:checks.require_resident_docs
expect 0 d4-resident-switch-absent-clean \
    "switch absent: docs.index null and no SELF-TEST.md run clean (default off)"
expect 2 d5-resident-switch-string \
    "require_resident_docs: \"false\" string -> config error" \
    "must be a boolean"
expect 2 d6-resident-readme-null \
    "require_resident_docs=true (the switch) and docs.readme null -> config error: docs.readme is not declared" \
    "docs.readme is not declared"
expect 2 d7-resident-agents-null \
    "require_resident_docs=true (the switch) and docs.agents null -> config error: docs.agents is not declared" \
    "docs.agents is not declared"
expect 1 d8-resident-self-test-at-root-not-config \
    "config in agentic-mode/, SELF-TEST.md at the repo root instead of beside the config -> flagged" \
    doc-presence:SELF-TEST.md \
    tests/fire-demos/d8-resident-self-test-at-root-not-config/agentic-mode/config.json
expect 0 d9-resident-config-in-subdir-clean \
    "control: config in agentic-mode/, SELF-TEST.md beside the config (not at the repo root) -> clean" \
    "" \
    tests/fire-demos/d9-resident-config-in-subdir-clean/agentic-mode/config.json

# ---- tilde fences + fence-engine edge cases (#5) -------------------------------
expect 0 t1-tilde-fence-exempt-clean \
    "closed ~~~ fence: deny word inside is exempt -> clean"
expect 1 t2-unclosed-tilde-flagged \
    "unclosed ~~~ fence announced at its opening line; tail not prose-scanned" \
    neutrality:unclosed
expect 1 t3-backtick-block-swallows-tilde \
    "~~~ inside a backtick block is content, not a close -> block left unclosed" \
    neutrality:unclosed
expect 1 t4-tilde-not-closed-by-backticks \
    "backticks do not close a ~~~ block -> unclosed; real prose deny word fires" \
    neutrality:unclosed
expect 0 t5-list-nested-fence-exempt \
    "fence indented 4 spaces inside a nested list still counts: deny word exempt"
expect 1 t6-fake-close-ideographic-space \
    "a closer followed only by U+3000 is not a closer -> unclosed flagged" \
    neutrality:unclosed

# ---- ci-runners marker consistency ----------------------------------------
expect 1 m1-ci-runners-marker-mismatch \
    "ci-runners marker lists one runner; config declares two" \
    ci-runners
expect 1 m2-marker-without-config-runners \
    "a ci-runners marker when config declares no ci.runners" \
    ci-runners
expect 1 m3-runners-without-any-marker \
    "config declares runners but no governed doc carries the marker" \
    "ci-runners:no ci-runners marker"
expect 0 m4-ci-runners-marker-clean \
    "control: marker matches config ci.runners exactly -> clean"
expect 0 m5-quoted-marker-inline-exempt \
    "a marker quoted in an inline code span is a mention, not a declaration"

# ---- path/section cross-references (checks.path_crossref, default on) -------
expect 0 x1-path-crossref-clean \
    "control: cited md anchor and plain-text path resolve -> clean (default on, no knob)"
expect 1 x2-path-crossref-missing-path \
    "a cited repo-relative path absent from the tree -> flagged" \
    path-crossref
expect 1 x3-path-crossref-missing-heading \
    "a cited md anchor no heading in the cited file matches -> flagged" \
    "path-crossref:not found in"
expect 2 x4-path-crossref-docs-string \
    "path_crossref.docs typed as a string -> config error" \
    "must be a list of strings"
expect 0 x5-path-crossref-disabled \
    "control: the x2 fault with checks.path_crossref.enabled false -> clean"

printf '\n%d cases: %d pass, %d fail\n' "$((pass + fail))" "$pass" "$fail"
[ "$fail" -eq 0 ]
