# spec — Human review surface

Optional browser review helper for `.scratch/<feat>/FEATURE.md` when a large or high-risk contract
(`Door: one-way`, `review: required`, or complex `## 状态图`) is easier to read and annotate in HTML
than in chat. Page, hashes, delta classification and the one-shot bridge are owned by
[scripts/spec-review.py](scripts/spec-review.py); this file owns what deserves human eyes. Feedback
handling lives in [ALIGNMENT-LOOP.md](ALIGNMENT-LOOP.md#feedback-prune-and-re-run-locally).

Human confirmation in conversation or through this page both count as contract acceptance; this page
never locks execution behind a separate machine receipt.

## What the human judges

人审的目的：确认目标与边界，选择会改变收益、成本、权限或兼容性的取舍，判断整体方案是否可接受。
AI 负责在这些约束内推导实现、检查覆盖和执行验证；页面不要求人逐项复核机器字段。

| 人需要判断 | 页面依据 |
|---|---|
| 做的是否是想要的事 | 目标与边界、IN/OUT、R# 需求与验收观察、`## 状态图`（状态与转移是否符合预期，被打破的规则） |
| 是否接受代价与风险 | C# 不变量、未确认的 `Review: human` 与 `Door: one-way` 决策（已在对话确认的 `Review: human` 带 `Confirmed: YYYY-MM-DD`，折叠在页底参考区，不重复要求拍板） |
| 什么结果才算完成 | 端到端验证与尚未明确的问题（`[blocking]` 阻断项未清除前禁止「全部确定」；非阻断 `Q#` 变更不连坐无关条目） |

页面顺序：需要你决定（阻断问题在前）→ 核对目标、需求、不变量与状态图（Delta 只列变化项）→ 提交；已确认决策、
AI 工程决策、补充说明和沿用内容折叠在页底「参考，无需审」。每项待决定内容最多三句：第一句写建议，
第二句写实际取舍及影响。架构选择用对外行为、兼容性和撤回成本解释。共享验证、
任务与变更记录不进入人审合同：它们是工程执行记录，改动它们不触发合同重审。

## Invoking the surface

`python <spec-skill-dir>/scripts/spec-review.py review <repo-root> <feature>` opens the one-shot
local page; `render` writes the same page as static HTML for copy-back feedback when the harness
cannot hold a listener; `validate` checks R#/D#/Q# anchor syntax and optional accepted-baseline drift.
A submit against an edited contract is stale and void; copying feedback text is not approval.

## Acceptance and Delta baseline

When `全部确定` is submitted through the bridge, `spec-review.py` writes one
`.scratch/<feat>/reviews/<event>.json` holding the raw event and accepted contract text so future
`render` / `review` runs can show a Delta diff against that baseline.
