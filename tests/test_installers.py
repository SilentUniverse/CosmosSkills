import json
import os
import re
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
            retired = ("workflow_contract.py", "historical_proof.py", "workflow_runtime.py", "workflow_batch.py", "checkpoint_store.py", "workflow_managed.py",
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
                "ARTIFACT-FORMAT.md", "evidence.py", "feature_doc.py",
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
            admitted = subprocess.run([sys.executable, "-I", "-B", str(target / "workflow-state.py"),
                                       "start", str(project), "demo", "T1"],
                                      cwd=probe, env=env, capture_output=True, text=True, encoding="utf-8", timeout=15)
            self.assertEqual(0, admitted.returncode, admitted.stdout + admitted.stderr)
            self.assertEqual("T1", json.loads(admitted.stdout)["unit"])
            self.assertEqual(original, issue.read_bytes())
            closed = subprocess.run([sys.executable, "-I", "-B", str(target / "workflow-state.py"),
                                     "close", str(project), "demo", "T1", "--evidence", "missing.json; AC 1"],
                                    cwd=probe, env=env, capture_output=True, text=True, encoding="utf-8", timeout=15)
            self.assertNotEqual(0, closed.returncode)
            self.assertEqual(original, issue.read_bytes())
            self.assertFalse((project / ".scratch/batches").exists())
            for name in retired:
                self.assertEqual(foreign_content, (target / name).read_bytes(), name)
                self.assertIn("Kept retired helper (ownership unproven): " + str(target / name), installed.stdout)
            for script in ("evidence.py", "verify-artifacts.py"):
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
                [sys.executable, "-B", "-c", "import evidence, feature_doc"],
                cwd=target,
                env={key: value for key, value in os.environ.items() if key != "PYTHONPATH"},
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, imported.returncode, imported.stderr)
            for script in ("workflow-state.py", "evidence.py"):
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
            ROOT / "uninstall.cmd",
            ROOT / "scripts" / "install.ps1",
            ROOT / "scripts" / "install.sh",
            ROOT / "scripts" / "uninstall.ps1",
            ROOT / "scripts" / "uninstall.sh",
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
        un_batch = (ROOT / "uninstall.cmd").read_text(encoding="utf-8")
        self.assertIn(r"scripts\uninstall.ps1", un_batch)
        self.assertIn("where pwsh", un_batch)

    def test_uninstaller_policy_helpers_match_installer(self):
        install_sh = (ROOT / "scripts" / "install.sh").read_text(encoding="utf-8")
        uninstall_sh = (ROOT / "scripts" / "uninstall.sh").read_text(encoding="utf-8")
        install_ps = (ROOT / "scripts" / "install.ps1").read_text(encoding="utf-8")
        uninstall_ps = (ROOT / "scripts" / "uninstall.ps1").read_text(encoding="utf-8")
        for var_re in (r'POLICY_HELPERS=\(([^)]+)\)', r'RETIRED_HELPERS=\(([^)]+)\)'):
            in_m = re.search(var_re, install_sh)
            un_m = re.search(var_re, uninstall_sh)
            self.assertIsNotNone(in_m)
            self.assertIsNotNone(un_m)
            self.assertEqual(set(re.findall(r'"([^"]+)"', in_m.group(1))), set(re.findall(r'"([^"]+)"', un_m.group(1))))
        for var_re in (r'\$policyHelpers\s*=\s*@\(([^)]+)\)', r'\$retiredHelpers\s*=\s*@\(([^)]+)\)'):
            in_m = re.search(var_re, install_ps)
            un_m = re.search(var_re, uninstall_ps)
            self.assertIsNotNone(in_m)
            self.assertIsNotNone(un_m)
            self.assertEqual(set(re.findall(r'"([^"]+)"', in_m.group(1))), set(re.findall(r'"([^"]+)"', un_m.group(1))))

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
        for rel in ("scripts/install.ps1", "scripts/uninstall.ps1"):
            with self.subTest(script=rel):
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
                    env={**os.environ, "COSMOS_INSTALLER_PATH": str(ROOT / rel)},
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    @unittest.skipIf(os.name == "nt", "Unix uninstaller")
    def test_unix_uninstall_roundtrip_and_ownership_safety(self):
        with tempfile.TemporaryDirectory(prefix="cosmos uninstall 空格 ") as tmp:
            probe = Path(tmp).resolve()
            home = self.shared_home(probe)
            env = self.shared_env(home)
            installed = self.run_shared_install(env, probe)
            self.assertEqual(0, installed.returncode, installed.stdout + installed.stderr)

            claude_skills = home / ".claude" / "skills"
            agents_skills = home / ".agents" / "skills"
            zcode_skills = home / ".zcode" / "skills"
            zcode_skills.mkdir(parents=True, exist_ok=True)
            (zcode_skills / "brief").symlink_to(ROOT / "workflow" / "brief", target_is_directory=True)

            foreign_target = probe / "external-skill"
            foreign_target.mkdir()
            (claude_skills / "foreign-skill").symlink_to(foreign_target, target_is_directory=True)
            (claude_skills / "my-real-skill").mkdir()
            (claude_skills / "my-real-skill" / "SKILL.md").write_text("# user skill\n", encoding="utf-8")
            backup_dir = claude_skills / "_backup-20260101-000000"
            backup_dir.mkdir()
            (backup_dir / "old.txt").write_text("backup\n", encoding="utf-8")
            (claude_skills / "workflow_contract.py").write_text("# user retired copy\n", encoding="utf-8")

            custom_ref = home / ".claude" / "references" / "custom.md"
            custom_ref.write_text("# user reference\n", encoding="utf-8")

            codex_agents = home / ".codex" / "AGENTS.md"
            codex_agents.parent.mkdir(parents=True)
            codex_agents.write_text("# user codex policy\n", encoding="utf-8")

            cosmos_models = home / ".cosmos" / "models.json"
            cosmos_models.parent.mkdir(parents=True)
            cosmos_models.write_text(
                json.dumps({"schema_version": 1, "slots": {"deep": "inherit-parent", "fast": "inherit-parent"}}),
                encoding="utf-8",
            )

            claude_settings = home / ".claude" / "settings.json"
            claude_settings.write_text(
                json.dumps({
                    "theme": "dark",
                    "hooks": {
                        "PreToolUse": [
                            {"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 \"~/.claude/hooks/guard-shell.py\""}]},
                            {"matcher": "Write", "hooks": [{"type": "command", "command": "echo user-hook"}]},
                        ]
                    },
                }),
                encoding="utf-8",
            )

            zcode_config = home / ".zcode" / "cli" / "config.json"
            zcode_config.parent.mkdir(parents=True)
            zcode_config.write_text(
                json.dumps({
                    "profile": "default",
                    "hooks": {
                        "enabled": True,
                        "events": {
                            "PreToolUse": [
                                {"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 \"/Users/x/.claude/hooks/guard-shell.py\""}]}
                            ]
                        },
                    },
                }),
                encoding="utf-8",
            )

            dry = subprocess.run(
                [self.bash_executable(), str(ROOT / "scripts" / "uninstall.sh"), "--dry-run"],
                cwd=probe, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, dry.returncode, dry.stdout + dry.stderr)
            self.assertIn("[DryRun] Remove link:", dry.stdout)
            self.assertIn("[DryRun] Prune Cosmos hooks from:", dry.stdout)
            self.assertTrue((claude_skills / "brief").is_symlink())
            self.assertTrue(cosmos_models.is_file())

            cancelled = subprocess.run(
                [self.bash_executable(), str(ROOT / "scripts" / "uninstall.sh")],
                cwd=probe, env=env, input="n\n", text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, cancelled.returncode, cancelled.stdout + cancelled.stderr)
            self.assertIn("Uninstall cancelled", cancelled.stdout)
            self.assertTrue((claude_skills / "brief").is_symlink())
            self.assertTrue(cosmos_models.is_file())

            applied = subprocess.run(
                [self.bash_executable(), str(ROOT / "scripts" / "uninstall.sh"), "--yes"],
                cwd=probe, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, applied.returncode, applied.stdout + applied.stderr)
            self.assertIn("Local repository kept at:", applied.stdout)

            self.assertFalse((claude_skills / "brief").exists() or (claude_skills / "brief").is_symlink())
            self.assertFalse((agents_skills / "brief").exists() or (agents_skills / "brief").is_symlink())
            self.assertFalse((zcode_skills / "brief").exists() or (zcode_skills / "brief").is_symlink())
            self.assertFalse((claude_skills / "ARTIFACT-FORMAT.md").exists())
            self.assertFalse((agents_skills / "feature_doc.py").exists())
            self.assertFalse((home / ".claude" / "CLAUDE.md").exists())
            self.assertFalse((home / ".claude" / "references" / "delegation.md").exists())
            self.assertFalse((home / ".claude" / "hooks").exists())
            self.assertFalse((home / ".zcode" / "AGENTS.md").exists())
            self.assertFalse((home / ".dsh" / "AGENTS.md").exists())
            self.assertFalse(cosmos_models.exists())
            self.assertFalse((home / ".cosmos").exists())

            self.assertTrue((claude_skills / "foreign-skill").is_symlink())
            self.assertTrue((claude_skills / "my-real-skill" / "SKILL.md").is_file())
            self.assertTrue((backup_dir / "old.txt").is_file())
            self.assertTrue((claude_skills / "workflow_contract.py").is_file())
            self.assertTrue(custom_ref.is_file())
            self.assertEqual("# user codex policy\n", codex_agents.read_text(encoding="utf-8"))

            settings_after = json.loads(claude_settings.read_text(encoding="utf-8"))
            self.assertEqual("dark", settings_after["theme"])
            self.assertEqual(1, len(settings_after["hooks"]["PreToolUse"]))
            self.assertEqual("Write", settings_after["hooks"]["PreToolUse"][0]["matcher"])

            zcode_after = json.loads(zcode_config.read_text(encoding="utf-8"))
            self.assertEqual({"profile": "default"}, zcode_after)

            again = subprocess.run(
                [self.bash_executable(), str(ROOT / "scripts" / "uninstall.sh"), "--yes"],
                cwd=probe, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, again.returncode, again.stdout + again.stderr)
            self.assertIn("Nothing to remove.", again.stdout)

    @unittest.skipIf(os.name == "nt", "Unix uninstaller")
    def test_unix_uninstall_isolated_mode_and_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp).resolve()
            home = self.shared_home(probe)
            env = self.shared_env(home)
            target = probe / "custom-skills"
            claude_root = probe / "custom-claude"
            target.mkdir()
            (home / ".cosmos").mkdir()
            sentinel_models = home / ".cosmos" / "models.json"
            sentinel_models.write_text('{"schema_version":1,"slots":{"deep":"x"}}\n', encoding="utf-8")

            installed = subprocess.run(
                [self.bash_executable(), str(ROOT / "scripts" / "install.sh"),
                 "--target", str(target), "--claude-root", str(claude_root)],
                cwd=probe, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, installed.returncode, installed.stdout + installed.stderr)

            (claude_root / "CLAUDE.md").write_text("# heavily customized policy\n", encoding="utf-8")
            (target / "workflow_contract.py").write_text("# old copy\n", encoding="utf-8")
            foreign = probe / "foreign"
            foreign.mkdir()
            (target / "foreign-link").symlink_to(foreign, target_is_directory=True)

            no_force = subprocess.run(
                [self.bash_executable(), str(ROOT / "scripts" / "uninstall.sh"),
                 "--target", str(target), "--claude-root", str(claude_root), "--yes"],
                cwd=probe, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, no_force.returncode, no_force.stdout + no_force.stderr)
            self.assertTrue((claude_root / "CLAUDE.md").is_file())
            self.assertTrue((target / "workflow_contract.py").is_file())
            self.assertTrue(sentinel_models.is_file())

            with_force = subprocess.run(
                [self.bash_executable(), str(ROOT / "scripts" / "uninstall.sh"),
                 "--target", str(target), "--claude-root", str(claude_root), "--yes", "--force"],
                cwd=probe, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, with_force.returncode, with_force.stdout + with_force.stderr)
            self.assertFalse((claude_root / "CLAUDE.md").exists())
            self.assertFalse((target / "workflow_contract.py").exists())
            self.assertTrue((target / "foreign-link").is_symlink())
            self.assertTrue(sentinel_models.is_file())

    @unittest.skipIf(os.name == "nt", "Unix uninstaller")
    def test_unix_uninstall_dsh_home_and_managed_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp).resolve()
            home = self.shared_home(probe)
            dsh_home = probe / "custom-dsh"
            dsh_home.mkdir()
            env = self.shared_env(home)
            env["DSH_HOME"] = str(dsh_home)

            managed = dsh_home / "AGENTS.md"
            managed.symlink_to(home / ".zcode" / "AGENTS.md")
            installed = self.run_shared_install(env, probe)
            self.assertEqual(0, installed.returncode, installed.stdout + installed.stderr)
            self.assertTrue(managed.is_symlink())

            uninstalled = subprocess.run(
                [self.bash_executable(), str(ROOT / "scripts" / "uninstall.sh"), "--yes"],
                cwd=probe, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, uninstalled.returncode, uninstalled.stdout + uninstalled.stderr)
            self.assertFalse(managed.exists() or managed.is_symlink())
            self.assertFalse((home / ".zcode" / "AGENTS.md").exists())

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 is unavailable")
    def test_windows_uninstall_pwsh_roundtrip_and_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp).resolve()
            self.require_symlink_privilege(probe)
            target = probe / "skills"
            claude_root = probe / "claude"
            target.mkdir()

            installed = subprocess.run(
                [
                    "pwsh", "-NoProfile", "-File", str(ROOT / "scripts" / "install.ps1"),
                    "-Target", str(target), "-ClaudeRoot", str(claude_root),
                ],
                cwd=probe, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, installed.returncode, installed.stdout + installed.stderr)
            if os.name != "nt":
                (target / "brief").symlink_to(ROOT / "workflow" / "brief", target_is_directory=True)
            (target / "orphan-cosmos").symlink_to(ROOT / "engineering" / "removed-skill", target_is_directory=True)

            foreign_dir = probe / "foreign-skill"
            foreign_dir.mkdir()
            (target / "foreign-skill").symlink_to(foreign_dir, target_is_directory=True)
            (target / "real-skill").mkdir()
            (target / "real-skill" / "note.txt").write_text("keep\n", encoding="utf-8")
            (target / "workflow_contract.py").write_text("# retired user copy\n", encoding="utf-8")
            (claude_root / "CLAUDE.md").write_text("# user edited policy\n", encoding="utf-8")
            settings_path = claude_root / "settings.json"
            settings_path.write_text(
                json.dumps({
                    "hooks": {
                        "PreToolUse": [
                            {"matcher": "Bash", "hooks": [{"type": "command", "command": f'python "{claude_root}/hooks/guard-shell.py"'}]},
                            {"matcher": "Edit", "hooks": [{"type": "command", "command": "echo keep-me"}]},
                        ]
                    }
                }),
                encoding="utf-8",
            )

            dry = subprocess.run(
                [
                    "pwsh", "-NoProfile", "-File", str(ROOT / "scripts" / "uninstall.ps1"),
                    "-DryRun", "-Target", str(target), "-ClaudeRoot", str(claude_root),
                ],
                cwd=probe, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, dry.returncode, dry.stdout + dry.stderr)
            self.assertIn("[DryRun] Remove link:", dry.stdout)
            self.assertTrue(os.path.lexists(target / "brief") and (target / "brief" / "SKILL.md").is_file())

            cancelled = subprocess.run(
                [
                    "pwsh", "-NoProfile", "-File", str(ROOT / "scripts" / "uninstall.ps1"),
                    "-Target", str(target), "-ClaudeRoot", str(claude_root),
                ],
                cwd=probe, input="n\n", text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, cancelled.returncode, cancelled.stdout + cancelled.stderr)
            self.assertIn("Uninstall cancelled", cancelled.stdout)
            self.assertTrue(os.path.lexists(target / "brief") and (target / "brief" / "SKILL.md").is_file())

            applied = subprocess.run(
                [
                    "pwsh", "-NoProfile", "-File", str(ROOT / "scripts" / "uninstall.ps1"),
                    "-Yes", "-Target", str(target), "-ClaudeRoot", str(claude_root),
                ],
                cwd=probe, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, applied.returncode, applied.stdout + applied.stderr)
            self.assertFalse(os.path.lexists(target / "brief"))
            self.assertFalse(os.path.lexists(target / "orphan-cosmos"))
            self.assertTrue((ROOT / "workflow" / "brief" / "SKILL.md").is_file())
            self.assertFalse((target / "ARTIFACT-FORMAT.md").exists())
            self.assertFalse((claude_root / "hooks").exists())
            self.assertFalse((claude_root / "references").exists())
            self.assertTrue((claude_root / "CLAUDE.md").is_file())
            self.assertTrue((target / "workflow_contract.py").is_file())
            self.assertTrue((target / "foreign-skill").is_symlink())
            self.assertTrue((target / "real-skill" / "note.txt").is_file())

            parsed_settings = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertIsInstance(parsed_settings["hooks"]["PreToolUse"], list)
            self.assertEqual(1, len(parsed_settings["hooks"]["PreToolUse"]))
            self.assertEqual("Edit", parsed_settings["hooks"]["PreToolUse"][0]["matcher"])

            forced = subprocess.run(
                [
                    "pwsh", "-NoProfile", "-File", str(ROOT / "scripts" / "uninstall.ps1"),
                    "-Yes", "-Force", "-Target", str(target), "-ClaudeRoot", str(claude_root),
                ],
                cwd=probe, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, forced.returncode, forced.stdout + forced.stderr)
            self.assertFalse((claude_root / "CLAUDE.md").exists())
            self.assertFalse((target / "workflow_contract.py").exists())
            self.assertTrue((target / "foreign-skill").is_symlink())
            self.assertTrue((target / "real-skill" / "note.txt").is_file())

    @unittest.skipIf(os.name == "nt", "PowerShell $HOME ignores env override on Windows")
    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 is unavailable")
    def test_windows_uninstall_pwsh_shared_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp).resolve()
            self.require_symlink_privilege(probe)
            home = self.shared_home(probe)
            env = self.shared_env(home)

            installed = subprocess.run(
                ["pwsh", "-NoProfile", "-File", str(ROOT / "scripts" / "install.ps1")],
                cwd=probe, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, installed.returncode, installed.stdout + installed.stderr)
            (home / ".claude" / "skills" / "brief").symlink_to(ROOT / "workflow" / "brief", target_is_directory=True)
            (home / ".agents" / "skills" / "brief").symlink_to(ROOT / "workflow" / "brief", target_is_directory=True)

            (home / ".dsh" / "AGENTS.md").write_text(
                (ROOT / "claude" / "CLAUDE.md").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            models_json = home / ".cosmos" / "models.json"
            models_json.parent.mkdir(parents=True)
            models_json.write_text('{"schema_version": 1, "slots": {"deep": "inherit-parent"}}\n', encoding="utf-8")

            zcode_cfg = home / ".zcode" / "cli" / "config.json"
            zcode_cfg.parent.mkdir(parents=True)
            zcode_cfg.write_text(
                json.dumps({
                    "hooks": {
                        "enabled": True,
                        "events": {
                            "PreToolUse": [
                                {"matcher": "Bash", "hooks": [{"type": "command", "command": f'python "{home}/.claude/hooks/guard-shell.py"'}]}
                            ]
                        },
                    }
                }),
                encoding="utf-8",
            )

            uninstalled = subprocess.run(
                ["pwsh", "-NoProfile", "-File", str(ROOT / "scripts" / "uninstall.ps1"), "-Yes"],
                cwd=probe, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, uninstalled.returncode, uninstalled.stdout + uninstalled.stderr)
            self.assertFalse((home / ".claude" / "skills" / "brief").exists() or (home / ".claude" / "skills" / "brief").is_symlink())
            self.assertFalse((home / ".agents" / "skills" / "brief").exists() or (home / ".agents" / "skills" / "brief").is_symlink())
            self.assertFalse((home / ".zcode" / "AGENTS.md").exists())
            self.assertFalse((home / ".dsh" / "AGENTS.md").exists())
            self.assertFalse(models_json.exists())
            self.assertFalse((home / ".cosmos").exists())
            self.assertEqual({}, json.loads(zcode_cfg.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
