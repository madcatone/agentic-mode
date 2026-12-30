---
name: project-goals
description: >
  Maintain the project's goal ledger: a committed goals.md where each
  subsystem gets a falsifiable success predicate, a runnable measure
  command, a dated current reading, and a named limiter. Goal setting is
  a discussion with the owner, not an invention. Measures are proved
  runnable by scripts/goals_check.py beside this file. Triggers on:
  "project goals", "success criteria", "how do we measure", "goal
  ledger", "set a goal".
---

# project-goals - the project's goal ledger

**About this skill.** A goal without a measure is a mood. This skill keeps
one committed file, the project's `guidance/goals.md`, where every subsystem
gets a falsifiable predicate, a runnable measure, a dated reading, and a
named limiter. The mechanical half is `scripts/goals_check.py` in this
skill's directory (`goals_check.py <ledger>` / `--selftest`); this file
carries the judgment half the script cannot decide.

## 0. Terms

- **Goal**: one subsystem's section in `guidance/goals.md`.
- **Measure**: the fenced shell command that produces the number the
  predicate judges. It must run from the repo root in a fresh checkout.
- **Reading**: a dated output line of the measure command.
- **Limiter**: what currently bounds the number, and what was ruled out as
  the real limiter (the observer, the method, the sample).

## 1. The ledger

Each goal is one `###` section of `guidance/goals.md` in this shape:

````markdown
### <Subsystem>

Predicate: <falsifiable predicate over the measure's number>.

```shell
<the one measure command, runnable from the repo root>
```

Reading: <dated line of real output>.
Limiter: <what bounds the number; what you ruled out>.
````

Ledger rules:

- The predicate judges the measure's number, in one sentence, with the
  threshold stated (`p95 < 200 ms under the bench workload`).
- The measure is one command inside one labeled shell fence, runnable in a
  fresh checkout of the repo root. A measure that needs a human's laptop
  state is a wish. Quote extra output in a bare fence; the checker counts
  labeled shell fences only.
- The reading is a real output line with a date. The limiter names what
  bounds the number and what you ruled out before trusting it.
- Goal setting is a discussion with the owner. The agent surfaces candidate
  subsystems and measures, the owner sets thresholds; the agent never
  invents a goal and writes it as settled.

## 2. Proving measures run

Before writing a reading, claiming a goal met, or judging a change by a
goal: run the checker from the repo root with the script's absolute path
(`python3 <this skill's directory>/scripts/goals_check.py guidance/goals.md`).
The script reads the ledger, runs every measure in the current directory,
and passes only a goal whose measure exits zero with output on stdout. Fix
a measure that fails to run before trusting any number. The judgment on
the number stays with the reader.

## 3. Revising a goal

Reality diverging from the predicate is a finding, not a failure to hide.
When a reading crosses the predicate the wrong way, or the limiter moved:

- Re-run the measure on a clean checkout before revising anything.
- Revise the goal only with evidence: the dated readings on both sides, the
  reason the threshold moved (the workload changed, the limiter moved, the
  predicate judged a number nobody cares about). The owner approves the
  revision; the agent drafts.
- A subsystem with no measure gets one before it gets a goal. `tests pass`
  without the workload named is a mood again.
