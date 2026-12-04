# AGENTS.md — agentic-mode

Repo facts and the human/agent co-operation contract for this repository. This
repo *is* the agentic-mode methodology, so it dogfoods its own rules. It states
*what is true here* and *what "done" requires*; it does not tell you which tool,
model, or dispatch to use. Read [`README.md`](README.md) first, then this.

## Project Scope

- The canonical source of the agentic-mode documentation contract: doctrine, an
  executable RUNBOOK, document templates, a config-driven checker, harness
  adapters, and a worked example.
- **Harness-neutral core (iron rule).** Nothing in `doctrine/`, `RUNBOOK.md`,
  `templates/`, or `checker/` may name a specific agent product, model, or
  proprietary tool. (The checker's built-in `HARNESS_DENY_WORDS` list is itself a
  list of harness names — detection data, not prose; this rule governs document
  text.) Harness-specific content lives under `adapters/`. The one exception is
  root `CLAUDE.md`: a single import line (`@AGENTS.md`) so a session that
  autoloads that filename receives this contract, with no second copy of the rules.
- **Project-neutral.** No hardcoded brands, hosts, IP literals, or absolute
  machine paths anywhere. The worked example uses a fictional project.
- **Portable skills (iron rule).** Every `SKILL.md` under
  `adapters/claude-code/plugins/*/skills/` and every file it references must
  resolve by paths **relative to its own skill directory**. Never use a
  harness-injected variable (`${CLAUDE_PLUGIN_ROOT}` and the like) or an absolute
  path: the open skills CLI installs these same directories into other agents'
  skill folders, where such a variable is undefined. See Development Commands for
  the check. Adapter operational detail lives in `adapters/claude-code/AGENTS.md`.
- **Hard-metric exemptions.** The checker intentionally exceeds normal
  per-file line limits because Phase C copies it whole as a zero-dependency
  drop-in. `templates/` intentionally exceeds normal per-directory file-count
  limits because the toolkit/RUNBOOK selects its files by document role,
  project type, and CI platform, and the plugin vendors the directory
  verbatim. `tests/review-evals/score_review.py` intentionally exceeds normal
  per-file line limits for the same reason as the checker: a zero-dependency
  drop-in (pure stdlib, `--selftest`) consumed whole by the eval demo runner.
  Do not split any of these without changing that distribution contract.

## Key Files

- `README.md` / `README-ZH.md`: onboarding (English / Traditional Chinese).
- `RUNBOOK.md`: the single executable protocol (bootstrap/adopt, Phases A–D).
- `checker/check_agentic_docs.py` and `checker/config.example.json`: the gate
  and every knob. This repo's own gate config is `agentic-mode/config.json`.
- `adapters/claude-code/AGENTS.md`: adapter contract (plugins, marketplace,
  vendoring, team-kit).
- `examples/minimal-cli/`: a complete contract that passes the checker.

Doctrine and templates are reached from `RUNBOOK.md`. Playbooks are reached from `README.md`. The test suites are the commands below.

## Development Commands

- Byte-compile the checker:

```bash
python3 -m py_compile checker/check_agentic_docs.py
```

- Run the gate on this repo (must exit 0). It enforces this file's line limit,
  these commands, and the entry points in `agentic-mode/config.json`.
  `docs.requirements` and `docs.validation` alias this file — the checker
  requires those keys, and this repo has no separate layer for them:

```bash
python3 checker/check_agentic_docs.py --config agentic-mode/config.json
```

- Run the gate on the worked example (must exit 0):

```bash
python3 checker/check_agentic_docs.py --config examples/minimal-cli/agentic-mode/config.json --root examples/minimal-cli
```

- Run the checker fire-demo, review-eval, and sync fire-demo suites, one command per line (each must exit 0):

```bash
sh tests/run_fire_demos.sh
sh tests/run_review_eval_demos.sh
sh tests/run_sync_demos.sh
```

- Run the team-kit plugin eng tests (must exit 0; requires `jq` on PATH):

```bash
sh adapters/claude-code/plugins/team-kit/eng/tests/run-tests.sh
```

- Byte-compile the global instruction-file detector and run its selftest (must exit 0):

```bash
python3 -m py_compile adapters/claude-code/plugins/global-claude/skills/global-claude/scripts/detect_global_claude.py && python3 adapters/claude-code/plugins/global-claude/skills/global-claude/scripts/detect_global_claude.py --selftest
```

- Sweep for leftover template placeholders in the example (prints `clean` and exits 0 only when grep exits 1; a match or a grep error fails):

```bash
rc=0; grep -rn '{{' examples/minimal-cli || rc=$?; if [ "$rc" -eq 1 ]; then echo clean; elif [ "$rc" -eq 0 ]; then echo FOUND; exit 1; else echo "grep error: exit ${rc}"; exit "$rc"; fi
```

