[简体中文](./introduction.zh.md) | **English**

---

### A Nine-Law Engineering Methodology for a Forgetful AI

A harness can persist sessions and tasks, but runtime completion does not prove engineering completion. Cosmos keeps contracts, evidence and fixed review identities; execution and recovery belong to the harness.

CosmosSkills is built from that reality: **don't trust the AI's self-reporting. Laws give direction; machines give evidence.**

### Where the Nine Laws Came From

The core asset started with a question. The author worked with two principles — First Principles and Adversarial Review — then asked an AI:

> Across thousands of years of thought and the software-engineering canon — Munger, Turing, von Neumann, Hoare, Dijkstra, Parnas, Ousterhout, Brooks — how many more meta-concepts of this caliber exist? Distill them into single keywords.

After extensive research, nine words survived, each carrying one question:

| # | Law | The question |
|---|---|---|
| 1 | First Principles | Why? |
| 2 | Invariant | What must always be true? |
| 3 | Parsimony | What can be removed? |
| 4 | Locality | Can the blast radius stay here? |
| 5 | Provability | Why are you sure it's correct? |
| 6 | Adversarial Review | How would you break it? |
| 7 | Empiricism | What does the data say? |
| 8 | Reversibility | Can you come back from being wrong? |
| 9 | Evolution | What is the smallest correct next step? |

The essential difference from conventional standards (SOLID, Clean Code, Design Patterns): those are **downstream experience** — they tell the AI what good code looks like, and rules pile up until they can't be held. These nine are **upstream laws** — each word anchored in a concept the model already knows, letting the AI derive good code on its own. And every law has a designated checkpoint in the workflow, at one of three enforcement grades — a machine gate that goes red, a mandatory process step, or a self-review done criterion — never a poster on the wall; every grade's check is written into the workflow files.

### Five Pillars

**Evidence from real runs.** Skill and code checks run before delivery; native tools or CI execute tests and statechart checks on fixed Git commits/worktrees and retain raw commands, exit codes, and logs. Prose cannot self-report success. `FEATURE.md` serves as a lightweight plain-Markdown cross-session queue backed by real checks and local commits rather than self-hashed completion receipts.

**Behavior judged from acceptance records.** No model-run comparison trials. When the user reviews a result, the record keeps accepted, reworked or reverted plus the mistake class; `/correct` moves repeated classes up into architecture, types or checks and proposes demoting rules whose class stopped recurring. Without acceptance-record data, the project makes no “faster” or “better” claim.

**Incremental collaboration.** Spec maintains requirements, units and reviewable scenes in one FEATURE.md. TDD
continues authorized implementation and verification in the same task. Humans review a fixed,
actually tested release while independent work continues. Feedback returns to its requirements and
units; changed completed requirements create a new `refines:` unit. Tidy deletes released temporary
files and retains tests, reusable experience, pending releases and portable completion evidence.
Live source preview runs in the original repository while edits continue. The three entries hand off
within one task. See [ARTIFACT-FORMAT.md](../workflow/ARTIFACT-FORMAT.md).

**A resident constitution.** AGENTS.md routes Codex to the shared CLAUDE.md policy; resident rules stay small; detailed platform and workflow guidance is loaded through pointers. A settled request proceeds using repository evidence and reversible implementation defaults; prior authorization survives skill transitions. Explanatory inline comments are off by default; only code-inexpressible contracts, reasons, and external constraints remain.

**Two audiences.** Human-facing text optimizes for decisions: goals, boundaries, evidence, risks, and unresolved choices. AI-facing text optimizes for execution: paths, commands, compact state, receipts, and invariants. Logs and derived views remain on disk rather than consuming conversation context.

### Lineage and Tailoring

The methodology's prototype comes from mattpocock/skills — an excellent workflow built for team collaboration, deeply integrated with GitHub, in an English-first world. CosmosSkills re-tailored it for the solo local developer: coordination is limited to necessary ownership and review state, with a local markdown queue (pending/ready/done, zero external dependencies), a bilingual contract established (English for thinking and code, Chinese for conversation), and legislated against "AI output humans can't read": human-facing reports foreground results, evidence, and pending decisions; detailed logs are read on demand.

### The Name

The solar system has nine planets. This system has nine laws. And the author's handle translates to Silent Universe.

Nine laws, nine planets, one silent universe — CosmosSkills.

### Install

```bash
git clone https://github.com/SilentUniverse/CosmosSkills
# Windows: double-click install.cmd; macOS/Linux: bash scripts/install.sh
```
