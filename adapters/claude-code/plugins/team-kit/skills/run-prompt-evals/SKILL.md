---
name: run-prompt-evals
description: >
  Empirical close-out for agent-facing text: inventory and three-way claim
  classification (Restates / Mechanical / Judgment), machinery before
  deletion, a blinded A/B/C ablation under a pre-registered prune rule,
  transcript leak audit, blinded grading, scorecard verdict. Mechanical half
  ships as scripts/scorecard.py (score / sanitize / --selftest) beside this
  file. Triggers on: "run a prompt eval", "ablation eval", "does this doc or
  skill earn its context window".
---

# run-prompt-evals - instruction-text close-out (blinded ablation protocol)

**About this skill.** Applies to every piece of agent-facing text: AGENTS.md,
skills, cursor rules, spec docs - anything auto-loaded or read into a context
window. The bar is single: text earns its context window or it is deleted.
The mechanical half is `scripts/scorecard.py` in this skill's directory
(score / sanitize / --selftest); this file carries the judgment half the
script cannot decide.

## 0. Terms

- **Text under test**: the body of text being close-out audited - a skill, a
  doc, a root-instructions set.
- **Condition**: one version-set of the text under test, served to workers on
  checkouts that differ only in that text (wiring included).
- **Prune rule**: the deletion criterion fixed before any result exists;
  results only decide whether it fires, and the rule itself stays as written.
- **Leak**: any channel that tells a worker its condition or the seeded
  defect - branch names, seed commit messages, prompt deltas, git log.

## 1. Phase 1 - inventory and three-way classification

1. List every agent-facing file with its byte size (`wc -c`).
2. Classify every claim:
   - **Restates code** - the code/types already say it. Delete.
   - **Mechanical** - convertible into a linter / compiler check / typed API
     / test. Convert first; delete the prose only after the check is proven
     to fire (selftest or fire-demo).
   - **Judgment** - no machine can decide it. Keep only if concise.
3. Output: an inventory table (path | bytes | per-class claim counts).

## 2. Phase 2 - machinery first, then delete

Convert every Mechanical claim into CI/lints/tests, each proven to fire, then
delete the corresponding prose. Root instructions keep only what automated
checks cannot catch. Each conversion follows the repo's Change Flow (checker
change implies config + fire-demo + README parity).

## 3. Phase 3 - blinded ablation

### 3.1 Task and rubric before anything
1. Pick 1-2 representative real tasks from the repo's actual work; the
   rubric is machine-gradable where possible (exact output / exit code /
   probe), a judge only where machines cannot decide; stress-test so each
   condition's failure mode can show.
2. Pre-registration is binding: the prune rule in one sentence plus the
   scoring contract (rubric detail, judge tier with judge != session model,
   score scale) are written to the eval ledger
   `$AGENT_STATE_HOME/prompt-evals/<slug>.jsonl` (default `~/.agent-state`),
   append-only JSONL, stored before any replicate runs.
3. Replicates: 3 fresh isolated replicates per condition (worktree or thread
   isolation), prompts verbatim-identical across replicates; the checkouts
   differ only in the text under test (wiring included - do not secretly
   patch the difference with prose).
4. Transcript leak audit per replicate: which files the worker actually
   opened versus what merely sat in the system prompt; seed commit messages
   stay neutral (never name the defect); git log and shell history are
   common leak channels. A leak symmetric across conditions keeps the
   comparison valid with the interpretation downgraded; an asymmetric one
   voids that replicate.
5. Blinded grading has two lanes. Machine lane: rubric rows a probe script
   can decide go through automated probes. Judge lane: the remaining rows go
   through sanitize (scorecard.py sanitize strips hash-like hex runs), a
   shuffle, and a judge on a different model tier than the session model.
6. Scorecard: `python3 scripts/scorecard.py score <scores.jsonl> --larger A
   --margin 2` from this skill's directory; fixture format
   {"condition": str, "score": number} JSONL; exit 1 = the rule fires (drop).

## 4. Phase 4 - close-out

- Execute the pre-registered rule on the scorecard verdict: a rule fire
  (drop) means: delete the text under test including its wiring; the rule
  passing means: keep it.
- The report carries four artifacts: the inventory, the pre-registered rule,
  the leak-audit findings, the scorecard output.
- Recurring failure modes become tests, lints, or scripts - not new prose.

## Constraints

- Pre-registration is binding; editing the rule or rubric after seeing
  results voids the whole eval.
- Prompts verbatim-identical across replicates; conditions differ only in
  the text under test.
- The judge must be a different model tier (or provider) than the session
  model.
- This skill's own mechanical half is scripts/scorecard.py; its --selftest
  runs in CI.
