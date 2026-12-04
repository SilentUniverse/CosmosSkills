# Modern CLI Tooling Reference

## Forbidden → modern (hook-enforced)

When `shell-guardrails` (`tooling/shell-guardrails/`) is installed, host-side command-position `grep`, `find`, and `sed` are blocked (exit 2); use `rg`, `fd`, `sd` (or built-in `Grep`/`Glob`/`Read`). `ls` and device-side arguments (`adb shell "ls; grep x"`) are allowed; `# force-legacy` or pre-set `ALLOW_LEGACY_CLI=1` bypasses when unavoidable.

## Interpreter entrypoints

Skill text writes Python commands as `python`. Where only `python3` resolves (a stock macOS), run
the identical command through it; a missing interpreter is an environment fact to resolve, never a
failed gate. Git Bash on Windows is the reverse case: `python3` there is often the Store alias that
always fails, so use `python`.

## Key distinctions

- `jq` is JSON-only; YAML frontmatter needs `yq`. FEATURE.md unit fields are body lines, not frontmatter: read unit state through `workflow-state.py survey`, use the workflow parser for mutations; `rg` is sufficient for a simple status inventory.
- `rg` and `ast-grep` are complementary, not interchangeable. `rg` matches text/lines (fast, use for `^- status:` and prose); `ast-grep` matches syntax tree nodes (use for "find all calls to X", "find all `as Type` assertions"). Reach for `ast-grep` only when text matching would be brittle.
- `rg`/`fd` respect `.gitignore` and let glob exclude paths, e.g. `rg '^- status:' -g '**/FEATURE.md' .scratch` lists unit statuses without touching other `.scratch` files.

## Quoting

When a shell command embeds a user-supplied value, quote it; these tools take regex by default (`rg`, `sd`), so escape literals or pass `--fixed-strings` / `-F`.

## MSYS path conversion (git-bash)

Git-bash rewrites an argument that begins with `/` into a Windows path before the tool sees it — `rg "/show"` silently searches for `C:/Program Files/Git/show` and returns a false zero; `sd -s '/zoom-out --save'` mangles the same way. The heuristic is inconsistent (a bare `/pattern` sometimes passes, one with a space usually doesn't) — never rely on it. The pattern must not be the argument's first character:

- `rg -n "[/]show" <file>` — character class leads
- `rg -n "^/show" <file>` — anchor leads
- `MSYS_NO_PATHCONV=1 <cmd>` — kills conversion for one command (also affects real path args, so keep it scoped)

`rg`/`fd`/`sd`/`jq`/`yq`/`ast-grep` are native Windows exes, not bash built-ins: a **path argument** in POSIX form (`/tmp/f`, `/d/repo/...`) is mistranslated the same way, and the shell-guardrails path tier blocks it (exit 2). The redirect `<native> > /tmp/f` is safe (bash owns the redirect), but reading that file back with `rg /tmp/f` is not. Feed native tools Windows or repo-relative paths, and prefer a pipe over a temp file:

- `git show <rev>:<path> | rg -n <pat>` — nothing native ever touches `/tmp`; no temp file to clean up
- temp file needed: `out="$(cygpath -w "$TEMP")\f.py"; … > "$out"; rg -n <pat> "$out"` — writer and reader both use the Windows path
- a repo-relative path (`.scratch/tmp/run.log`) is safe — no leading `/`, so MSYS leaves it alone

## Verbose output discipline

Long-output commands (test suite, build, install, log dump) redirect to a log file. Never stream into context:

```sh
<cmd> > .scratch/tmp/run-<label>.log 2>&1; echo "exit: $?"   # $TEMP outside a repo
tail -5 .scratch/tmp/run-<label>.log                          # first read-back: exit code + tail
rg -n 'FAILED|Error|assert' .scratch/tmp/run-<label>.log     # targeted extraction, only on red
```

Live watch (print + file):

```sh
<cmd> 2>&1 | tee .scratch/tmp/run-<label>.log                 # bash
<cmd> 2>&1 | Tee-Object -FilePath .scratch/tmp/run-<label>.log # pwsh
```

- Keep logs referenced by completion receipts; delete only unreferenced temporary logs after resolution.
- Read targeted log windows. Delegate only when independent analysis can run alongside useful main work;
  output size alone does not justify a subagent.
- An `@`-mentioned log path means "read this file" — same digestion rules; never ask the user to paste log contents.
