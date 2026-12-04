---
name: tidy
description: >-
  Use when the user wants engineering status, a catch-up since a commit or date, temporary-file cleanup, or legacy-artifact normalization. Derives outstanding obligations from contracts and evidence, and removes only proven disposable outputs through their storage owner.
argument-hint: "[inspect|-old|since <commit|date>] [feature]; default to the current goal"
---

# Tidy

Contracts, proof and raw review records determine remaining obligations. The host owns runtime
status; the storage owner owns deletion. Tidy creates no summary state or task ledger.

## Inspect

- `/tidy [feature]`: inspect and clean proven disposable outputs in scope.
- `/tidy inspect [feature]`: report/preview only.
- `/tidy -old <feature|repo>`: normalize historical artifacts in explicit scope.
- `/tidy since <commit|date>`: catch-up summary only; see Since.
- No identifiable goal: survey only. Whole-repository cleanup needs that scope.

Read `.scratch/<feat>/FEATURE.md` (when present) and `git status` to inspect unit status,
pending `端到端验证` checks, `DECISIONS.md` (`待确认` items), `ACCEPTANCE.md`, and any optional
`.scratch/<feat>/reviews/` feedback. Query native task state for active use; do not copy it into
units. Engineering `done` is not final delivery acceptance.

## Since

`/tidy since <commit|date>` is read-only: no deletion, file or state. It gathers three sources from
that point on: `git log` (each change merged, local-only or still open), `待确认` lines in
`.scratch/*/DECISIONS.md` not corrected by a later line, and pending human reviews (the survey above
plus each `ACCEPTANCE.md` 需要你看的地方). It reports three blocks:

- **改了什么**: one plain sentence per change on what it changes for the user, with its state.
  Hashes, paths and counts appear only when the user needs them to act.
- **等我决定的**: each item with the decision, a recommendation, its evidence and risk. Write 没有
  when none exist; never invent one.
- **风险与缺口**: unverified results, 未证实 safety facts, missing evidence and sources that could
  not be read.

## Retain or delete

Keep pending reviews, accepted baselines, referenced logs/evidence (every `runs/` log or
`evidence/` file referenced by `FEATURE.md` or `ACCEPTANCE.md`), `.scratch/acceptance-log.md`,
unsolved failed logs while the feature still has incomplete units, regression tests/fixtures and
useful tools. Other unreferenced `runs/` logs, `.scratch/tmp/` scratch previews/probes, legacy
`.scratch/show-*.html` files, and `*.lock` files are disposable. If native storage lacks sufficient
retention, export required bytes to project evidence and verify references; do not copy sessions.

Delete only proven disposable output with no retention reference and no active user/producer. The
storage owner must exclude new references/use between final check and deletion and recheck path/content
identity. Without that guarantee, retain the shared object as a cleanup candidate. Age, directory name,
ignored status, unit completion or idle locks are insufficient. Add no global Cosmos registry.

Use storage-native or existing project cleanup facilities. Cleanup authorization covers proven
disposable deletion. Report actual paths removed and retention/failure reasons. Do not run tests,
builds, browsers or models for cleanup. Tracked code/test retirement is normal engineering work.

## Legacy normalization

Active old writers finish under their owner or hand over explicitly at a quiescent boundary; never
kill, reopen or delete them because their format is old.

Legacy planning files are folded into one FEATURE.md through `/cosmos-setup`. Done contracts and
accepted snapshots stay immutable. Changed requirements use `/spec`; Tidy never creates approval. Continuation notes from [handoff](../handoff/SKILL.md), including older notes, may retain necessary
facts but receive no publish/consume state. Keep them until the remaining facts have owners or
are no longer needed; session recovery alone does not make a note disposable.

For test cost, read [TEST-POLICY.md](../TEST-POLICY.md) and existing measurements; report slow groups,
repeated candidate runs and mixed results without rerunning/deleting tests.
