# Artifact Format

The single source of truth for the engineering artifacts the skills produce and consume. Skills
reference this document instead of restating schemas; `feature_doc.py` parses the `FEATURE.md`
contract sections for `spec/scripts/spec-review.py`.

Shared helpers (`feature_doc.py`, `test-governance.py`, `TEST-POLICY.md`, this file) sit one
directory above every skill; skills reference them as `../<name>`. Path text resolves `..` against
the loading skill's directory: through an installed skill link it stays at the shared skills root
instead of traversing the physical link target. A tooling skill reads them from the sibling
`workflow/` tree in the source checkout; installed roots merge both trees.

Frontmatter is YAML between `---` fences at the very top of a file. The human-readable body is
Chinese, per CLAUDE.md §1.

## Naming & location conventions

| Tier | Lives at | What belongs here | Test |
|---|---|---|---|
| **Project-level singletons** | repo **root** | `CONTEXT.md` | one per repo, true project-wide |
| **Long-lived series docs** | `docs/` | `adr/`, `agents/` | kept long-term, humans read them, grows file-by-file |
| **Feature-local work state** | `.scratch/<feat>/` | `FEATURE.md`, `runs/`, `reviews/`, `evidence/` | tracked in Git with the code when cross-session; referenced evidence is retained; `*.lock` files are disposable |
| **Repo-local logs & scratch** | `.scratch/` | `acceptance-log.md` (durable rework/acceptance log); `tmp/` (gitignored throwaway files & HTML previews) | `acceptance-log.md` is retained; `.scratch/tmp/` is disposable |

The more project-wide and long-lived an artifact is, the closer to root it lives. ALL-CAPS names a
singleton landmark (`CONTEXT.md`, `FEATURE.md`); kebab-case names a series member
(`adr/NNNN-slug.md`). A `.scratch` path alone never makes a referenced proof or pending review
disposable.

## Project knowledge — no map file

Structure (layering, data flow, how an area works) is read from the code when the task needs it:
inline for one area (explicit `/show` when the user asks for a walkthrough), or a read-only
subagent for a broad one. It is not persisted.

**Two-axis test (what earns a persisted line).** A fact earns a durable line only when both hold:
it cannot be recovered by `rg` or reading the configuration, and it bites when missed (a past
incident or a plausible next mistake). Locations, exports, caller lists and import graphs fail the
first axis. A fact that passes moves to the highest rung that enforces it: architecture → types →
a check whose error names the fix → a test → an `AGENTS.md` rule line; `/correct` owns the ladder
and records scope, source and reason with the line. First-time rework or correction classes append
one line to `.scratch/acceptance-log.md` (`<YYYY-MM-DD> | <task> | 接受|返工|回滚 | <class or -> | <pointer>`);
a recurring class moves up the ladder in place.

**Drift re-verification.** A persisted rule line names the paths it covers. When such a line is
read and a named path changed after the line's last commit, re-verify it before relying on it;
fix, drop or re-stamp it in place. Decisions → ADR; vocabulary → CONTEXT.md; transient focus and
speculation → nowhere.

## Project commands — native entry points

Commands live where the stack already looks: `package.json` scripts, `Makefile`, `justfile`,
`pyproject.toml` or the ecosystem equivalent. Conventional names: `build`, `test`,
`test:one <pattern>`, `check`, `bench`. `AGENTS.md` may carry a `## Commands` section with one
line per entry stating only what the configuration does not show (prerequisites, environment,
ordering); ≤10 lines, no command copies. When no native entry exists for a capability the workflow
needs, `/verify` builds the minimal entry as part of its authorized tooling work.

## Feature document — `.scratch/<feat>/FEATURE.md`

Only giant tasks needing a persistent execution queue create one, and each feature has exactly one.
Ordinary work creates no `.scratch` planning file. `FEATURE.md` is a lightweight plain-Markdown
document ([spec/FEATURE-TEMPLATE.md](spec/FEATURE-TEMPLATE.md)): agents read and update unit status,
check off ACs, and record actual verification commands/results directly in place.

Frontmatter: `type: feature`, `feature` equal to the directory name, ISO `created`, and optional
`review: required`. H2 sections are identified by leading keyword:

| Section | Owner of | Notes |
|---|---|---|
| 目标与边界 | `- 问题：/- 结果：/- IN：/- OUT：` lines | part of reviewed contract |
| 需求 | `- R<n> — text`, optional indented `Before：` and `验收：` | unique R ids |
| 决策 | `### D<n> — title` with optional `Refs:` (R only), `Door: one-way\|two-way`, `Blast radius:`, `Review: human`, `Confirmed: YYYY-MM-DD` | unique D ids; refs declared; ISO date |
| 不变量 | `- C<n> — text` | unique C ids |
| 尚未明确 | `- Q<n> [[blocking]] — text` (plain `- [阻断：]text` also accepted) | unique Q ids; blocking items block `全部确定` on the HTML review page |
| 状态图 | one ` ```mermaid ` block from the statechart runner plus rule lines | `statechart.svg` beside FEATURE.md displays when its stamp matches the block |
| 端到端验证 / other sections | prose and manual checks | part of reviewed contract |
| 共享验证 | working directory (`cwd`), environment & prerequisites, shared commands, optional `experience` contract | plain Markdown; editable as the project evolves |
| 任务 | `### T<n> — title` units (`pending \| ready \| done`) | plain Markdown checklist; record actual checks/commit on completion |
| 变更记录 | one dated line per contract change | engineering record |

**Contract sections.** Every H2 section except `共享验证`, `任务`, and `变更记录` forms the feature's
contract text (`contract_text`) used by `spec-review.py` to render Full/Delta HTML pages. `Review: human`
decisions are confirmed in conversation (record `Confirmed: YYYY-MM-DD` once confirmed).
`Door: one-way` or `review: required` indicates decisions/contracts needing explicit human sign-off
(either in conversation or via the optional `spec-review.py` HTML bridge). Editing `共享验证`,
`任务`, or `变更记录` never invalidates prior contract acceptance.

**Units.** Each unit is a `### T<n> — title` block under `任务`:
- `- status:` `pending | ready | done` (add `- reason:` when `pending`);
- `- covers:`, `- blocked_by:`, `- refines:`, `- touches:`, `- test_paths:`, `- resources:` as needed;
- `- 做什么：` concise delta on blockers;
- `- [ ] <observable result>` acceptance criteria (with the verification command/notes);
- when `done`, check off ACs and append a brief completion note (`#### 完成 — YYYY-MM-DD`) naming
  the actual verification command, outcome/log path, and local commit SHA.

Follow-up changes or defects on delivered work add a new `refines: T<n>` unit so Git history and the
task trail remain clear.

## Optional review records — `.scratch/<feat>/reviews/`

Written only when `spec/scripts/spec-review.py` is used for browser review. Each human submit
writes `<event-id>.json` of kind `spec_decision` with `spec_digest`, `accepted`, `decided_at`, the
raw event, and (when accepted) the accepted contract `text`. Rendered pages `page-<hash>.html` are
HTML views for reading and Delta comparison, never required as a machine gate when the user has
already confirmed the plan or contract in conversation.

## Continuation notes

A note is optional, unstructured Markdown at an explicit path, normally `.scratch/<feat>/handoff.md`
or `.scratch/handoff.md`, containing only otherwise inaccessible unfinished facts and exact pointers;
see [handoff](handoff/SKILL.md) and [resume](resume/SKILL.md). Note text is never approval or proof.
