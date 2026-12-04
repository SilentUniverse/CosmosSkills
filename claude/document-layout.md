# Document Layout Reference

## Artifact format

Schemas, locations, and generated-file formats live in [workflow/ARTIFACT-FORMAT.md](../workflow/ARTIFACT-FORMAT.md). Don't restate what config, directory trees, or `--help` already answer; query or link them.

## Session start protocol

Start with named inputs (plus relevant `CONTEXT.md` terms and ADR titles for affected areas); read structure from code on demand (`/show` when asked, or a read-only subagent for broad areas). Skip missing orientation files; query unit state via `workflow-state.py survey`. Cross-session/host continuation uses Cosmos `handoff` / `resume` skills.

## Promoted knowledge

Facts confirmed by an accepted plan live at their narrowest useful scope: task-local in the
conversation/native plan or the owning unit (not auto-loaded later), feature-local in
the feature's FEATURE.md decisions and invariants,
area/project invariants in ADR/CONTEXT/`AGENTS.md` only when they pass the two-axis test in
`workflow/ARTIFACT-FORMAT.md` (project knowledge) and record scope, source and reason. When the code, schema or decision a promoted fact cites changes,
revalidate or supersede it; past acceptance does not keep a stale fact true.

`AGENTS.md`/`CLAUDE.md` is the always-loaded doorplate: what this repo is, the pointer block, deviation declarations, repo-specific constraints. Content the workflow adds there is additive-only and never restates process behavior the skills define.

## Immutability rules

- A done unit preserves its contract and evidence. Later requirement changes use a new
  `refines:` unit. Damaged or contradicted proof is not repaired by editing status; investigate
  the affected obligation and retain all attempts. Test ownership follows ARTIFACT-FORMAT.
- An ADR superseded by another ADR is immutable: never edit its body. Mark it superseded; the new ADR carries the change.
- On the giant-task queue route, re-running `/spec` edits the one FEATURE.md in place and adds a 变更记录 line for each contract change; a changed reviewed contract needs new acceptance. Inline plans keep changes in the conversation/native plan.
