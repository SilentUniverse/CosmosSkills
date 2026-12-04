# spec — Feature document

Loaded by [`/spec`](SKILL.md) only when a giant task needs a persistent execution queue. One feature
owns exactly one `.scratch/<feat>/FEATURE.md`; the format reference is
[ARTIFACT-FORMAT.md](../ARTIFACT-FORMAT.md#feature-document--scratchfeatfeaturemd). Shared facts
are written once in their section; a unit records only its delta. Ordinary work creates no file.

~~~markdown
---
type: feature
feature: <slug>            # equals the directory name
created: YYYY-MM-DD
# review: required         # note when explicit sign-off is needed before execution
---

## 目标与边界
- 问题：<user-visible problem>
- 结果：<user-visible outcome>
- IN：<one matter per line>
- OUT：<excluded matter, one-line reason>

## 需求
- R1 — <one observable result or invariant>
  Before：<current behavior, optional>
  验收：<how a person observes it, optional>

## 决策
### D1 — <short title>
Refs: R1
Door: one-way              # public API/ABI/schema/protocol or irreversible migration
Review: human              # direction, boundary, product behavior or red line: confirm in conversation
# Confirmed: YYYY-MM-DD    # add on Review: human (non-one-way) once confirmed in conversation
<≤3 sentences: recommendation first, then the trade-off and its effect on users/compatibility/rollback>

## 不变量
- C1 — <must never break>

## 状态图
```mermaid
<chart.mmd from the statechart runner, unedited>
```
- <rule in the reader's words> → 成立 | 被打破：<shortest path as numbered in report.md>
- 未建模：<what the model leaves out; hidden steps>
- 重新生成：`<statechart command>`, then `render.mjs chart.mmd --out .scratch/<feat>/statechart.svg`

## 共享验证
- cwd：`.`
- 环境与前置：<runtime/deps/setup notes, or 无（已就绪）>
- 常用命令：
  - `unit`: `<exact command>`
  - `full`: `<exact command>`
- 预检：`unit` `<cheap check>` passed (YYYY-MM-DD)

## 端到端验证
<setup → action → expected observation → evidence path; agent-inaccessible checks with steps and owner>

## 尚未明确
- Q1 — <deferred in-scope question not blocking ready units>
- Q2 [blocking] — <unresolved question blocking contract approval; must be answered before 全部确定>

## 任务
### T1 — <title>
- status: ready
- covers: R1 D1
- blocked_by: T0
- touches: src/area
- test_paths: tests/test_area.py
- resources: device:pixel-9
- 做什么：<≤3 sentences: this unit's delta on its blockers>
- [ ] <independently observable acceptance>（验证：`<command>`）

## 变更记录
- YYYY-MM-DD <changed R/D/C or units, and why>
~~~

Field notes: `status` is `pending`, `ready`, or `done` (`pending` adds `- reason: <concrete gap>`).
`blocked_by` lists only real dependencies. `touches` is the write scope with shared root files named
explicitly. `resources` lists only observed exclusive runtime resources.

## Writing rules

- **状态图** appears only when [verification design](VERIFICATION-DESIGN.md#state-and-concurrency-properties)
  calls for a chart. If using `spec-review.py`, editing it shows in Delta review.
- **One owner per fact.** Goals, scenarios, decisions and invariants live in their sections; the
  environment, setup and shared commands live in `共享验证`. A unit references anchors via `covers:`
  instead of duplicating them.
- **Units are the parallel grain.** Split only for an independent outcome, verification, or
  scheduling need. One coherent behavior and its error paths stay together; consecutive
  micro-changes sharing one interface and acceptance path are one unit. When several units would
  each decide part of an undefined protocol, a foundational unit lands it first.
- **AC.** Each `- [ ]` line states one new, independently observable result and notes how to verify
  it. Do not restate what a blocker already proves. Keep shared verification commands flexible so
  later units can evolve them without breaking earlier completed units.
- **Fix only cross-unit facts.** Before fixing an implementation detail, ask whether a different
  executor choice would change the user promise, another unit, a public interface, verification, or
  resource safety. If not, leave it to execution.
- **Human checks** no agent can run go to `端到端验证` with exact steps; they are never AC or status.
- **Graphical UI** opting into experience review records its contract (viewport, theme, states,
  zero unexpected error counters, optional rubric) in `共享验证` and adds
  `- experience: runtime|graded; states=a,b; evidence=.scratch/<feat>/evidence/<unit>.json` to the
  unit; see [UI verification](../tdd/UI-TESTING.md).

## Changing a live document

- Not started (`pending`/`ready`, no active worker): edit the unit in place.
- New sub-behavior or a defect in delivered work: add a unit with `refines: T<n>` so the delivered
  history stays clear.
- A changed requirement or decision: edit the anchor, append one `变更记录` line, and confirm it
  with the user; block only units whose covered anchors changed while unaffected units keep running.
- Obsolete undelivered units are deleted; Git history is the archive.
