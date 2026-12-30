---
name: empirical-research
description: >
  Examine a new requirement or idea empirically, grounded in the
  project's principles vault and goal ledger: restate the requirement,
  split open questions into what a run can settle and what is preference,
  pre-register a bar and run the smallest experiment that decides, then
  report verdicts and open preferences. Triggers on: "empirical
  research", "examine this idea", "should we build X", "research this
  requirement", "is X worth building".
---

# empirical-research - examine ideas by running, not debating

**About this skill.** A new requirement arrives as words; words settle
nothing. This skill turns one requirement or idea into framed questions,
runs the smallest experiment that decides each experiment-settled question
on the real artifact, and hands back verdicts plus the questions only the
owner can settle. It reads the project's `guidance/principles.md` and
`guidance/goals.md` as its grounding, when they exist.

## 0. Terms

- **Requirement**: the idea or ask under examination.
- **Premise**: something that would have to be true for the requirement to
  pay off, stated as a falsifiable claim.
- **Experiment**: the smallest run on the real artifact that decides one
  premise.
- **Preference**: a product or taste choice no run can settle.

## 1. Frame

Restate the requirement in one sentence. Then list its premises: what would
have to be true for it to pay off, each falsifiable. Read
`guidance/principles.md` and `guidance/goals.md` when they exist. A settled
principle decides a premise without a run; a goal predicate judges a
premise through its measure, which you then run as the experiment.

Cite a vault entry by name only while its evidence still holds. An
application names the decision it changed.

## 2. Split the questions

Every premise goes into one of two bins, and the split is stated in the
report:

- **A run can settle it**: the run's output decides. State the bar before
  running: what output means yes, what means no, fixed in writing before
  the first run (a pre-registered rule, as run-prompt-evals holds it).
- **Preference**: the owner decides. Lay out the trade-off; leave the
  verdict to the owner.

Spend no run on a preference; record it under Open preferences instead.
Spend no debate on an experiment-settled premise; run the experiment.

## 3. Run the smallest experiment that decides

For each experiment-settled premise:

- Build the smallest thing that can decide it: a throwaway prototype, a
  benchmark, a timing run, a blinded ablation for claims about instruction
  text (the team-kit run-prompt-evals skill, `../run-prompt-evals/SKILL.md`,
  carries that protocol).
- The experiment runs on the real artifact, in a scratch worktree when it
  mutates the working tree. Read the verdict from real output; treat a
  self-report as unverified.
- Explain the number: name what limits it and rule out the observer, the
  method, and the sample before trusting it.
- When an experiment comes back flat or a verdict is inconclusive, say so.
  Inconclusive is a finding; report it as such, never as a pass.

## 4. Report

The report has three parts, in order:

1. Verdicts: one per experiment-settled premise, each citing its run and
   its pre-registered bar.
2. Open preferences: the questions handed back to the owner, each with the
   trade-off laid out.
3. Grounding: which principle or goal each recommendation leans on, by
   name. A recommendation with no grounding names that fact.

**Reply:** the report, to the contract above.
