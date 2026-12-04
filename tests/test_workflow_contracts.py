"""Architecture constraints that keep engineering validators independent of execution."""
import ast
import importlib.util
import json
import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
RETIRED = {"workflow_batch", "workflow_runtime", "workflow_jobs", "workflow_managed",
           "workflow_incremental", "workflow_members", "workflow_resources", "checkpoint_store", "process_tree",
           "evidence", "workflow_state", "verify_artifacts"}


def _load_validate_skills():
    spec = importlib.util.spec_from_file_location("validate_skills", ROOT / "scripts" / "validate-skills.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class WorkflowContractTests(unittest.TestCase):
    def test_retired_runtime_is_not_shipped_or_imported(self):
        for name in RETIRED:
            self.assertFalse((ROOT / "workflow" / (name + ".py")).exists(), name)
        for name in ("evidence.py", "workflow-state.py", "verify-artifacts.py", "test-verify-artifacts.ps1"):
            self.assertFalse((ROOT / "workflow" / name).exists(), name)
        for path in (ROOT / "workflow").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn((node.module or "").split(".")[0], RETIRED, str(path))
                elif isinstance(node, ast.Import):
                    for name in node.names:
                        self.assertNotIn(name.name.split(".")[0], RETIRED, str(path))

    def test_continuation_skills_have_no_recovery_runtime(self):
        for name in ("handoff", "resume"):
            self.assertTrue((ROOT / "workflow" / name / "SKILL.md").is_file())
            self.assertFalse(list((ROOT / "workflow" / name).rglob("*.py")))

    def test_engineering_rules_keep_native_execution_ownership(self):
        text = (ROOT / "workflow/tdd/FULL-SUITE.md").read_text(encoding="utf-8")
        for name in ("evidence.py", "workflow-state.py", "verify-artifacts.py", "batch-run", "drain-wave.py", "test-supervisor.py"):
            self.assertNotIn(name, text)

    def test_installer_and_validator_shared_files_match(self):
        vs = _load_validate_skills()
        sh_text = (ROOT / "scripts/install.sh").read_text(encoding="utf-8")
        ps_text = (ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        sh_match = re.search(r'POLICY_HELPERS=\(([^)]+)\)', sh_text)
        ps_match = re.search(r'\$policyHelpers\s*=\s*@\(([^)]+)\)', ps_text)
        self.assertIsNotNone(sh_match)
        self.assertIsNotNone(ps_match)
        sh_set = set(re.findall(r'"([^"]+)"', sh_match.group(1))) | {"ARTIFACT-FORMAT.md", "REPORT-FORMAT.md"}
        ps_set = set(re.findall(r'"([^"]+)"', ps_match.group(1))) | {"ARTIFACT-FORMAT.md", "REPORT-FORMAT.md"}
        self.assertEqual(vs.INSTALLED_SHARED_FILES, sh_set)
        self.assertEqual(vs.INSTALLED_SHARED_FILES, ps_set)
        for name in vs.INSTALLED_SHARED_FILES:
            self.assertTrue((ROOT / "workflow" / name).is_file(), name)

    def test_ci_test_policy_targets_exist(self):
        policy = json.loads((ROOT / "tests/test-policy.json").read_text(encoding="utf-8"))
        groups = set(policy["groups"])
        covered_groups = set(policy.get("always", []))
        for rule in policy["rules"]:
            self.assertTrue(set(rule["groups"]).issubset(groups))
            covered_groups.update(rule["groups"])
            for test_path in rule.get("test_paths", []):
                if "*" not in test_path and "?" not in test_path:
                    self.assertTrue((ROOT / test_path).is_file(), test_path)
        self.assertEqual(groups, covered_groups)

    def test_taskflow_statechart_artifacts_present(self):
        for rel in ("docs/taskflow/TaskFlow.tla", "docs/taskflow/TaskFlow.cfg", "docs/taskflow/chart.mmd"):
            path = ROOT / rel
            self.assertTrue(path.is_file(), rel)
            self.assertTrue(path.read_text(encoding="utf-8").strip(), rel)


if __name__ == "__main__":
    unittest.main()
