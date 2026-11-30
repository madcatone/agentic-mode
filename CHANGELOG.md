# Changelog

All notable changes to the agentic-mode toolkit. Versions track the
`agentic-bootstrap` plugin version and the git tags on `main`. The date is
the tag date.

## [Unreleased]

## [1.4.0] — 2026-12-01

### Added

- `global-claude` plugin (self-canonical, under
  `adapters/claude-code/plugins/global-claude`): one skill that checks the
  user-global Claude Code instruction file (`~/.claude/CLAUDE.md`, or
  `$CLAUDE_CONFIG_DIR/CLAUDE.md` when that variable is set). A missing file
  is shown as a short global-scope starter, or as a one-line `See @` pointer
  when `~/.agents/AGENTS.md` or `~/.codex/AGENTS.md` already exists, and is
  written only after an explicit yes. An existing file is reviewed and edited
  only when the user approves a diff. `scripts/detect_global_claude.py` is a
  read-only standard-library detector with `--selftest`.
- Doc-set profiles (Lite, Standard, Full). RUNBOOK question 2 asks for the
  profile, and Phase B follows it. Five templates (AGENTIC-MODE, AGENTS,
  README, REQUIREMENTS, SELF-TEST) carry guarded regions,
  `{{IF <PLACEHOLDER>}} ... {{ELSE}} ... {{END IF}}`, for a doc the profile
  leaves out. The doctrine section "Conditional Text in Templates" is the
  only source of the syntax. RUNBOOK gains "Upgrading the doc-set profile".
- Template render check, `tests/check_template_renders.py`. It renders the
  11 Markdown templates under `templates/` in the eight states of the three
  optional docs. It checks that every guarded region closes. It also checks
  that an optional path stays inside the first branch of its own region.
  With `--target` it proves the regions of a rendered target. It is a
  Development Command and a CI step. The `agentic-bootstrap` plugin ships it
  as `scripts/check_template_renders.py`, so a target upgraded through the
  plugin can run `--target`. RUNBOOK "Upgrading the doc-set profile" step 4
  points at it.
- README parity gate, `tests/check_readme_parity.py`. It pairs the sections
  and units of `README.md` and `README-ZH.md` and compares inline code, link
  targets, numbers, acronyms, HTML tags, fenced code, the anchors of section
  titles, and the section an in-page link lands in. It is a Development
  Command and a CI step. It cannot see a mistranslation that keeps every
  anchor, so the wording still needs a read-back.
- A target with no entry point, such as a `docs-only` repo that is pages
  only. Phase A question 6 answers `none` and `checks.entrypoints` is empty.
  Each REQUIREMENTS row is one promise a page makes to the reader. RUNBOOK,
  doctrine, VALIDATION, and the templates state the shape. The config schema
  and the checker are unchanged.
- Checker: opt-in `checks.require_resident_docs`, off by default. When it
  is on, `docs.index`, `docs.readme`, and `docs.agents` must be paths and
  `SELF-TEST.md` must sit beside the config. The fire demos grow from 48 to
  57.

### Fixed

- `global-claude` keeps a symlinked `~/.agents` as the preferred path
  (a link to `~/.codex` still imports as `../.agents/AGENTS.md`). A
  `See @~user/...` token whose account cannot be expanded is reported as
  `unresolved` instead of crashing. The skill states every pointer-target
  status, including `broken_symlink` and `unreadable`, and judges write
  and apply approval in the conversation language.
- The two sweep commands in `AGENTS.md` failed in zsh. They stored the exit
  code in `status`, which zsh makes read-only. They use `rc` now, in seven
  places, CI included.
- A bootstrap, an Adopt, or a profile upgrade that follows RUNBOOK,
  doctrine, and templates literally no longer needs guesses. Every gate
  clause says where it runs. Phase A states what goes into the config.
  Phase B has six general rules, for placeholders, sample rows, bilingual
  rendering, template comments, and gate timing. The read-back is Phase C
  step 5 and may be recorded as not run.

### Changed

- `pstack` plugin 1.1.0: resynced the 36 shipped skills to upstream
  `cursor/plugins` path `pstack/` at
  `9e278fe4d4ecd8bfe98b1b79bf4be662efb338cc` (upstream 0.15.48), and ported
  nine more (poteto-help, ketchup, in-your-own-words, sharpen,
  create-formal-verification-skill, maintain-formal-verification-skill,
  statechart, ketchup-video, reframe). The pack is 45 skills. Operator
  guides: `adapters/claude-code/plugins/pstack/docs/new-skills.md` and
  `new-skills-zh.md`. Fourteen upstream skills stay omitted; see
  `THIRD-PARTY-NOTICE.md`.
- The root `AGENTS.md` is split. The Claude Code plugin, the marketplace,
  `scripts/sync_plugins.py`, vendoring, and team-kit guidance moved to
  `adapters/claude-code/AGENTS.md`. The root file keeps Development
  Commands, Change Flow, Sign-Off, and Stop-and-Ask. It gains the Sign-Off
  rule that code wins over a stale instruction file. Root `CLAUDE.md` is
  the one-line import of `AGENTS.md`, and the harness-neutral-core bullet
  records it as the one exception.
