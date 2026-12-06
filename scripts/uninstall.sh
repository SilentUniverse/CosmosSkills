#!/usr/bin/env bash
# Uninstall CosmosSkills links, distributed contracts/helpers, policies,
# hook scripts, hook wiring in settings/config JSON, and ~/.cosmos/models.json.
# Usage: bash uninstall.sh [--dry-run] [--force] [--yes|-y] [--target DIR] [--claude-root DIR]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
TARGET="${HOME}/.claude/skills"
CLAUDE_ROOT="${HOME}/.claude"
DRY_RUN=0
FORCE=0
AUTO_YES=0
SHARED_INSTALL=1

POLICY_HELPERS=("verify-artifacts.py" "workflow-state.py" "feature_doc.py" "evidence.py" "TEST-POLICY.md" "test_governance.py" "test-governance.py" "workflow_ui.py")
CONTRACT_FILES=("ARTIFACT-FORMAT.md" "REPORT-FORMAT.md")
STALE_GATES=("verify-artifacts.ps1" "verify-artifacts.sh" "eval_campaign.py" "eval.py" "eval_metrics.py")
RETIRED_HELPERS=("workflow_contract.py" "historical_proof.py" "workflow_runtime.py" "workflow_batch.py" "checkpoint_store.py" "workflow_managed.py" "workflow_incremental.py" "workflow_jobs.py" "workflow_resources.py" "workflow_members.py" "process_tree.py")
HOOK_FILES=("guard-shell.py" "block-legacy-cli.sh" "block-dangerous-git.sh" "block-legacy-cli.ps1" "block-dangerous-git.ps1")

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --force) FORCE=1; shift ;;
    --yes|-y) AUTO_YES=1; shift ;;
    --target)
      [[ $# -ge 2 ]] || { echo "Missing value for $1" >&2; exit 2; }
      TARGET="$2"; SHARED_INSTALL=0; shift 2 ;;
    --claude-root)
      [[ $# -ge 2 ]] || { echo "Missing value for $1" >&2; exit 2; }
      CLAUDE_ROOT="$2"; SHARED_INSTALL=0; shift 2 ;;
    *) echo "Unknown flag: $1" >&2; exit 2 ;;
  esac
done

guard_path() {
  local label="$1" val="$2"
  if [[ -z "$val" || "$val" == "/" ]]; then
    echo "Refusing unsafe $label path: '$val'" >&2
    exit 2
  fi
}

guard_path "target" "$TARGET"
guard_path "claude-root" "$CLAUDE_ROOT"

REMOVE_LINKS=()
REMOVE_FILES=()
PRUNE_JSONS=()
KEPT_ITEMS=()

add_unique_link() {
  local p="$1" item
  if [[ ${#REMOVE_LINKS[@]} -gt 0 ]]; then
    for item in "${REMOVE_LINKS[@]}"; do
      [[ "$item" == "$p" ]] && return 0
    done
  fi
  REMOVE_LINKS+=("$p")
}

add_unique_file() {
  local p="$1" item
  if [[ ${#REMOVE_FILES[@]} -gt 0 ]]; then
    for item in "${REMOVE_FILES[@]}"; do
      [[ "$item" == "$p" ]] && return 0
    done
  fi
  REMOVE_FILES+=("$p")
}

# Resolve an existing ancestor so renamed/deleted targets still have an owner.
# Ambiguous broken aliases and parent traversal stay untouched.
link_points_into_repo() {
  local candidate parent
  candidate="$(readlink "$1")" || return 1
  case "$candidate" in
    /*) ;;
    *) candidate="$(dirname "$1")/$candidate" ;;
  esac
  while [[ ! -d "$candidate" ]]; do
    [[ -L "$candidate" || "$(basename "$candidate")" == ".." ]] && return 1
    parent="$(dirname "$candidate")"
    [[ "$parent" != "$candidate" ]] || return 1
    candidate="$parent"
  done
  candidate="$(cd "$candidate" && pwd -P)" || return 1
  [[ "$candidate" == "$ROOT" || "$candidate" == "$ROOT/"* ]]
}

file_matches_source() {
  local deployed="$1" repo_src="$2"
  [[ -f "$deployed" && -f "$repo_src" ]] || return 1
  cmp -s <(tr -d '\r' < "$deployed") <(tr -d '\r' < "$repo_src")
}

is_cosmos_policy_file() {
  local path="$1"
  [[ -f "$path" ]] || return 1
  if file_matches_source "$path" "$ROOT/claude/CLAUDE.md"; then
    return 0
  fi
  if grep -Fq '~/.claude/references/' "$path" 2>/dev/null; then
    if head -n 5 "$path" | grep -Eq '^(Priority: host/system|# CLAUDE\.md)'; then
      return 0
    fi
  fi
  return 1
}

is_cosmos_hook_file() {
  local path="$1" name="$2"
  [[ -f "$path" ]] || return 1
  if file_matches_source "$path" "$ROOT/tooling/shell-guardrails/scripts/$name"; then
    return 0
  fi
  if grep -Fq 'PreToolUse hook' "$path" 2>/dev/null; then
    if grep -Eq 'tool_input\.command|CLAUDE\.md' "$path" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}

is_cosmos_models_json() {
  local path="$1"
  [[ -f "$path" ]] || return 1
  if command -v python3 >/dev/null 2>&1; then
    python3 - "$path" <<'PY'
import json, sys
try:
    with open(sys.argv[1], 'r', encoding='utf-8') as f:
        data = json.load(f)
except Exception:
    sys.exit(1)
if not isinstance(data, dict):
    sys.exit(1)
slots = data.get('slots')
if not isinstance(slots, dict):
    sys.exit(1)
if any(k in slots for k in ('deep', 'fast', 'panel', 'cross_judge')):
    sys.exit(0)
sys.exit(1)
PY
    return $?
  fi
  grep -Fq '"slots"' "$path" 2>/dev/null && grep -Eq '"(deep|fast|panel|cross_judge)"' "$path" 2>/dev/null
}

prune_hook_config_json() {
  local mode="$1" schema="$2" path="$3"
  if ! command -v python3 >/dev/null 2>&1; then
    [[ "$mode" == "check" ]] && return 2
    return 1
  fi
  python3 - "$mode" "$schema" "$path" "$CLAUDE_ROOT" "${HOOK_FILES[@]}" <<'PY'
import json, sys

mode, schema, path, claude_root = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
hook_names = [name.lower() for name in sys.argv[5:]]
claude_hooks_prefix = claude_root.replace('\\', '/').rstrip('/').lower() + '/hooks/'

def is_cosmos_cmd(cmd):
    if not isinstance(cmd, str):
        return False
    norm = cmd.replace('\\', '/').lower()
    for name in hook_names:
        if '.claude/hooks/' + name in norm or (claude_hooks_prefix + name) in norm:
            return True
    return False

try:
    with open(path, 'r', encoding='utf-8-sig') as f:
        data = json.load(f)
except Exception:
    sys.exit(3)

if not isinstance(data, dict):
    sys.exit(1)

hooks_obj = data.get('hooks')
if not isinstance(hooks_obj, dict):
    sys.exit(1)

if schema == 'claude':
    container = hooks_obj
elif schema == 'zcode':
    container = hooks_obj.get('events')
    if not isinstance(container, dict):
        sys.exit(1)
else:
    sys.exit(1)

pre_list = container.get('PreToolUse')
if not isinstance(pre_list, list):
    sys.exit(1)

changed = False
new_pre_list = []
for entry in pre_list:
    if isinstance(entry, dict) and isinstance(entry.get('hooks'), list):
        kept_hooks = []
        for h in entry['hooks']:
            if isinstance(h, dict) and is_cosmos_cmd(h.get('command')):
                changed = True
            else:
                kept_hooks.append(h)
        if kept_hooks:
            if len(kept_hooks) != len(entry['hooks']):
                new_entry = dict(entry)
                new_entry['hooks'] = kept_hooks
                new_pre_list.append(new_entry)
            else:
                new_pre_list.append(entry)
        elif not entry['hooks']:
            new_pre_list.append(entry)
        else:
            changed = True
    else:
        new_pre_list.append(entry)

if not changed:
    sys.exit(1)

if mode == 'check':
    sys.exit(0)

if new_pre_list:
    container['PreToolUse'] = new_pre_list
else:
    container.pop('PreToolUse', None)

if schema == 'claude':
    if not container:
        data.pop('hooks', None)
elif schema == 'zcode':
    if not container:
        hooks_obj.pop('events', None)
    if not hooks_obj or list(hooks_obj.keys()) == ['enabled']:
        data.pop('hooks', None)

with open(path, 'w', encoding='utf-8') as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
    f.write('\n')
sys.exit(0)
PY
}

scan_owned_file() {
  local path="$1" repo_src="$2" matcher_type="${3:-exact}" helper_name="${4:-}"
  if [[ -L "$path" ]]; then
    if link_points_into_repo "$path"; then
      add_unique_link "$path"
      return 0
    else
      KEPT_ITEMS+=("Kept foreign link: $path")
      return 1
    fi
  elif [[ -f "$path" ]]; then
    if [[ "$FORCE" -eq 1 ]]; then
      add_unique_file "$path"
      return 0
    fi
    case "$matcher_type" in
      exact)
        if file_matches_source "$path" "$repo_src"; then
          add_unique_file "$path"
          return 0
        fi
        ;;
      policy)
        if is_cosmos_policy_file "$path"; then
          add_unique_file "$path"
          return 0
        fi
        ;;
      hook)
        if is_cosmos_hook_file "$path" "$helper_name"; then
          add_unique_file "$path"
          return 0
        fi
        ;;
      models)
        if is_cosmos_models_json "$path"; then
          add_unique_file "$path"
          return 0
        fi
        ;;
    esac
    KEPT_ITEMS+=("Kept (ownership unproven; use --force to remove): $path")
    return 1
  fi
  return 1
}

scan_skill_root() {
  local skills_root="$1" include_shared_files="$2"
  [[ -d "$skills_root" ]] || return 0

  local entry
  shopt -s nullglob dotglob
  for entry in "$skills_root"/*; do
    [[ -L "$entry" ]] || continue
    if link_points_into_repo "$entry"; then
      add_unique_link "$entry"
    else
      KEPT_ITEMS+=("Kept foreign link: $entry")
    fi
  done
  shopt -u nullglob dotglob

  if [[ "$include_shared_files" -eq 1 ]]; then
    local name f
    for name in "${CONTRACT_FILES[@]}" "${POLICY_HELPERS[@]}"; do
      f="$skills_root/$name"
      if [[ -L "$f" ]]; then
        continue
      elif [[ -f "$f" ]]; then
        scan_owned_file "$f" "$ROOT/workflow/$name" "exact" || true
      fi
    done
    for name in "${STALE_GATES[@]}" "${RETIRED_HELPERS[@]}"; do
      f="$skills_root/$name"
      if [[ -f "$f" && ! -L "$f" ]]; then
        if [[ "$FORCE" -eq 1 ]]; then
          add_unique_file "$f"
        else
          KEPT_ITEMS+=("Kept retired helper (ownership unproven; use --force to remove): $f")
        fi
      fi
    done
  fi
}

# --- Phase 1: Read-only scan & plan ---
scan_skill_root "$TARGET" 1
if [[ "$SHARED_INSTALL" -eq 1 ]]; then
  scan_skill_root "${HOME}/.agents/skills" 1
  scan_skill_root "${HOME}/.zcode/skills" 1
fi

scan_owned_file "$CLAUDE_ROOT/CLAUDE.md" "$ROOT/claude/CLAUDE.md" "policy" || true

if [[ -d "$ROOT/claude" ]]; then
  shopt -s nullglob
  for ref in "$ROOT/claude"/*.md; do
    bn="$(basename "$ref")"
    [[ "$bn" == "CLAUDE.md" ]] && continue
    scan_owned_file "$CLAUDE_ROOT/references/$bn" "$ref" "exact" || true
  done
  shopt -u nullglob
fi

for h in "${HOOK_FILES[@]}"; do
  scan_owned_file "$CLAUDE_ROOT/hooks/$h" "$ROOT/tooling/shell-guardrails/scripts/$h" "hook" "$h" || true
done

if [[ -f "$CLAUDE_ROOT/settings.json" && ! -L "$CLAUDE_ROOT/settings.json" ]]; then
  set +e
  prune_hook_config_json "check" "claude" "$CLAUDE_ROOT/settings.json"
  rc=$?
  set -e
  if [[ "$rc" -eq 0 ]]; then
    PRUNE_JSONS+=("claude:$CLAUDE_ROOT/settings.json")
  elif [[ "$rc" -eq 2 ]]; then
    KEPT_ITEMS+=("Skipped hook config check (python3 unavailable): $CLAUDE_ROOT/settings.json")
  elif [[ "$rc" -eq 3 ]]; then
    KEPT_ITEMS+=("Skipped invalid JSON config: $CLAUDE_ROOT/settings.json")
  fi
fi

if [[ "$SHARED_INSTALL" -eq 1 ]]; then
  ZCODE_AGENTS_REMOVED=0
  zcode_agents="${HOME}/.zcode/AGENTS.md"
  if scan_owned_file "$zcode_agents" "$ROOT/claude/CLAUDE.md" "policy"; then
    ZCODE_AGENTS_REMOVED=1
  fi

  dsh_agents="${DSH_HOME:-$HOME/.dsh}/AGENTS.md"
  if [[ -L "$dsh_agents" ]]; then
    if link_points_into_repo "$dsh_agents"; then
      add_unique_link "$dsh_agents"
    elif [[ "$(readlink "$dsh_agents")" == "$zcode_agents" ]] && [[ "$ZCODE_AGENTS_REMOVED" -eq 1 || "$FORCE" -eq 1 ]]; then
      add_unique_link "$dsh_agents"
    else
      KEPT_ITEMS+=("Kept foreign link: $dsh_agents")
    fi
  elif [[ -f "$dsh_agents" ]]; then
    scan_owned_file "$dsh_agents" "$ROOT/claude/CLAUDE.md" "policy" || true
  fi

  zcode_cfg="${HOME}/.zcode/cli/config.json"
  if [[ -f "$zcode_cfg" && ! -L "$zcode_cfg" ]]; then
    set +e
    prune_hook_config_json "check" "zcode" "$zcode_cfg"
    rc=$?
    set -e
    if [[ "$rc" -eq 0 ]]; then
      PRUNE_JSONS+=("zcode:$zcode_cfg")
    elif [[ "$rc" -eq 2 ]]; then
      KEPT_ITEMS+=("Skipped hook config check (python3 unavailable): $zcode_cfg")
    elif [[ "$rc" -eq 3 ]]; then
      KEPT_ITEMS+=("Skipped invalid JSON config: $zcode_cfg")
    fi
  fi

  cosmos_models="${HOME}/.cosmos/models.json"
  scan_owned_file "$cosmos_models" "" "models" || true
fi

# --- Phase 2: Preview & Confirmation ---
echo "CosmosSkills uninstall target: $TARGET (claude-root: $CLAUDE_ROOT)"
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[DryRun] Preview only."
fi

prefix=""
[[ "$DRY_RUN" -eq 1 ]] && prefix="[DryRun] "

if [[ ${#REMOVE_LINKS[@]} -gt 0 ]]; then
  for p in "${REMOVE_LINKS[@]}"; do
    echo "${prefix}Remove link: $p"
  done
fi
if [[ ${#REMOVE_FILES[@]} -gt 0 ]]; then
  for p in "${REMOVE_FILES[@]}"; do
    echo "${prefix}Remove file: $p"
  done
fi
if [[ ${#PRUNE_JSONS[@]} -gt 0 ]]; then
  for entry in "${PRUNE_JSONS[@]}"; do
    echo "${prefix}Prune Cosmos hooks from: ${entry#*:}"
  done
fi
if [[ ${#KEPT_ITEMS[@]} -gt 0 ]]; then
  for item in "${KEPT_ITEMS[@]}"; do
    echo "$item"
  done
fi

total_actions=$(( ${#REMOVE_LINKS[@]} + ${#REMOVE_FILES[@]} + ${#PRUNE_JSONS[@]} ))
if [[ "$total_actions" -eq 0 ]]; then
  echo "Nothing to remove."
  exit 0
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "Dry run done. Remove --dry-run to apply."
  exit 0
fi

if [[ "$AUTO_YES" -eq 0 ]]; then
  echo "Planned: ${#REMOVE_LINKS[@]} link(s), ${#REMOVE_FILES[@]} file(s), ${#PRUNE_JSONS[@]} config edit(s)."
  printf 'Proceed with uninstall? [y/N]: '
  read -r reply || reply=""
  case "$reply" in
    [Yy]|[Yy][Ee][Ss]) ;;
    *)
      echo "Uninstall cancelled. No files were changed."
      exit 0
      ;;
  esac
fi

# --- Phase 3: Apply ---
removed_links=0
removed_files=0
updated_configs=0

if [[ ${#REMOVE_LINKS[@]} -gt 0 ]]; then
  for p in "${REMOVE_LINKS[@]}"; do
    rm -f "$p"
    echo "Removed link: $p"
    removed_links=$((removed_links + 1))
  done
fi

if [[ ${#REMOVE_FILES[@]} -gt 0 ]]; then
  for p in "${REMOVE_FILES[@]}"; do
    rm -f "$p"
    echo "Removed file: $p"
    removed_files=$((removed_files + 1))
  done
fi

if [[ ${#PRUNE_JSONS[@]} -gt 0 ]]; then
  for entry in "${PRUNE_JSONS[@]}"; do
    schema="${entry%%:*}"
    cfg_path="${entry#*:}"
    if prune_hook_config_json "apply" "$schema" "$cfg_path"; then
      echo "Pruned Cosmos hooks from: $cfg_path"
      updated_configs=$((updated_configs + 1))
    fi
  done
fi

remove_if_empty_dir() {
  local dir="$1"
  [[ -d "$dir" && ! -L "$dir" ]] || return 0
  if [[ -z "$(ls -A "$dir")" ]]; then
    rmdir "$dir"
    echo "Removed empty directory: $dir"
  fi
}

remove_if_empty_dir "$CLAUDE_ROOT/references"
remove_if_empty_dir "$CLAUDE_ROOT/hooks"
if [[ "$SHARED_INSTALL" -eq 1 ]]; then
  remove_if_empty_dir "${HOME}/.cosmos"
fi

echo "Done: removed $removed_links link(s), $removed_files file(s), updated $updated_configs config file(s)."
echo "Local repository kept at: $ROOT (delete manually if no longer needed)."