- Render every Markdown template under all eight states of the three optional docs, prove the worked example's regions, and inject the faults the check must refuse (must exit 0):

```bash
python3 tests/check_template_renders.py --selftest && python3 tests/check_template_renders.py
```

- Check that `README.md` and `README-ZH.md` carry the same structure, numbers,
  names, paths, links, and code (must exit 0). It cannot see a mistranslation
  that keeps every anchor, so the wording still needs a read-back:

```bash
python3 tests/check_readme_parity.py --selftest && python3 tests/check_readme_parity.py
```

- Byte-compile the doc linter and lint its own playbook (must exit 0):

```bash
python3 -m py_compile playbooks/scripts/doc_lint.py
cd playbooks && python3 scripts/doc_lint.py DOC-LINTER.md
```

- Byte-compile the OKF linter and run its selftest (must exit 0):

```bash
python3 -m py_compile playbooks/scripts/okf_parse.py playbooks/scripts/okf_lint.py playbooks/scripts/okf_selftest.py
python3 playbooks/scripts/okf_lint.py --selftest
```

- Verify the plugin vendored copies are in sync with the canon (must exit 0):

```bash
python3 scripts/sync_plugins.py --check
```

- Validate the marketplace + plugin manifests parse, and prove the skills carry no harness-injected path variable (the sweep prints `clean` and exits 0 only when grep exits 1; a match or a grep error fails):

```bash
python3 -m json.tool .claude-plugin/marketplace.json >/dev/null && echo ok
rc=0; grep -rn 'PLUGIN_ROOT' adapters/claude-code/plugins || rc=$?; if [ "$rc" -eq 1 ]; then echo clean; elif [ "$rc" -eq 0 ]; then echo FOUND; exit 1; else echo "grep error: exit ${rc}"; exit "$rc"; fi
```

## Change Flow (What "Done" Requires)

1. Code / doctrine / template edited.
2. If the checker's behavior changed, `checker/config.example.json` and the
   checker's module docstring are updated to match.
3. If the doc-set changed, the templates and `RUNBOOK.md`'s layout stay in sync
   (the config schema lives once — `checker/config.example.json` + checker docstring).
4. The worked example still passes the gate, and this repo's own gate
   (`agentic-mode/config.json`) exits 0 (see Development Commands).
5. If a `playbooks/` file, `tests/check_template_renders.py`, or a vendored core
   file (`RUNBOOK.md`, `doctrine/BOOTSTRAP-CORE.md`, `templates/`, `checker/`)
   changed, `python3 scripts/sync_plugins.py` was run so the plugin copies
   match, and `--check` exits 0. Never hand-edit a vendored copy under
   `adapters/claude-code/plugins/`. (Exception: the `fable5`, `commander`,
   `idea-to-spec`, `pstack`, `team-kit`, and `global-claude` plugins are
   self-canonical — not vendored and not in the sync MANIFEST — so their
   files are edited in place. See `adapters/claude-code/AGENTS.md`.)
6. `README.md` and `README-ZH.md` stay information-equivalent when either changes.

## Sign-Off Points

- The author does not sign off their own completion claim on asserted evidence.
  Completion is proven by the checker's objective output or a fresh-context
  read-back — not by "looks fine."
- A change to the checker must ship with both a passing example run and a
  demonstration that the new/changed check fires when violated; the fire-demo
  suite (`tests/run_fire_demos.sh`) provides this demonstration mechanically.
- **Code wins over a stale instruction file.** When an instruction file (this
  file, a playbook, a template, an adapter contract, or a guide) disagrees
  with existing code or with a command that actually runs, follow the code and
  report each mismatch in the final reply. Do not silently rewrite working
  code to match the stale doc. Updating the doc is the normal fix; changing
  the code still follows Change Flow.

## Stop-and-Ask (do NOT proceed silently)

Stop and ask a human before any of these, even if permissions allow it:

- Changing the `config.json` **schema** (breaks every downstream repo's config).
- Adding a harness name into the neutral core (`doctrine/`, `RUNBOOK.md`,
  `templates/`, `checker/`) — it belongs in `adapters/`.
- **Irreversible deletion** of files or history; force-pushing; publishing.
- **CI / release configuration** changes, or anything touching credentials.
- A user premise the evidence contradicts — report the evidence first, then
  stop. A doc-vs-code mismatch follows Sign-Off (follow the code, report it).

## Change-Flow Boundary (defer to WORKFLOW)

- Move changes through review per your platform's workflow. **Boundary test:** if
  a rule names a platform CLI or a platform-specific comment style, it belongs in
  a WORKFLOW doc/adapter, not here.

## Git Hygiene

- Do not commit `__pycache__/`, `.venv/`, or the example's runtime `tasks.json`.
- Explicit file staging; never commit secrets or `.env` values.
- Never push directly to `main` — open a merge/pull request instead.
