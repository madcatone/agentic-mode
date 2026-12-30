# agentic-mode

A **documentation contract** that makes any repository legible to any
collaborator — human or agent, in any tool, with **no chat history**. It is a
small set of layered, cross-linked docs joined by stable IDs, plus a
config-driven checker and a CI gate that keep those docs from drifting out of
sync with the code.

This repo is the **canonical source** of the methodology. Downstream copies (a
Claude Code plugin, a vendored subtree in your own repo) should sync *from
here* — see [Adapters](#adapters) and [Canonical source](#canonical-source).

> 繁體中文版：[README-ZH.md](README-ZH.md)。本檔與繁中版資訊等價。

## Why

Chat history is not a durable substrate. The moment a new collaborator arrives —
a different person, a different agent, a fresh session — everything that lived
only in the conversation is gone. Teams paper over this with a `NOTES.md` that
mixes contract, guide, status, and process until no one knows which section is
authoritative, and it rots.

agentic-mode fixes that with three principles (full doctrine in
[`doctrine/BOOTSTRAP-CORE.md`](doctrine/BOOTSTRAP-CORE.md)):

1. **Layered, non-overlapping docs.** Each file has exactly one job; facts have a
   single canonical home and are cross-linked, not duplicated into independent
   authorities.
2. **Stable IDs for every behavior.** Requirements carry `PREFIX-001` IDs; the
   user guide, validation blocks, commits, and MR/PR notes all cite them. The ID
   is the **join key** that lets any reader jump across layers without chat history.
3. **Append-only provenance + per-feature done evidence.** Iteration history
   records *why* a change landed (never rewritten); validation blocks record
   *that it was actually done* and how to re-verify.

The contract owns **What** (repo facts, behavior contract) and **Done**
(acceptance evidence). It never dictates **How/Who** (which tool, model, or
dispatch you use) — that stays with whoever does the work, which is what keeps
the contract portable across every harness.

## Quick start

You need only Python 3 (standard library) and git. The one entry point is
[`RUNBOOK.md`](RUNBOOK.md): point any agent at it ("read this file and run it"),
or follow it yourself.

### Bootstrap a new repo

Run the four-phase protocol in `RUNBOOK.md`: a repo scan + a 10-question
interview (Phase A), generate the layered docs in dependency order with each gate
clause passing where its step says it runs (Phase B), copy the checker and wire
CI (Phase C), hand off to self-operation (Phase D). The result is a repo any
collaborator can operate cold.

The interview's second question also picks a **doc-set profile**: `Lite`,
`Standard`, or `Full`. The profile decides how many layers Phase B seeds (the
doctrine's doc-set table). `Lite` seeds `README.md`, `AGENTS.md`,
`docs/REQUIREMENTS.md`, and `docs/VALIDATION.md`. Under `Lite`, each
REQUIREMENTS row states its observable surface and the command that exercises
it. `Standard` adds the surface doc (`USER_GUIDE` or `API_REFERENCE`) and
`docs/WORKFLOW.md`. `Full` adds `docs/architecture.json` unless Phase A's
second question lets the target skip it. Every profile also
writes the resident index `AGENTIC-MODE.md` and `agentic-mode/SELF-TEST.md`.
The templates carry the difference as guarded regions, so every profile
renders without pointing at a doc it does not have. The worked example below
is `Standard`-shaped.

### Adopt an existing repo

If the repo already has an `AGENTS.md`, a `README`, or ad-hoc `docs/`, use
**Adopt mode** (also in `RUNBOOK.md`): inventory what exists, never overwrite a
hand-written doc, fill only the missing layers, and reconcile the config to point
at wherever the real files live. Adopt is deliberately conservative — the win is
coherence and enforceability, not a rewrite.

### See it working

[`examples/minimal-cli/`](examples/minimal-cli/) is a complete, passing contract
for a tiny fictional `todo` CLI. Run the gate against it:

```bash
python3 checker/check_agentic_docs.py \
  --config examples/minimal-cli/agentic-mode/config.json \
  --root examples/minimal-cli
```

It exits `0` with every check clean. Read the example's docs top-down to see a
filled-in contract end to end.

## The checker

`checker/check_agentic_docs.py` is a pure-standard-library, config-driven gate.
Everything project-specific (ID prefix, doc paths, bilingual headings, entry
points, command rules, deny words, allowlists) lives in an external
`agentic-mode/config.json` — the framework code never changes between projects.
Copy it into a repo (conventionally as `scripts/check_agentic_docs.py`), drop a
config beside it, and run from that repo's root:

```bash
python3 scripts/check_agentic_docs.py --config agentic-mode/config.json
```

It reports `<file>:<line>: [<category>] <message>` and exits `0` (clean), `1`
(findings), or `2` (bad config / I/O). The config itself is validated first:
wrong field types, an unknown `project.type`, and undeclared check
dependencies exit `2` (the surface doc is required by type: `cli` /
`web-service` need `docs.user_guide`, `library` needs `docs.api_reference`,
`docs-only` needs neither; declaring the surface doc as an explicit `null` is
the Lite-profile exemption — the doc is deliberately absent and every check
that depends on it withdraws, while an undeclared key stays an error). Check
categories:

| Category | What it enforces |
| --- | --- |
| `id-continuity` | `PREFIX-NNN` IDs are gap-free and duplicate-free; IDs cited in every other governed prose doc are defined; bilingual regions share identical ID sets. |
| `iteration-continuity` | *(opt-in)* the numbered Iteration History entries start at 1 (in document order) and are gap-free. |
| `command-consistency` | each configured command string appears verbatim — not embedded in a longer identifier (`build-all` does not satisfy `build`) — in every doc that must carry it. |
| `ci-runners` | *(opt-in)* every `<!-- ci-runners: ... -->` marker in governed prose (fenced code and inline code spans exempt — a quoted marker is a mention, not a declaration) lists exactly the runners `ci.runners` declares; a declared runner set with no marker anywhere is flagged, and so is a marker without a declared set. |
| `neutrality` | deny-listed words in prose (fenced code blocks — backtick or `~~~`, closed by the same character — and inline code spans are exempt), a built-in harness deny list, non-allowlisted URL hosts, *(opt-in)* IPv4 literals / single-machine paths, and unclosed code fences (flagged at the opening fence line; the remainder then reads as code, and the finding announces the skipped scan). |
| `line-limit` | per-file maximum line counts (e.g. `AGENTS.md`). |
| `entrypoint` | declared entry points exist; `.py` ones byte-compile. |
| `doc-presence` | every declared doc path exists. |

A line carrying the marker `agentic-gate: allow` has its content skipped by
the text scans, so rule/spec docs can quote a bad example on purpose. The
marker exempts content only — a fence line carrying it still opens or closes
a code block for every check. See
[`checker/config.example.json`](checker/config.example.json) for every knob.

## Playbooks

Alongside the doc contract, [`playbooks/`](playbooks/) holds a small set of
**harness-neutral collaboration playbooks** — canonical rules any collaborator
(human or agent, in any tool) can read directly as a rules file. They are
**optional and policy-overridable**: a repo's own hooks, review canon, or
`AGENTS.md` rules always take precedence.

| Playbook | What it covers |
| --- | --- |
| [`COMMIT-MESSAGES.md`](playbooks/COMMIT-MESSAGES.md) | A Conventional-Commits variant: type table with build/ci/chore adjudications, an optional on-demand ticket, and scope rules — deferring to a local commit-msg hook. |
| [`TWO-AXIS-REVIEW.md`](playbooks/TWO-AXIS-REVIEW.md) | Dual-axis review — Standards (written right) and Spec (meets the ticket) audited on independent axes that never cross-rank. |
| [`REVIEW-RESPONSE.md`](playbooks/REVIEW-RESPONSE.md) | Discipline for the author answering review feedback: verify before implementing, no sycophantic openers, push back with evidence. |
| [`DOC-LINTER.md`](playbooks/DOC-LINTER.md) | Lint agent-facing documents for ambiguity — terminology drift, passive voice, hedge words, stacked negations, structure — with rules adapted from ASD-STE100 Simplified Technical English. [`playbooks/scripts/doc_lint.py`](playbooks/scripts/doc_lint.py) decides the mechanical rules and prints the ones it leaves to the reader. |
| [`OKF-DOC-STYLE.md`](playbooks/OKF-DOC-STYLE.md) | Author or convert a knowledge corpus into Open Knowledge Format (OKF) v0.2 — bundle layout, frontmatter families (provenance, trust, lifecycle, attested computation), actor and path conventions, index/log files, and a conformance checklist. The playbook stays project-neutral and names no host; the authoritative OKF v0.2 source is supplied by local repository configuration. |

## Install as Claude Code plugins

This repo is also a **Claude Code plugin marketplace**. Once it is on GitHub,
add the marketplace and install any subset of the twelve plugins — each is
independent and optional:

```
/plugin marketplace add madcatone/agentic-mode
/plugin install agentic-bootstrap@agentic-mode
/plugin install gcm@agentic-mode
/plugin install two-axis-review@agentic-mode
/plugin install review-response@agentic-mode
/plugin install doc-linter@agentic-mode
/plugin install okf-doc-style@agentic-mode
/plugin install fable5@agentic-mode
/plugin install commander@agentic-mode
/plugin install idea-to-spec@agentic-mode
/plugin install pstack@agentic-mode
/plugin install team-kit@agentic-mode
/plugin install global-claude@agentic-mode
```

| Plugin | Installs | Canonical source |
| --- | --- | --- |
| `agentic-bootstrap` | The doc-contract bootstrapper skill (runs the RUNBOOK). | `RUNBOOK.md` + `doctrine/BOOTSTRAP-CORE.md` + `templates/` + `checker/` + `tests/check_template_renders.py` (vendored) |
| `gcm` | Commit-message convention skill. | [`playbooks/COMMIT-MESSAGES.md`](playbooks/COMMIT-MESSAGES.md) |
| `two-axis-review` | Dual-axis review skill. | [`playbooks/TWO-AXIS-REVIEW.md`](playbooks/TWO-AXIS-REVIEW.md) |
| `review-response` | Review-response discipline skill. | [`playbooks/REVIEW-RESPONSE.md`](playbooks/REVIEW-RESPONSE.md) |
| `doc-linter` | Agent-facing document linter skill. | [`playbooks/DOC-LINTER.md`](playbooks/DOC-LINTER.md) |
| `okf-doc-style` | OKF v0.2 knowledge-bundle authoring + lint skill. | [`playbooks/OKF-DOC-STYLE.md`](playbooks/OKF-DOC-STYLE.md) |
| `fable5` | Commander-mode operating discipline + the strong-model founding prompt. | The plugin directory itself (self-canonical) |
| `commander` | The runnable per-repo dispatch-and-score loop: constitution, report protocol, task template, dispatch + scoring scripts, ledger scaffold. | The plugin directory itself (self-canonical) |
| `idea-to-spec` | The spec-synthesizer skill: one-round batch interview, three-level size triage, 12-section SPEC template. | The plugin directory itself (self-canonical) |
| `pstack` | Forty-five third-party engineering skills under MIT: 24 design/execution principles plus 21 workflow skills (architect, arena, benchmark-checklist, blast-radius, create-formal-verification-skill, create-verification-skill, figure-it-out, in-your-own-words, interrogate, ketchup, ketchup-video, maintain-formal-verification-skill, maintain-verification-skill, poteto-help, reframe, sharpen, statechart, tdd, technical-writing, typescript-best-practices, unslop). | The plugin directory itself (self-canonical; third-party under MIT) |
| `team-kit` | The four-role worker kit: observer (pure dispatcher), coder (implementation under a SubagentStop verify gate), reviewer (dual-axis read-only review), fortify (security pre-check) — plus four methodology skills: run-prompt-evals (blinded ablation close-out for instruction text), design-principles (a committed principles vault: earning, steering, pruning), project-goals (a goal ledger: falsifiable predicate, runnable measure, dated reading, named limiter, with goals_check.py), and empirical-research (examine new ideas by running, grounded in the principles vault and the goal ledger); the team-rules canon, hook scripts, and the state contract. | The plugin directory itself (self-canonical; see its STATE-CONTRACT.md) |
| `global-claude` | Check or seed the user-global Claude Code instruction file (`~/.claude/CLAUDE.md`, or `$CLAUDE_CONFIG_DIR/CLAUDE.md` when that variable is set). Invoke with `/global-claude`. | The plugin directory itself (self-canonical) |

The commit/review conventions differ from team to team, which is why they are
optional plugins and policy-overridable playbooks rather than part of the core.
Each of those plugins vendors a self-contained copy of its canonical source; see
[`adapters/claude-code/README.md`](adapters/claude-code/README.md) for the
vendoring + anti-drift sync.

`fable5`, `commander`, `idea-to-spec`, `pstack`, `team-kit`, and `global-claude` are the
exceptions: all six have **no harness-neutral playbook counterpart**. `fable5` governs how you operate a
*session* (the main model as advisor/dispatcher, subagent tiers, output written
into a per-user config home); `commander` ships the runnable per-repo instance of
that same doctrine (a constitution plus dispatch/scoring scripts a subagent CLI
drives); `idea-to-spec` is an interactive authoring workflow that produces one
project's SPEC, so its canon is the skill procedure itself rather than a rules
document a reader could apply by hand. `pstack` is a third-party skill pack — 45
engineering skills ported under MIT from an external collection, attribution in
its `THIRD-PARTY-NOTICE.md` — so its canon is the imported collection itself.
`team-kit` is a four-role worker kit (dispatcher plus gated workers) whose canon
is the kit itself — rules, skills, state contract, and hook scripts live together
in its plugin directory. `global-claude` checks the user-global Claude Code
instruction file and, when that file is missing, offers a short global-scope
starter or a one-line pointer at an existing global AGENTS.md; it writes only
after an explicit yes. None of the six is a repo document
contract, so none can live in the neutral core. Their **plugin directories are
their own canon**: nothing is vendored into them and they are not part of the
`sync_plugins.py` sync.

## Install as skills in any agent (`npx skills`)

The same skills install into **any agent the open skills CLI supports** —
not just Claude Code — because that CLI reads
[`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json) and follows
each plugin's `source` to its conventional `skills/` directory. There is no
second manifest to maintain: the plugin directories are the only source of truth.

```bash
npx skills add madcatone/agentic-mode --list          # see all the skills
npx skills add madcatone/agentic-mode                 # pick interactively
npx skills add madcatone/agentic-mode --skill commander --skill doc-linter
npx skills add madcatone/agentic-mode --all           # every skill, every agent
```

Useful flags: `-a <agent>` targets one agent (repeatable), `-g` installs at user
level instead of project level, and `--copy` writes real files instead of
symlinks. A project-level install records what it added in `skills-lock.json`.

Skills that ship supporting files (`commander`'s scripts and reference docs,
`agentic-bootstrap`'s checker, templates, RUNBOOK, and render check, `global-claude`'s
detector and starter template) are installed whole —
their subdirectories come along.

> **Constraint for contributors.** Because these directories get copied into
> other agents' skill folders, every `SKILL.md` and every file it references must
> resolve by paths **relative to its own skill directory**. A harness-injected
> variable such as `${CLAUDE_PLUGIN_ROOT}`, or an absolute path, breaks the
> install everywhere except Claude Code. See [`AGENTS.md`](AGENTS.md).

## pstack skills added in the 0.15.48 resync

Nine workflow skills joined the existing 36. The full rules, an example
session, and the analysis for each one are in
[`adapters/claude-code/plugins/pstack/docs/new-skills.md`](adapters/claude-code/plugins/pstack/docs/new-skills.md)
(Traditional Chinese:
[`new-skills-zh.md`](adapters/claude-code/plugins/pstack/docs/new-skills-zh.md)).
Upstream commit `9e278fe4d4ecd8bfe98b1b79bf4be662efb338cc`. Local plugin
version 1.1.0.

| Skill | What it enforces, and where it stops | How to run it | When to use it, and the trap |
| --- | --- | --- | --- |
| `in-your-own-words` | Restate the goal and the problem. Stop there. | `/in-your-own-words` on a long ask. Output is the restatement `interrogate` uses as intent. | Start of a messy thread. Trap: treating the restatement as permission to start work. |
| `sharpen` | Four points (what a specialist would add, the raw material, the methods, the outside check), then a rewritten prompt that prototypes experiment-settled choices. Do not do the task. | `/sharpen` on the prompt you were about to send. | Before a non-trivial prompt. Trap: adding features instead of depth. |
| `reframe` | If the description could be two or three problems, list them with the sign that tells them apart, then 8–12 checked terms, 2–3 neighboring fields, and a rewritten description. Cut any citation you did not open. | `/reframe` on your description plus the files. | Before design, when the everyday words could name two objects. Trap: a rewrite that adds scope. |
| `ketchup` | Read-only catch-up since your last message in this chat, under 100 words plus pictures you already have, and every call that waits on you. Invent no call and no screenshot. | `/ketchup`. Output: opening sentence, pictures, one spoken line per request, action items with a pick, evidence, and risk. | When you return to a long chat. Trap: marking done a thing that still waits on you. |
| `ketchup-video` | Same window and action items as `ketchup`, shown as a silent slide video (at most 10 slides, ten-word subtitles, holds checked on the rendered frames). | `/ketchup-video`. If no slide-to-video tool exists, the reply names the missing tool and falls back to the `ketchup` text. | When the chat already has something to point at. Trap: a screen recording, or a subtitle that covers the slide. |
| `poteto-help` | Answer which shipped skill fits. One prompt, one link. Do not start the work. The catalog is the 45 skills in this pack. | `/poteto-help` with a question, not a task. | When you do not know the slash name. Trap: recommending a skill this pack does not ship. |
| `create-formal-verification-skill` | Verify one high-cost, rarely-tested property and leave a project-local skill that has been run on a scratch break. Do not weaken the property. A TLA+ result is read with `statechart`. | `/create-formal-verification-skill`, or "prove this invariant". | Races, retries, parsers, unsafe code. Trap: a check that has never been seen to fail. |
| `maintain-formal-verification-skill` | After later commits, class drift versus bugs. Outcomes: in sync, updated, bug, blocked. Edit the verification only. Move the sync commit only for a check you brought back. | `/maintain-formal-verification-skill` after merges in covered code. | When a stale model would still pass. Trap: editing product code in the same pass. |
| `statechart` | Draw a TLA+ model as a Mermaid statechart and report the shortest path to each broken rule. Scratch folder outside the repo. Chart stays at 20 arrows or fewer. | `/statechart`. First run installs TLC and Java and needs a network. | Product flows and models from the formal skill. Trap: merging two broken rules into one state. |

## Repo map

| Path | What it is |
| --- | --- |
| [`RUNBOOK.md`](RUNBOOK.md) | The single executable protocol — bootstrap/adopt, Phases A–D, hard rules. Start here. |
| [`doctrine/BOOTSTRAP-CORE.md`](doctrine/BOOTSTRAP-CORE.md) | The doctrine: why the layers exist, the ID discipline, append-only rules, precedence, adoption profiles. |
| [`doctrine/FIELD-NOTES.md`](doctrine/FIELD-NOTES.md) | Field lessons from the origin project that shaped the doctrine. |
| [`checker/`](checker/) | The config-driven checker and an annotated example config. |
| [`templates/`](templates/) | The fill-in skeletons for every generated doc + CI files. |
| [`playbooks/`](playbooks/) | Harness-neutral collaboration canon (commit messages, two-axis review, review response, doc linting, OKF doc style) — optional, local rules override. |
| [`NORMALIZATION.md`](NORMALIZATION.md) | The audience-split retrofit guide: reshape any repo's README.md and AGENTS.md/CLAUDE.md into human-facing vs machine-facing contracts — criteria table, 7-step workflow with a backup gate, verification checklist. |
| [`adapters/`](adapters/) | Harness-specific packaging (Claude Code plugins + marketplace). |
| [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json) | The Claude Code plugin marketplace manifest. |
| [`scripts/sync_plugins.py`](scripts/sync_plugins.py) | One-way vendoring sync (canon → plugins) with a `--check` drift gate. |
| [`examples/minimal-cli/`](examples/minimal-cli/) | A complete worked example that passes the checker. |
| [`AGENTS.md`](AGENTS.md) | This repo's own contract (it dogfoods the methodology). |

## Adapters

The core (doctrine, RUNBOOK, templates, checker) is **harness-neutral** — it never
names a specific agent product, model, or proprietary tool. (The checker's built-in
harness deny-list is itself a list of harness names — that is detection data, not
prose; the iron rule governs document text.) Harness-specific
packaging lives only under [`adapters/`](adapters/). The sole root exception
is [`CLAUDE.md`](CLAUDE.md): the one-line pointer `See @AGENTS.md` (an import
of this repo's contract, not a second copy of the rules):

- [`adapters/claude-code/`](adapters/claude-code/) — a Claude Code plugin
  marketplace: the `agentic-bootstrap` toolkit, the five playbooks, and the
  self-canonical `fable5` commander-mode discipline, `commander`
  dispatch-and-score loop, `idea-to-spec` spec synthesizer, `pstack`
  third-party engineering-skill pack (45 skills under MIT), `team-kit`
  four-role worker kit, and `global-claude` global instruction-file check packaged as
  optional, independently installable plugins (see
  [its README](adapters/claude-code/README.md) and [Install as Claude Code
  plugins](#install-as-claude-code-plugins) above).
  - Alongside the plugins, [`adapters/claude-code/dispatch/`](adapters/claude-code/dispatch/)
    ships a dated snapshot of the origin machine's `~/.claude/` commander-mode
    dispatch system (rule files + subagent definitions) as a directly installable
    kit — the evolved counterpart to the `fable5` founding prompt (see [its
    README](adapters/claude-code/dispatch/README.md)).

Harnesses that consume the open [`AGENTS.md`](AGENTS.md) standard directly —
Codex, Cursor, and the like — **need no dedicated adapter**: the repo-root
`AGENTS.md` that Phase B generates *is* the adapter. Add a new adapter only for
a harness that needs a dedicated mechanism (like the Claude Code plugins/skills
above).

Each adapter is thin: it points at (or vendors) the canonical core and resolves
paths to it. Do not fork the doctrine.

## Canonical source

This repository is the canonical source of the agentic-mode methodology. When you
vendor it downstream (a plugin, a subtree), sync **from here** and do not
hand-edit the vendored `doctrine/`, `templates/`, `checker/`, or render check — a downstream
edit that never flows back becomes silent drift. If a downstream repo needs a new
capability, add it here first, then re-sync.

## License

[MIT](LICENSE) — © agentic-mode contributors.
