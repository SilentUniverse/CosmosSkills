# Fixed-candidate verification

Load for declared delivery/integration gates or explicit `/tdd -all`. Complete means all gates
declared for that delivery scope. A local edit or changed prose does not load this procedure; reuse
matching proof before executing any gate.

## Fix inputs

Target an immutable Git commit/tree (or isolated worktree) containing all required changes; never
claim a gate pass while continuing to edit the working tree under it. Declare external inputs,
dependency artifacts and environment explicitly; HEAD alone does not cover them.

Materialize an independent checkout or worktree for slow/suite gates when continuing development in
parallel. Separate build outputs from inputs. Shared changing workspace bytes cannot prove a fixed
candidate.

## Execute and retain

Use project runners through native command tools or CI with supported cwd, timeout and retained
output. Long commands use native background/output/cancellation tools. Check actual timeout,
descendant cleanup and retention semantics; native entrypoints can differ.

Retain exact command, working directory, commit SHA/tree, environment notes, exit code, observed
timing/tally, and log path (redacting secrets). Agent summaries cannot manufacture a passing check.

## Judge

Apply [TEST-POLICY.md](../TEST-POLICY.md). Reuse only matching input/check/environment evidence.
Keep all attempts; a later green cannot erase unexplained failure.

- Pass: retain native result, tally and proof mapping.
- Fail: retain command/exit, failing cases and decisive excerpt; diagnose.
- Timeout: preserve the active phase; retry only with diagnostic value at a bounded, narrower scope.
- Unknown/cancelled/incomplete: cannot prove completion.

Final delivery needs its declared complete gates. Tests reserved by the user remain explicitly
unexecuted.
