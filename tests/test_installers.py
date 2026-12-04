import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_ui_policy_routing import NON_UI_FEATURE


class InstallerTests(unittest.TestCase):
    def test_native_installed_policy_cli_retains_completion_obligation(self):
        with tempfile.TemporaryDirectory(prefix="cosmos installed 空格 ") as directory:
            probe = Path(directory).resolve()
            target = probe / "skills"
            target.mkdir()
            retired = ("verify-artifacts.py", "workflow-state.py", "evidence.py",
                       "workflow_contract.py", "historical_proof.py", "workflow_runtime.py", "workflow_batch.py", "checkpoint_store.py", "workflow_managed.py",
                       "workflow_incremental.py", "workflow_jobs.py", "workflow_resources.py", "workflow_members.py", "process_tree.py")
            foreign_content = b"# User-maintained file; filename does not establish ownership.\n"
            for name in retired:
                (target / name).write_bytes(foreign_content)
            if os.name == "nt":
                command = [shutil.which("pwsh") or "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                           "-File", str(ROOT / "scripts/install.ps1"), "-Target", str(target),
                           "-ClaudeRoot", str(probe / "claude")]
            else:
                command = ["bash", str(ROOT / "scripts/install.sh"), "--target", str(target),
                           "--claude-root", str(probe / "claude")]
            installed = subprocess.run(command, cwd=probe, capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", timeout=60)
            self.assertEqual(0, installed.returncode, installed.stdout + installed.stderr)
            for relative in (
                "verify/SKILL.md", "verify/BUILD.md", "verify/MAINTAIN.md",
                "verify/ADAPTER.md", "verify/DRIVERS.md",
                "ARTIFACT-FORMAT.md", "feature_doc.py",
                "tdd/UI-TESTING.md", "TEST-POLICY.md",
            ):
                with self.subTest(installed_reference=relative):
                    self.assertTrue((target / relative).read_text(encoding="utf-8").strip())
            report = subprocess.run([sys.executable, '-I', '-B', str(target / 'test-governance.py'), 'report'],
                                    cwd=probe, capture_output=True, text=True, timeout=10)
            self.assertEqual(0, report.returncode, report.stdout + report.stderr)
            self.assertEqual(0, json.loads(report.stdout)['runs'])
            project = probe / "project"
            project.mkdir()
            issue = project / ".scratch/demo/FEATURE.md"
            issue.parent.mkdir(parents=True)
            issue.write_text(NON_UI_FEATURE, encoding="utf-8")
            original = issue.read_bytes()
            env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
            validated = subprocess.run([sys.executable, "-I", "-B", str(target / "spec/scripts/spec-review.py"),
                                        "validate", str(project), "demo"],
                                       cwd=probe, env=env, capture_output=True, text=True, encoding="utf-8", timeout=15)
            self.assertEqual(0, validated.returncode, validated.stdout + validated.stderr)
            self.assertEqual(original, issue.read_bytes())
            rendered = subprocess.run([sys.executable, "-I", "-B", str(target / "spec/scripts/spec-review.py"),
                                       "render", str(project), "demo"],
                                      cwd=probe, env=env, capture_output=True, text=True, encoding="utf-8", timeout=15)
            self.assertEqual(0, rendered.returncode, rendered.stdout + rendered.stderr)
            self.assertEqual("rendered", json.loads(rendered.stdout)["status"])
            self.assertEqual(original, issue.read_bytes())
            self.assertFalse((project / ".scratch/batches").exists())
            for name in retired:
                self.assertEqual(foreign_content, (target / name).read_bytes(), name)
                self.assertIn("Kept retired helper (ownership unproven): " + str(target / name), installed.stdout)
            for script in ("spec/scripts/spec-review.py", "test-governance.py"):
                help_result = subprocess.run([sys.executable, "-I", "-B", str(target / script), "--help"],
                                             cwd=probe, env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(0, help_result.returncode, help_result.stdout + help_result.stderr)

    def require_symlink_privilege(self, directory: Path) -> None:
        # Windows without Developer Mode/admin refuses os.symlink outright.
        probe = directory / ".symlink-probe"
        try:
            probe.symlink_to(ROOT, target_is_directory=True)
        except OSError:
            self.skipTest("symlink privilege unavailable on this volume")
        finally:
            if probe.is_symlink():
                probe.unlink()

    def bash_executable(self) -> str:
        # Absolute path on purpose: Windows' CreateProcess searches System32
        # before PATH, and Server 2025 ships a WSL stub there, so a bare
        # "bash" name launches the stub (exit 1, no distro) instead of Git Bash.
        return shutil.which("bash") or "bash"

    @unittest.skipUnless(os.name != "nt" and shutil.which("jq"), "Unix carrier requires jq")
    def test_copied_git_hook_runs_through_bash_without_executable_permission(self):
        with tempfile.TemporaryDirectory() as tmp:
            deployed = Path(tmp) / "block-dangerous-git.sh"
            shutil.copyfile(ROOT / "tooling/shell-guardrails/scripts/block-dangerous-git.sh", deployed)
            deployed.chmod(0o644)
            for command, expected in (("git push origin main", 2), ("git status", 0)):
                with self.subTest(command=command):
                    result = subprocess.run(
                        ["bash", str(deployed)],
                        input=json.dumps({"tool_input": {"command": command}}),
                        text=True,
                        capture_output=True,
                        check=False,
                    )
                    self.assertEqual(expected, result.returncode, result.stderr)

    @unittest.skipIf(os.name == "nt", "Unix installer")
    def test_unix_prunes_only_owned_retired_links_through_path_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp)
            target = probe / "skills"
            target.mkdir()
            alias = probe / "checkout-alias"
            alias.symlink_to(ROOT, target_is_directory=True)
            for name, destination in {
                "old-absolute": alias / "engineering" / "removed-skill",
                "old-physical": ROOT / "engineering" / "removed-skill",
                "old-relative": Path("..") / "checkout-alias" / "engineering" / "removed-skill",
                "old-live": alias / "workflow" / "brief",
                "foreign": probe / "external" / "removed-skill",
                "escaped": alias / "missing" / ".." / ".." / "foreign-skill",
            }.items():
                (target / name).symlink_to(destination, target_is_directory=True)
            (target / "real-entry").mkdir()
            result = subprocess.run(
                [
                    "bash", str(alias / "scripts" / "install.sh"),
                    "--target", str(target), "--claude-root", str(probe / "claude"),
                ],
                cwd=probe,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            for name in ("old-absolute", "old-physical", "old-relative", "old-live"):
                self.assertFalse((target / name).is_symlink(), name)
            for name in ("foreign", "escaped"):
                self.assertTrue((target / name).is_symlink(), name)
            self.assertTrue((target / "real-entry").is_dir())
            self.assertEqual(ROOT / "workflow" / "brief", (target / "brief").resolve())

    @unittest.skipIf(os.name == "nt", "Unix installer")
    def test_unix_installed_helpers_run_from_an_isolated_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp)
            target = probe / "skills"
            target.mkdir()
            for retired in ("eval.py", "eval_metrics.py"):
                (target / retired).write_text("old installer copy\n", encoding="utf-8")
            result = subprocess.run(
                [
                    "bash", str(ROOT / "scripts" / "install.sh"),
                    "--target", str(target), "--claude-root", str(probe / "claude"),
                ],
                cwd=probe,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertNotIn("(agents)", result.stdout)
            for retired in ("eval.py", "eval_metrics.py"):
                self.assertFalse((target / retired).exists(), retired)
            imported = subprocess.run(
                [sys.executable, "-B", "-c", "import feature_doc"],
                cwd=target,
                env={key: value for key, value in os.environ.items() if key != "PYTHONPATH"},
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, imported.returncode, imported.stderr)
            for script in ("spec/scripts/spec-review.py", "test-governance.py"):
                with self.subTest(script=script):
                    command = subprocess.run(
                        [sys.executable, "-B", str(target / script), "--help"],
                        cwd=probe,
                        env={key: value for key, value in os.environ.items() if key != "PYTHONPATH"},
                        text=True,
                        capture_output=True,
                        check=False,
                    )
                    self.assertEqual(0, command.returncode, command.stderr)
                    self.assertIn("usage:", command.stdout.lower())

    def run_shared_install(self, env, cwd):
        return subprocess.run(
            [self.bash_executable(), str(ROOT / "scripts" / "install.sh")],
            cwd=cwd,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )

    def shared_home(self, probe):
        home = probe / "home"
        (home / ".dsh").mkdir(parents=True)
        (home / ".zcode").mkdir()
        (home / ".agents" / "skills").mkdir(parents=True)
        return home

    def shared_env(self, home):
        # The harness exports DSH_HOME; a fake HOME must stay authoritative unless a
        # test sets DSH_HOME itself.
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in ("PYTHONPATH", "DSH_HOME")
        }
        env["HOME"] = str(home)
        return env

    @unittest.skipIf(os.name == "nt", "Unix installer")
    def test_unix_shared_install_provisions_dsh_policy_and_no_hooks(self):
        with tempfile.TemporaryDirectory(prefix="cosmos dsh ") as tmp:
            probe = Path(tmp)
            home = self.shared_home(probe)
            result = self.run_shared_install(self.shared_env(home), probe)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            policy = home / ".dsh" / "AGENTS.md"
            self.assertTrue(policy.is_file(), result.stdout)
            self.assertEqual((ROOT / "claude" / "CLAUDE.md").read_bytes(), policy.read_bytes())
            # Interception must never be re-enabled by an installer run: a blocked
            # command reaches the model as a tool error carrying the carrier's message.
            self.assertFalse((home / ".dsh" / "hooks.json").exists())

    @unittest.skipIf(os.name == "nt", "Unix installer")
    def test_unix_dsh_policy_follows_dsh_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp)
            home = probe / "home"
            (home / ".zcode").mkdir(parents=True)
            (home / ".agents" / "skills").mkdir(parents=True)
            dsh_home = probe / "elsewhere" / "dsh"
            dsh_home.mkdir(parents=True)
            env = self.shared_env(home)
            env["DSH_HOME"] = str(dsh_home)
            result = self.run_shared_install(env, probe)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            policy = dsh_home / "AGENTS.md"
            self.assertTrue(policy.is_file(), result.stdout)
            self.assertEqual((ROOT / "claude" / "CLAUDE.md").read_bytes(), policy.read_bytes())
            self.assertFalse((home / ".dsh").exists())

    @unittest.skipIf(os.name == "nt", "Unix installer")
    def test_unix_dsh_install_keeps_managed_and_foreign_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp)
            home = self.shared_home(probe)
            managed = home / ".dsh" / "AGENTS.md"
            managed.symlink_to(home / ".zcode" / "AGENTS.md")
            result = self.run_shared_install(self.shared_env(home), probe)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertTrue(managed.is_symlink())
            self.assertEqual(
                (ROOT / "claude" / "CLAUDE.md").read_bytes(),
                (home / ".zcode" / "AGENTS.md").read_bytes(),
            )
            self.assertIn("refreshed through kept", result.stdout)

            foreign_home = probe / "foreign-home"
            (foreign_home / ".dsh").mkdir(parents=True)
            target = probe / "foreign-policy.md"
            target.write_text("foreign policy\n", encoding="utf-8")
            foreign = foreign_home / ".dsh" / "AGENTS.md"
            foreign.symlink_to(target)
            foreign_result = self.run_shared_install(self.shared_env(foreign_home), probe)
            self.assertEqual(0, foreign_result.returncode, foreign_result.stdout + foreign_result.stderr)
            self.assertTrue(foreign.is_symlink())
            self.assertEqual("foreign policy\n", target.read_text(encoding="utf-8"))
            self.assertIn("keeps foreign link", foreign_result.stdout)

            dangling_home = probe / "dangling-home"
            (dangling_home / ".dsh").mkdir(parents=True)
            dangling = dangling_home / ".dsh" / "AGENTS.md"
            dangling.symlink_to(dangling_home / ".zcode" / "AGENTS.md")
            dangling_result = self.run_shared_install(self.shared_env(dangling_home), probe)
            self.assertEqual(0, dangling_result.returncode, dangling_result.stdout + dangling_result.stderr)
            self.assertTrue(dangling.is_symlink())
            self.assertIn("keeps dangling link", dangling_result.stdout)
            self.assertIn("Done:", dangling_result.stdout)

            repo_home = probe / "repo-link-home"
            (repo_home / ".dsh").mkdir(parents=True)
            repo_link = repo_home / ".dsh" / "AGENTS.md"
            repo_link.symlink_to(ROOT / "claude" / "CLAUDE.md")
            repo_result = self.run_shared_install(self.shared_env(repo_home), probe)
            self.assertEqual(0, repo_result.returncode, repo_result.stdout + repo_result.stderr)
            self.assertTrue(repo_link.is_symlink())
            self.assertIn("keeps repo link", repo_result.stdout)

            own_home = probe / "own-policy-home"
            (own_home / ".dsh").mkdir(parents=True)
            own_policy = own_home / ".dsh" / "AGENTS.md"
            own_policy.write_text("# my own global instructions\n", encoding="utf-8")
            own_result = self.run_shared_install(self.shared_env(own_home), probe)
            self.assertEqual(0, own_result.returncode, own_result.stdout + own_result.stderr)
            self.assertEqual("# my own global instructions\n", own_policy.read_text(encoding="utf-8"))
            self.assertIn("keeps foreign policy", own_result.stdout)
            self.assertIn("keeps foreign link", foreign_result.stdout)


    def test_platform_entrypoints_and_hook_sources_exist(self):
        expected = [
            ROOT / "install.cmd",
            ROOT / "scripts" / "install.ps1",
            ROOT / "scripts" / "install.sh",
            ROOT / "tooling" / "shell-guardrails" / "scripts" / "guard-shell.py",
            ROOT / "tooling" / "shell-guardrails" / "scripts" / "block-legacy-cli.ps1",
            ROOT / "tooling" / "shell-guardrails" / "scripts" / "block-legacy-cli.sh",
            ROOT / "tooling" / "shell-guardrails" / "scripts" / "block-dangerous-git.ps1",
            ROOT / "tooling" / "shell-guardrails" / "scripts" / "block-dangerous-git.sh",
        ]
        self.assertEqual([], [str(path) for path in expected if not path.is_file()])
        batch = (ROOT / "install.cmd").read_text(encoding="utf-8")
        self.assertIn(r"scripts\install.ps1", batch)
        self.assertIn("where pwsh", batch)

    def test_unix_dry_run_accepts_a_new_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp)
            target = probe / "skills"
            target.mkdir()
            self.require_symlink_privilege(probe)
            stale = target / "verify-artifacts.sh"
            stale.write_text("keep during dry-run\n", encoding="utf-8")
            (target / "atk").symlink_to(ROOT / "engineering" / "atk", target_is_directory=True)
            (target / "merge-conflicts").symlink_to(
                ROOT / "engineering" / "merge-conflicts", target_is_directory=True
            )
            (target / "foreign-skill").symlink_to(
                Path(str(ROOT) + "-other") / "skill", target_is_directory=True
            )
            result = subprocess.run(
                [
                    self.bash_executable(),
                    str(ROOT / "scripts" / "install.sh"),
                    "--dry-run",
                    "--target",
                    str(target),
                    "--claude-root",
                    str(probe / "claude"),
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(
                0,
                result.returncode,
                "bash=%s\n--- stdout ---\n%s\n--- stderr ---\n%s"
                % (self.bash_executable(), result.stdout, result.stderr),
            )
            self.assertIn("Found 30 skills", result.stdout)
            self.assertIn("Link brief", result.stdout)
            self.assertIn("Link sharpen", result.stdout)
            self.assertIn("Link conflicts", result.stdout)
            self.assertIn("Recreate link atk", result.stdout)
            self.assertIn("Remove orphan link", result.stdout)
            self.assertNotIn("Remove orphan link: " + str(target / "foreign-skill"), result.stdout)
            self.assertTrue(stale.is_file())
            self.assertFalse((probe / "claude").exists())
            self.assertNotIn("eval_metrics.py", result.stdout)
            self.assertNotIn("(agents)", result.stdout)
            self.assertNotIn("(DSH)", result.stdout)

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 is unavailable")
    def test_windows_dry_run_accepts_a_new_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp)
            target = probe / "skills"
            target.mkdir()
            self.require_symlink_privilege(probe)
            stale = target / "verify-artifacts.ps1"
            stale.write_text("keep during dry-run\n", encoding="utf-8")
            (target / "atk").symlink_to(ROOT / "engineering" / "atk", target_is_directory=True)
            (target / "merge-conflicts").symlink_to(
                ROOT / "engineering" / "merge-conflicts", target_is_directory=True
            )
            (target / "foreign-skill").symlink_to(
                Path(str(ROOT) + "-other") / "skill", target_is_directory=True
            )
            result = subprocess.run(
                [
                    "pwsh",
                    "-NoProfile",
                    "-File",
                    str(ROOT / "scripts" / "install.ps1"),
                    "-DryRun",
                    "-Target",
                    str(target),
                    "-ClaudeRoot",
                    str(probe / "claude"),
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn("Found 30 skills", result.stdout)
            self.assertIn("Link brief", result.stdout)
            self.assertIn("Link sharpen", result.stdout)
            self.assertIn("Link conflicts", result.stdout)
            self.assertIn("Recreate link atk", result.stdout)
            self.assertIn("Remove orphan link", result.stdout)
            self.assertNotIn("Remove orphan link: " + str(target / "foreign-skill"), result.stdout)
            self.assertTrue(stale.is_file())
            self.assertFalse((probe / "claude").exists())
            self.assertNotIn("eval_metrics.py", result.stdout)
            self.assertNotIn(str(Path.home() / ".agents" / "skills"), result.stdout)

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell parser is unavailable")
    def test_windows_installer_parses_under_legacy_ansi_decoding(self):
        result = subprocess.run(
            [
                "pwsh", "-NoProfile", "-Command",
                "$source = [IO.File]::ReadAllBytes($env:COSMOS_INSTALLER_PATH); "
                "$decoded = [Text.Encoding]::GetEncoding(1252).GetString($source); "
                "$tokens = $null; $errors = $null; "
                "[Management.Automation.Language.Parser]::ParseInput("
                "$decoded, [ref]$tokens, [ref]$errors) | Out-Null; "
                "if ($errors.Count) { $errors | Out-String | Write-Output; exit 1 }",
            ],
            env={**os.environ, "COSMOS_INSTALLER_PATH": str(ROOT / "scripts" / "install.ps1")},
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
