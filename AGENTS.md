# AGENTS.md — agentic-mode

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

- Byte-compile the prompt-eval scorecard and run its selftest (must exit 0):

```bash
python3 -m py_compile adapters/claude-code/plugins/team-kit/skills/run-prompt-evals/scripts/scorecard.py && python3 adapters/claude-code/plugins/team-kit/skills/run-prompt-evals/scripts/scorecard.py --selftest
```

- Byte-compile the goal-ledger checker and run its selftest (must exit 0):

```bash
python3 -m py_compile adapters/claude-code/plugins/team-kit/skills/project-goals/scripts/goals_check.py && python3 adapters/claude-code/plugins/team-kit/skills/project-goals/scripts/goals_check.py --selftest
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


## Done

Every command above exits 0 on your change; the fire-demo suites prove new checks fire.
