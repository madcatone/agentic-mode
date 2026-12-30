---
name: design-principles
description: >
  Maintain the project's persistent decision principles: a committed
  principles.md vault of earned, named principles the agent steers with.
  Earning (evidence bar), steering (names redirect work; an application
  names the decision it changed), auditing and pruning (contested text
  goes through run-prompt-evals ablation). Triggers on: "design
  principles", "project principles", "principles vault", "add a
  principle", "prune principles".
---

# design-principles - the project's persistent principles

**About this skill.** Principles are the decisions you want repeated, written
down so an agent can apply them without re-deriving them. They are earned from
real decisions, named so one phrase redirects work, and pruned when they stop
paying rent. This file governs the vault; the principles themselves live in
the project's `guidance/principles.md` (committed, plain markdown, readable by
humans).

## 0. Terms

- **Principle**: one named rule of decision, stored as one vault entry.
- **Vault**: the project's `guidance/principles.md`, one committed file.
  The skills that read it (empirical-research) read that exact path; keep
  the vault in one file so every reference resolves.
- **Evidence**: the decision, incident, or correction the principle was
  earned from, cited in the entry.
- **Steering**: redirecting work by naming a principle in a prompt.

## 1. The vault

Each entry is one principle, one heading, in this shape:

```markdown
### <Name>

Claim: <one sentence, imperative>.

Why: <what goes wrong without it, one or two sentences>.

Pattern: <when it applies, concrete triggers>.

Evidence: <the PR, incident, or correction that earned it>.
```

- One meaning, one home. The vault carries decisions no check can enforce.
  What a lint, type, script, or CI gate can enforce goes there, never here.
- An entry cites real evidence. An uncited entry is a wish, not a principle.
- The top of the file carries a one-line-per-entry index, newest last, so an
  agent reads the whole vocabulary in one screen before a task.

## 2. Earning a principle

Propose an entry only when a candidate clears every bar:

- It would still hold in six months, and would change what a future agent
  decides, not just what it knows.
- It happened at least twice, or once at real cost. One weird session is an
  anecdote, not a principle.
- No existing check enforces it. If a check can hold it, build the check
  (see team-kit run-prompt-evals, `../run-prompt-evals/SKILL.md`, for the
  text-vs-check split).

Present the draft entry and wait for the owner's yes before writing. The
owner owns the vocabulary; the agent drafts.

## 3. Steering

Use principle names in prompts and reviews: `apply subtract before you add`
moves more work than a paragraph. An application names the decision it
changed. A citation that names zero decisions reads as skipped; treat a
skipped citation the way you treat skipped work.

## 4. Auditing and pruning

When the vault is challenged, audited, or a principle seems inert:

- The evidence is stale, the principle duplicated by a check, or repeated
  citations name no decision: revise the entry or delete it.
- Contested text earns deletion only through evidence: run the team-kit
  run-prompt-evals skill (`../run-prompt-evals/SKILL.md`; blinded ablation,
  pre-registered prune rule) on the principle's text. A tie at the ceiling
  fires the rule: delete.
- Record each deletion as one line under the index: name, date, what the
  ablation showed. The graveyard keeps the vault honest.