- This repo's `agentic-mode/config.json` runs the checker on the repo
  itself. The checks are the `AGENTS.md` line limit, command-consistency
  for every Development Command, entrypoint existence, and harness
  neutrality on `AGENTS.md`.
- Templates. Seven Markdown templates that had no marker carry
  `Template-Source`, so all 11 have one. The VALIDATION block template's
  slots are plain words. Instructions for the renderer sit in comments,
  commands use `python3`, and the index doctrine pointer uses
  `{{TOOLKIT_LOCATION}}`. Every marked template carries a new version.
  `examples/minimal-cli` is re-ported from them.
- RUNBOOK and the worked example follow the code again. Three stale
  sentences are corrected. They cover the checker's scan scope, where the
  CI gate sits, and whether a config may be `null`. The example's index,
  SELF-TEST, and WORKFLOW are re-ported from the v2 templates. The upgrade
  procedure covers every file with a `Template-Source` marker.
- `README.md` gains three conditions that `README-ZH.md` already stated,
  because each one matches the plugin's code. `README-ZH.md` fixes its
  mistranslations and uses one wording for each of 22 recurring terms.

## [1.3.0] — 2026-11-18

### Added
- AGENTIC-MODE template: **Canonical Questions** section — the seed list of
  questions a zero-context reviewer must answer cold now has a skeleton in the
  resident index. SELF-TEST §D always pointed at "the resident index lists N
  canonical questions" but no template ever carried that section; one adopter
  built it by hand from the pointer, proving the demand. The section is now
  canonical, and SELF-TEST consumes it instead of duplicating a list.
- `Template-Source` markers for AGENTIC-MODE and SELF-TEST (@v2). These two
  resident files were previously untrackable generations — only WORKFLOW
  carried a marker — so an upgrade could not cite the base it ported from.
- **Rendering-language rule** (doctrine "Rendering Language and Canonical
  Headings" + RUNBOOK Phase B + bootstrap skill directive): body prose renders
  in the target repo's language; section headings stay canonical English.
  Root cause of the divergence found across adopters: nothing told the
  bootstrapping agent that headings are cross-repo anchors, so three ad-hoc
  heading translations appeared in one week and no cross-repo instruction
  could resolve by name.

### Changed
- SELF-TEST template §D: the embedded five-question example list is removed;
  the probe consumes the index's Canonical Questions section (one list, one
  home — two copies could drift independently).

## [1.2.0] — 2026-11-12

### Added
- RUNBOOK: "Upgrading an adopted repo to a newer toolkit version" — the
  fourth lifecycle stage (bootstrap → adopt → upgrade → release) now has a
  documented procedure: read the checker delta against the tag before
  swapping, swap verbatim (a new check firing is the upgrade working — fix
  the docs, not the checker), re-port WORKFLOW templates only at declared
  substitution points, record the upgrade like any change.
- Doctrine: FIELD-NOTES lessons 7-8 promoted into `BOOTSTRAP-CORE.md` —
  verification procedures live in scripts, not prose; docs record the
  verification action, not the status name (one paragraph in Per-Feature
  Validation, two Anti-Patterns rows).

### Changed
- WORKFLOW-github template: retired the stale "NEW — not yet battle-tested"
  status note; the variant is field-proven (validated end-to-end in a real
  adoption through multiple tagged releases, including a CI-runner
  migration).

## [1.1.1] — 2026-11-12

### Fixed
- `ci-runners` scan now exempts inline code spans — a marker quoted in
  backticks (docs explaining the syntax) is a mention, not a declaration.
  Found by the first real adopter within the hour of 1.1.0 shipping; same
  exemption principle the neutrality check already applies. New fire-demo
  `m5` proves a quoted marker stays clean while the real declaration gates.

## [1.1.0] — 2026-11-12

First tagged release.

### Added
- Checker: opt-in `ci-runners` gate — `<!-- ci-runners: ... -->` markers in
  governed prose must match config `ci.runners` exactly; a declared set with
  no marker, and a marker with no declared set, both fire. Fenced code and
  inline code spans are exempt. Config schema gains the optional
  `ci.runners` string list.
- WORKFLOW templates v2: one-line runner declaration whose marker the gate
  verifies (config is the single source of truth), and §11 release checklist
  (inventory → release branch → prepare commit → squash merge → tag → verify
  the deployed artifact via script → back-merge → optional read-back probe →
  post-merge evidence backfill).
- VALIDATION template: post-merge evidence clause — the only declared
  exception to append-only (Status subsection only, must cite the original
  PR/MR).
- SELF-TEST template: zero-context read-back probe cadence now includes
  release tags.
- doctrine/FIELD-NOTES: lessons 7 (encode verification procedures as
  scripts, not prose) and 8 (docs record how to verify, not what a status is
  called), distilled from a CI-migration field-notes cycle.

All distilled from the 2026-11-11 CI-migration field notes: eight
verification-layer breadcrumbs, none caught by the structural gate, each
mapped to a mechanism (gate check, template clause, doctrine, or script
encoding).
