# CosmosSkills

Reusable agent workflow skills, shared policy (`claude/CLAUDE.md`, refs under `claude/`), and deterministic validators (`workflow/`, `tooling/`).
Skill-specific contracts live in their skills. Structure checks alone never prove quality or speed gains.

## Commands

- Validate catalog & links: `python3 scripts/validate-skills.py`
- Run test suite: `python3 scripts/run-tests.py --jobs 1`
- Shell guardrails corpus: `python3 tooling/shell-guardrails/run_corpus.py tooling/shell-guardrails/scripts/guard-shell.py --platform unix`

