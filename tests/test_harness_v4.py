"""Comprehensive tests for Zero-NIH SDLC Harness v4.0 (`hook_engine`, `ast-grep`, `ruff`, `install`)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

HARNESS_DIR = Path(__file__).resolve().parents[1]
HOOK_ENGINE_PY = HARNESS_DIR / "hooks" / "hook_engine.py"
CHECK_GATE_PY = HARNESS_DIR / "tools" / "check_gate.py"
INSTALL_PY = HARNESS_DIR / "install.py"


def _run_hook(runtime: str, event: str, payload: dict, extra_args: list[str] | None = None, env_extra: dict | None = None) -> dict:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env_extra or {})}
    res = subprocess.run(
        [sys.executable, "-B", str(HOOK_ENGINE_PY), "--runtime", runtime, "--event", event, *(extra_args or [])],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=True,
    )
    return json.loads(res.stdout)


class HarnessV4ZeroNihTest(unittest.TestCase):
    def test_canonical_manifest_and_custom_loc_budget(self) -> None:
        res = subprocess.run(
            [sys.executable, "-B", str(INSTALL_PY), "--canonical-only", "--check", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["version"], "4.0.0")
        self.assertEqual(payload["status"], "pass")

        # Anti-NIH LOC budget: tools/ (<700 lines, -86% vs v3.4) & total core (<1600 lines, -75% vs 6380)
        tool_files = [
            HARNESS_DIR / "tools" / "safety_rules.py",
            HARNESS_DIR / "tools" / "diff_guard.py",
            HARNESS_DIR / "tools" / "check_gate.py",
        ]
        tools_loc = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in tool_files)
        self.assertLess(tools_loc, 700, f"Zero-NIH tools/ grew to {tools_loc} lines!")
        all_core = [*tool_files, HARNESS_DIR / "install.py", HARNESS_DIR / "hooks" / "hook_engine.py"]
        total_loc = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in all_core)
        self.assertLess(total_loc, 1600, f"Zero-NIH core Python grew to {total_loc} lines!")

        # Self-dogfood: harness/ itself must ALWAYS pass `--strict-all` (including C901 <= 15!)
        dogfood = subprocess.run(
            [sys.executable, "-B", str(CHECK_GATE_PY), "--root", str(HARNESS_DIR), "--strict-all", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(dogfood.returncode, 0, f"Harness failed its own --strict-all gate: {dogfood.stdout}")

    def test_safety_hook_blocks_dotenv_and_destructive_commands_but_allows_example(self) -> None:
        for bad_path in ("d:/app/.env", "d:/app/.env::$DATA", "d:/app/.envrc", "d:/app/.env_local", "d:/app/.env-prod"):
            deny_env = _run_hook("antigravity", "pre_tool", {"toolName": "read_file", "toolInput": {"Path": bad_path}})
            self.assertEqual(deny_env["decision"], "deny", f"Expected Tier-0 block on {bad_path}")

        allow_ex = _run_hook("antigravity", "pre_tool", {"toolName": "read_file", "toolInput": {"Path": "d:/app/.env.example"}})
        self.assertEqual(allow_ex["decision"], "allow")

        for bad_cmd in (
            "rm -rf /",
            "type d:/app/.env::$DATA",
            "cat .envrc",
            "type .env.",
            "cat {.env,.env.local}",
            "Test-Path (Out-Host -InputObject (Get-Content .env))",
        ):
            deny_rm = _run_hook("claude", "pre_tool", {"tool_name": "Bash", "tool_input": {"command": bad_cmd}})
            self.assertEqual(deny_rm["hookSpecificOutput"]["permissionDecision"], "deny", f"Expected block on {bad_cmd}")

        for bad_git in (
            'git commit -m "wip" --no-verify',
            "git push origin main --no-verify",
            "git push origin -- +HEAD:main",
            "git push -f origin -- main",
            "git -C repo commit --no-verify",
            'git "-C" repo commit --no-verify',
            "git -c user.name=x commit -n -m wip",
            "git -C studio push origin main --no-verify",
            "git -C studio push --force origin main",
            'git commit --amend -nm "wip"',
            "git commit -F msg.txt -n",
            'git commit --author "A B" -n',
            'bash -c "git commit -m wip --no-verify"',
            'bash -lc "git commit --no-verify"',
            'sh -ec "git commit --no-verify"',
            'powershell.exe -Command "git commit --no-verify"',
            "powershell.exe -Command git commit --no-verify",
            "pwsh -c git commit --no-verify",
            "cmd /c git commit --no-verify",
            "sudo -u root git commit --no-verify",
            "env -u GIT_DIR git commit --no-verify",
            "env GIT_AUTHOR_NAME=x git commit --no-verify",
            "(git commit --no-verify)",
            "$(git commit --no-verify)",
            "git -C repo reset --hard origin/main",
            "git reset origin/main --hard",
            'git commit -n -m "wip"',
            'git commit -am "wip" -n',
            'git commit -nm "wip"',
        ):
            res = _run_hook("antigravity", "pre_tool", {"toolName": "run_command", "toolInput": {"CommandLine": bad_git}})
            self.assertEqual(res["decision"], "deny", f"Expected safety block on: {bad_git}")

        for safe_git in (
            'git commit -m "block --no-verify bypass"',
            'git commit -m "fix -n flag parsing"',
            "git log -n 5",
            "git push -n origin main",
        ):
            ok = _run_hook("antigravity", "pre_tool", {"toolName": "run_command", "toolInput": {"CommandLine": safe_git}})
            self.assertEqual(ok["decision"], "allow", f"Unexpected false positive on: {safe_git}")

    def test_stop_gate_enforces_deliverables_authenticity_and_canary_invalidation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sid = "test_deliv_stop_v4"
            fl = root / "docs" / "feature_list.json"
            fl.parent.mkdir(parents=True)
            doc = {
                "project": "studio",
                "schema_version": "4.0",
                "profile": "lean",
                "target_url": "https://datastudio.gem-corp.tech",
                "non_goals": [],
                "deliverables": [
                    {"id": "D-001", "requirement": "Deploy multi-user auth on live domain", "env": "live", "status": "pending", "evidence": ""},
                    {"id": "D-002", "requirement": "Full-flow production video", "env": "live", "status": "pending", "evidence": ""},
                ],
                "features": [{"id": "F-001", "status": "verified", "passes": True}],
            }
            fl.write_text(json.dumps(doc), encoding="utf-8")

            # Passing local pytest MUST NOT allow Stop when deliverables or live canary are pending
            _run_hook(
                "antigravity",
                "post_tool",
                {"cwd": tmp, "conversationId": sid, "toolName": "run_command", "toolInput": {"CommandLine": "pytest -q"}, "toolResponse": {"exitCode": 0}},
            )
            s1 = _run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": sid})
            self.assertEqual(s1.get("decision"), "continue")
            self.assertIn("(D-001): deliverable status is 'pending'", s1["reason"])
            self.assertIn("target_url", s1["reason"])

            # Fake local/mock evidence on a live deliverable MUST be rejected by Stop gate
            doc["deliverables"][0] = {**doc["deliverables"][0], "status": "verified", "evidence": "Verified on https://datastudio.gem-corp.tech/healthz"}
            doc["deliverables"][1] = {**doc["deliverables"][1], "status": "verified", "evidence": "Recorded on http://127.0.0.1:8090 + fake_linkedin.py"}
            fl.write_text(json.dumps(doc), encoding="utf-8")
            s2 = _run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": sid})
            self.assertEqual(s2.get("decision"), "continue")
            self.assertIn("local/mock evidence", s2["reason"])

            # Real evidence fixed, but faking --canary-url via localhost, echo, --help, or shell pipes MUST NOT unblock Stop
            doc["deliverables"][1]["evidence"] = "Captured live 1080p full flow across https://datastudio.gem-corp.tech + chatgpt.com"
            fl.write_text(json.dumps(doc), encoding="utf-8")
            for spoof_cmd in (
                "python -B harness/tools/check_gate.py --root . --canary-url http://127.0.0.1:8090",
                "echo check_gate.py --canary-url https://datastudio.gem-corp.tech",
                "python -B harness/tools/check_gate.py --canary-url https://datastudio.gem-corp.tech --help",
                "python -B harness/tools/check_gate.py --canary-url https://datastudio.gem-corp.tech || true",
                "python -B harness/tools/check_gate.py --canary-url https://datastudio.gem-corp.tech | head -n 5",
                "python -B harness/tools/check_gate.py --fast --canary-url https://datastudio.gem-corp.tech --canary-url=",
                "python -B harness/tools/check_gate.py --fast # --canary-url https://datastudio.gem-corp.tech",
                "python -B harness/tools/check_gate.py --fast --canary-url https://datastudio.gem-corp.tech",
                'python -B harness/tools/check_gate.py --root "nonexistent --canary-url https://datastudio.gem-corp.tech"',
                "python -B harness/tools/check_gate.py --root /tmp/empty --canary-url https://datastudio.gem-corp.tech",
                "python -B harness/tools/check_gate.py --canary-url https://datastudio.gem-corp.tech --hel",
                'python -B harness/tools/check_gate.py --canary-url https://datastudio.gem-corp.tech --canary ""',
                "python -B harness/tools/check_gate.py --fa --canary-url https://datastudio.gem-corp.tech",
                "python -B harness/tools/check_gate.py --ro /tmp/empty --canary-url https://datastudio.gem-corp.tech",
                "uv run --help harness/tools/check_gate.py --canary-url https://datastudio.gem-corp.tech",
                "python -B /tmp/check_gate.py --canary-url https://datastudio.gem-corp.tech",
            ):
                _run_hook(
                    "antigravity",
                    "post_tool",
                    {"cwd": tmp, "conversationId": sid, "toolName": "run_command", "toolInput": {"CommandLine": spoof_cmd}, "toolResponse": {"exitCode": 0}},
                )
                s3 = _run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": sid})
                self.assertEqual(s3.get("decision"), "continue", f"Spoof command unblocked Stop: {spoof_cmd}")

            # Antigravity text exit-code 1 (including >400-char truncated preamble) & in-flight async background output MUST NOT record canary
            long_preamble = "The tool's output was truncated due to being too long. " + ("x" * 380) + "\nCreated At: 2026-11-30\nCompleted At: 2026-11-30\nCommand exited with code 1.\n\nCommand output:\nFAIL"
            for raw_out in (
                "Created At: 2026-11-30\nCompleted At: 2026-11-30\nCommand exited with code 1.\n\nFAIL",
                long_preamble,
                "Tool is running as a background task with task id: task-99\nLog output:\n...",
            ):
                _run_hook(
                    "antigravity",
                    "post_tool",
                    {
                        "cwd": tmp,
                        "conversationId": sid,
                        "toolName": "run_command",
                        "toolInput": {"CommandLine": "python -B harness/tools/check_gate.py --root . --canary-url https://datastudio.gem-corp.tech"},
                        "output": raw_out,
                    },
                )
                self.assertEqual(_run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": sid}).get("decision"), "continue")

            # Malformed status/env/empty deliverables/non-list features/local-downgrade/0-byte artifacts MUST also block Stop
            zero_art = root / "empty.txt"
            zero_art.write_bytes(b"")
            for bad_override in (
                {"deliverables": []},
                {"features": 123},
                {"features": [{"id": "F-001", "status": "verified", "passes": True, "expected_artifacts": ["empty.txt"]}]},
                {"features": [{"id": "F-001", "status": "verified", "passes": True, "expected_artifacts": ["docs"]}]},
                {"features": [{"id": "F-001", "status": "verified", "passes": True, "expected_artifacts": 123}]},
                {"features": [{"id": "F-001", "status": "blocked", "passes": False, "blocked_reason": "ext"}]},
                {"deliverables": [{"id": "D-001", "requirement": "x", "env": "live", "status": "verified", "evidence": "http://127.1:8090"}]},
                {"deliverables": [{"id": "D-001", "requirement": "x", "env": "local", "status": "verified", "evidence": "http://localhost:8090"}]},
                {"deliverables": [{"id": "D-001", "requirement": "x", "env": "live", "status": "done", "evidence": "ok"}]},
                {"deliverables": [{"id": "D-001", "requirement": "x", "env": "prod", "status": "verified", "evidence": "http://localhost:8090"}]},
            ):
                fl.write_text(json.dumps({**doc, **bad_override}), encoding="utf-8")
                self.assertEqual(_run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": sid}).get("decision"), "continue")
            fl.write_text(json.dumps(doc), encoding="utf-8")

            # Passing real --canary-url via uv run --directory unblocks Stop
            _run_hook(
                "antigravity",
                "post_tool",
                {
                    "cwd": tmp,
                    "conversationId": sid,
                    "toolName": "run_command",
                    "toolInput": {"CommandLine": "uv run --directory studio python -B harness/tools/check_gate.py --root . --canary-url https://datastudio.gem-corp.tech/"},
                    "toolResponse": {"exitCode": 0},
                },
            )
            self.assertEqual(_run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": sid}), {})

            # Editing source code AFTER canary invalidates canary receipt even if local pytest passes!
            _run_hook("antigravity", "post_tool", {"cwd": tmp, "conversationId": sid, "toolName": "edit_file", "toolInput": {"Path": f"{tmp}/src/auth.py"}})
            _run_hook(
                "antigravity",
                "post_tool",
                {"cwd": tmp, "conversationId": sid, "toolName": "run_command", "toolInput": {"CommandLine": "pytest -q"}, "toolResponse": {"exitCode": 0}},
            )
            s4 = _run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": sid})
            self.assertEqual(s4.get("decision"), "continue")
            self.assertIn("not verified since last edit", s4["reason"])

    def test_unattended_mode_blocks_ask_question_without_stalling(self) -> None:
        out = _run_hook(
            "antigravity",
            "pre_tool",
            {"toolName": "ask_question", "toolInput": {"questions": []}},
            env_extra={"HARNESS_UNATTENDED": "1"},
        )
        self.assertEqual(out["decision"], "deny")
        self.assertIn("Ruling:", out["reason"])

        allowed = _run_hook(
            "antigravity",
            "pre_tool",
            {"toolName": "ask_question", "toolInput": {"questions": []}},
            env_extra={"HARNESS_UNATTENDED": "0"},
        )
        self.assertEqual(allowed["decision"], "allow")

    def test_two_strike_circuit_breaker_and_stop_unverified_edit_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sid = "test_cb_v4"
            fail_payload = {
                "cwd": tmp,
                "conversationId": sid,
                "toolName": "run_command",
                "toolInput": {"CommandLine": "pytest tests/test_broken.py"},
                "toolResponse": {"exitCode": 1},
            }
            _run_hook("antigravity", "post_tool", fail_payload)
            _run_hook("antigravity", "post_tool", fail_payload)

            blocked = _run_hook(
                "antigravity",
                "pre_tool",
                {"cwd": tmp, "conversationId": sid, "toolName": "run_command", "toolInput": {"CommandLine": "pytest tests/test_broken.py"}},
            )
            self.assertEqual(blocked["decision"], "deny")
            self.assertIn("Circuit breaker", blocked["reason"])

            # Code edits reset failure streak and trigger Stop verification gate until tests run
            for idx in (1, 2):
                _run_hook(
                    "antigravity",
                    "post_tool",
                    {"cwd": tmp, "conversationId": sid, "toolName": "edit_file", "toolInput": {"Path": f"{tmp}/app{idx}.py"}},
                )
            stop_blocked = _run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": sid})
            self.assertEqual(stop_blocked.get("decision"), "continue")

            # Passing test resets edits_since_test -> Stop allows completion
            _run_hook(
                "antigravity",
                "post_tool",
                {"cwd": tmp, "conversationId": sid, "toolName": "run_command", "toolInput": {"CommandLine": "pytest -q"}, "toolResponse": {"exitCode": 0}},
            )
            stop_ok = _run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": sid})
            self.assertEqual(stop_ok, {})

    def test_ast_grep_and_ruff_catch_hollow_core_and_ui_slop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "adapters.py").write_text(
                "class DemoSTT:\n    pass\n\n"
                "class SonioxAdapter(DemoSTT):\n"
                "    def run(self):\n"
                "        try:\n"
                "            return 1 / 0\n"
                "        except Exception:\n"
                "            return 0\n",
                encoding="utf-8",
            )
            (root / "src" / "ws.py").write_text(
                "async def stream(ws):\n"
                "    while True:\n"
                "        msg = await ws.receive()\n"
                '        if msg.get("bytes") is not None:\n'
                "            continue\n",
                encoding="utf-8",
            )
            (root / "web" / "src").mkdir(parents=True)
            (root / "web" / "package.json").write_text(
                json.dumps({"dependencies": {"@base-ui/react": "^1.9.0", "react": "^19.0.0"}}),
                encoding="utf-8",
            )
            (root / "web" / "src" / "Page.tsx").write_text(
                "export function Page() {\n"
                "  return (\n"
                '    <div style={{ color: "red" }}>\n'
                "      <h2>Neutral Provider Adapters (.env Pluggable)</h2>\n"
                '      <input type="file" className="mt-2 block" />\n'
                "    </div>\n"
                "  );\n"
                "}\n",
                encoding="utf-8",
            )
            res = subprocess.run(
                [sys.executable, "-B", str(CHECK_GATE_PY), "--root", str(root), "--fast", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res.returncode, 1)
            errors = "\n".join(json.loads(res.stdout)["errors"])
            self.assertIn("py-silent-fallback-in-adapter", errors)
            self.assertIn("py-potemkin-demo-subclass", errors)
            self.assertIn("py-ws-discarded-bytes", errors)
            self.assertIn("tsx-dev-jargon-in-ui", errors)
            self.assertIn("tsx-raw-file-input", errors)
            self.assertIn("Design-system shelfware", errors)

    def test_impeccable_dead_url_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = subprocess.run(
                [sys.executable, "-B", str(CHECK_GATE_PY), "--root", tmp, "--url", "http://127.0.0.1:59999", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res.returncode, 1, f"Dead URL must fail closed! Output: {res.stdout}")
            errors = "\n".join(json.loads(res.stdout)["errors"])
            self.assertIn("impeccable detect failed", errors)

    def test_git_diff_deleted_test_file_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init"], cwd=tmp, capture_output=True, check=True)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp, capture_output=True, check=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=tmp, capture_output=True, check=True)
            tfile = root / "tests" / "test_security.py"
            tfile.parent.mkdir()
            tfile.write_text("def test_rbac():\n    assert 1 == 1\n    assert 2 == 2\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=tmp, capture_output=True, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=tmp, capture_output=True, check=True)

            tfile.unlink()
            res = subprocess.run(
                [sys.executable, "-B", str(CHECK_GATE_PY), "--root", tmp, "--fast", "--check-diff-integrity", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res.returncode, 1, f"Deleted test file must fail! Output: {res.stdout}")
            errors = "\n".join(json.loads(res.stdout)["errors"])
            self.assertIn("deleted test file", errors)

    def test_openspec_gate_and_anti_amnesia_hooks(self) -> None:
        handoff_tmpl = (HARNESS_DIR / "templates" / "HANDOFF.md").read_text(encoding="utf-8")
        receipts_tmpl = (HARNESS_DIR / "templates" / "OPS_RECEIPTS.md").read_text(encoding="utf-8")
        agents_tmpl = (HARNESS_DIR / "templates" / "AGENTS.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(handoff_tmpl.splitlines()), 35)
        self.assertIn("Stale-Memory Guard", handoff_tmpl)
        self.assertIn("Invalidated-If", receipts_tmpl)
        self.assertIn("Stale-Memory Guard", agents_tmpl)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "openspec" / "specs" / "auth").mkdir(parents=True)
            (root / "docs").mkdir()
            (root / "docs" / "HANDOFF.md").write_text("# HANDOFF\n", encoding="utf-8")
            (root / "docs" / "OPS_RECEIPTS.md").write_text("# OPS_RECEIPTS\n", encoding="utf-8")

            ss = _run_hook("antigravity", "session_start", {"cwd": tmp, "conversationId": "os_test"})
            injected = ss["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("Anti-Amnesia State", injected)
            self.assertIn("openspec", injected)
            self.assertIn("docs/HANDOFF.md", injected)
            self.assertIn("Stale-Memory Guard", injected)

            # `openspec validate` alone MUST NOT bypass Stop gate after 2 code edits, whereas `check_gate.py` DOES
            for idx in (1, 2):
                _run_hook("antigravity", "post_tool", {"cwd": tmp, "conversationId": "os_test", "toolName": "edit_file", "toolInput": {"Path": f"{tmp}/app{idx}.py"}})
            _run_hook(
                "antigravity",
                "post_tool",
                {
                    "cwd": tmp,
                    "conversationId": "os_test",
                    "toolName": "run_command",
                    "toolInput": {"CommandLine": "openspec validate --all --strict --no-interactive"},
                    "toolResponse": {"exitCode": 0},
                },
            )
            self.assertEqual(_run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": "os_test"}).get("decision"), "continue")

            # Running check_gate.py (including sdlc-harness/tools/check_gate.py) clears code-edit debt and records canary
            (root / "docs" / "feature_list.json").write_text(
                json.dumps(
                    {
                        "project": "os_test",
                        "profile": "lean",
                        "target_url": "https://prod.acme-studio.io",
                        "deliverables": [{"id": "D-001", "requirement": "Live prod", "env": "live", "status": "verified", "evidence": "https://prod.acme-studio.io"}],
                        "features": [{"id": "F-001", "title": "Init", "status": "verified", "passes": True}],
                    }
                ),
                encoding="utf-8",
            )
            _run_hook(
                "antigravity",
                "post_tool",
                {
                    "cwd": tmp,
                    "conversationId": "os_test",
                    "toolName": "run_command",
                    "toolInput": {"CommandLine": "python -B d:/repo/sdlc-harness/tools/check_gate.py --root . --canary-url https://prod.acme-studio.io"},
                    "toolResponse": {"exitCode": 0},
                },
            )
            self.assertEqual(_run_hook("antigravity", "stop", {"cwd": tmp, "conversationId": "os_test"}), {})
            (root / "docs" / "feature_list.json").unlink()

            # Uninitialized child `openspec/` directory MUST fail closed without walking up to parent's `openspec/`
            child = root / "subrepo"
            (child / "openspec").mkdir(parents=True)
            uninit = subprocess.run(
                [sys.executable, "-B", str(CHECK_GATE_PY), "--root", str(child), "--fast", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(uninit.returncode, 1, uninit.stdout)
            self.assertIn("uninitialized", "\n".join(json.loads(uninit.stdout)["errors"]))
            shutil.rmtree(child)

            if shutil.which("openspec"):
                (root / "openspec" / "config.yaml").write_text("schema: spec-driven\n", encoding="utf-8")
                # Placeholder TBD Purpose MUST fail strict OpenSpec validation
                (root / "openspec" / "specs" / "auth" / "spec.md").write_text(
                    "# auth Specification\n\n## Purpose\n\nTBD - placeholder\n\n## Requirements\n\n"
                    "### Requirement: Login\nUsers SHALL authenticate.\n\n#### Scenario: Valid login\n- **WHEN** credentials match\n- **THEN** session starts\n",
                    encoding="utf-8",
                )
                bad = subprocess.run(
                    [sys.executable, "-B", str(CHECK_GATE_PY), "--root", tmp, "--fast", "--json"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                )
                self.assertEqual(bad.returncode, 1, bad.stdout)
                self.assertIn("openspec [spec:auth]", "\n".join(json.loads(bad.stdout)["errors"]))

                # Real Purpose (>=50 chars) + valid requirement passes
                (root / "openspec" / "specs" / "auth" / "spec.md").write_text(
                    "# auth Specification\n\n## Purpose\n\nDefines user authentication, session lifecycle, and credential verification invariants.\n\n## Requirements\n\n"
                    "### Requirement: Login\nUsers SHALL authenticate.\n\n#### Scenario: Valid login\n- **WHEN** credentials match\n- **THEN** session starts\n",
                    encoding="utf-8",
                )
                good = subprocess.run(
                    [sys.executable, "-B", str(CHECK_GATE_PY), "--root", tmp, "--fast", "--strict-all", "--json"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                )
                self.assertEqual(good.returncode, 0, good.stdout)

                # Incomplete task inside an archived change MUST fail under --strict-all (--archived)
                arch = root / "openspec" / "changes" / "archive" / "2026-12-08-old-change"
                arch.mkdir(parents=True)
                (arch / "tasks.md").write_text("## 1. Work\n\n- [ ] 1.1 Unfinished archived item\n", encoding="utf-8")
                bad_arch = subprocess.run(
                    [sys.executable, "-B", str(CHECK_GATE_PY), "--root", tmp, "--fast", "--strict-all", "--json"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                )
                self.assertEqual(bad_arch.returncode, 1, bad_arch.stdout)
                self.assertIn("openspec [change:2026-12-08-old-change]", "\n".join(json.loads(bad_arch.stdout)["errors"]))

    def test_proof_before_promote_blocks_memory_poisoning_and_detects_stale_receipts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sid = "pbp_anti_poison_v4"

            # 1. Code edit creates unverified debt -> quarantine (`openspec/changes/`) is ALLOWED, canonical truth is DENIED
            _run_hook("antigravity", "post_tool", {"cwd": tmp, "conversationId": sid, "toolName": "edit_file", "toolInput": {"Path": f"{tmp}/src/worker.py"}})

            quarantine_ok = _run_hook(
                "antigravity",
                "pre_tool",
                {"cwd": tmp, "conversationId": sid, "toolName": "edit_file", "toolInput": {"Path": f"{tmp}/openspec/changes/feat-ha/tasks.md"}},
            )
            self.assertEqual(quarantine_ok["decision"], "allow")

            for protected_rel in ("openspec/specs/auth/spec.md", "docs/OPS_RECEIPTS.md", "docs/HANDOFF.md", "AGENTS.md"):
                denied = _run_hook(
                    "antigravity",
                    "pre_tool",
                    {"cwd": tmp, "conversationId": sid, "toolName": "edit_file", "toolInput": {"Path": f"{tmp}/{protected_rel}"}},
                )
                self.assertEqual(denied["decision"], "deny", f"Unverified canonical write should be blocked: {protected_rel}")
                self.assertIn("Proof-Before-Promote", denied["reason"])

            for promote_cmd in ("openspec archive -y feat-ha", "openspec sync feat-ha"):
                cmd_denied = _run_hook(
                    "antigravity",
                    "pre_tool",
                    {"cwd": tmp, "conversationId": sid, "toolName": "run_command", "toolInput": {"CommandLine": promote_cmd}},
                )
                self.assertEqual(cmd_denied["decision"], "deny", f"Unverified promote cmd should be blocked: {promote_cmd}")

            # 2. Failed pytest + non-code note edit MUST NOT clear Proof-Before-Promote debt
            _run_hook(
                "antigravity",
                "post_tool",
                {"cwd": tmp, "conversationId": sid, "toolName": "run_command", "toolInput": {"CommandLine": "pytest -q"}, "toolResponse": {"exitCode": 1}},
            )
            _run_hook("antigravity", "post_tool", {"cwd": tmp, "conversationId": sid, "toolName": "edit_file", "toolInput": {"Path": f"{tmp}/docs/DECISIONS_NEEDED.md"}})
            still_denied = _run_hook(
                "antigravity",
                "pre_tool",
                {"cwd": tmp, "conversationId": sid, "toolName": "write_file", "toolInput": {"Path": f"{tmp}/docs/OPS_RECEIPTS.md"}},
            )
            self.assertEqual(still_denied["decision"], "deny")

            # 3. Passing pytest (exit 0) unlocks canonical memory writes & `openspec archive`
            _run_hook(
                "antigravity",
                "post_tool",
                {"cwd": tmp, "conversationId": sid, "toolName": "run_command", "toolInput": {"CommandLine": "pytest -q"}, "toolResponse": {"exitCode": 0}},
            )
            for unlocked_rel in ("openspec/specs/auth/spec.md", "docs/OPS_RECEIPTS.md", "docs/HANDOFF.md", "AGENTS.md"):
                ok = _run_hook(
                    "antigravity",
                    "pre_tool",
                    {"cwd": tmp, "conversationId": sid, "toolName": "edit_file", "toolInput": {"Path": f"{tmp}/{unlocked_rel}"}},
                )
                self.assertEqual(ok["decision"], "allow", f"Verified canonical write should be allowed: {unlocked_rel}")
            arch_ok = _run_hook(
                "antigravity",
                "pre_tool",
                {"cwd": tmp, "conversationId": sid, "toolName": "run_command", "toolInput": {"CommandLine": "openspec archive -y feat-ha"}},
            )
            self.assertEqual(arch_ok["decision"], "allow")

            # 4. Stale-Receipt Auto-Detector & HANDOFF Anti-Diary Cap in `check_gate.py`
            subprocess.run(["git", "init"], cwd=tmp, capture_output=True, check=True)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp, capture_output=True, check=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=tmp, capture_output=True, check=True)
            (root / "src").mkdir()
            worker_py = root / "src" / "worker.py"
            worker_py.write_text("def run():\n    return 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=tmp, capture_output=True, check=True)
            subprocess.run(["git", "commit", "-m", "base"], cwd=tmp, capture_output=True, check=True)
            sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=tmp, text=True).strip()

            (root / "docs").mkdir()
            (root / "docs" / "HANDOFF.md").write_text("\n".join([f"line {i}" for i in range(50)]) + "\n", encoding="utf-8")
            (root / "docs" / "OPS_RECEIPTS.md").write_text(
                "| Receipt ID | Date | Scope | Outcome | Commit | Cleaned | `Invalidated-If` |\n"
                "| :--- | :---: | :--- | :--- | :--- | :--- | :--- |\n"
                "| `BAD-1` | `2026-12-08` | `pytest` | `PASS` | `no-commit` | `none` | `-` |\n",
                encoding="utf-8",
            )
            bad_mem = subprocess.run(
                [sys.executable, "-B", str(CHECK_GATE_PY), "--root", tmp, "--fast", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(bad_mem.returncode, 1, bad_mem.stdout)
            bad_errs = "\n".join(json.loads(bad_mem.stdout)["errors"])
            self.assertIn("HANDOFF.md has 50 lines", bad_errs)
            self.assertIn("missing git commit SHA provenance", bad_errs)
            self.assertIn("missing actionable `Invalidated-If`", bad_errs)

            # Valid receipt at `sha` passes cleanly; modifying `src/worker.py` auto-triggers stale receipt warning/error!
            (root / "docs" / "HANDOFF.md").write_text("# HANDOFF\n- Clean state\n", encoding="utf-8")
            (root / "docs" / "OPS_RECEIPTS.md").write_text(
                "| Receipt ID | Date | Scope | Outcome | Commit | Cleaned | `Invalidated-If` |\n"
                "| :--- | :---: | :--- | :--- | :--- | :--- | :--- |\n"
                f"| `E2E-1` | `2026-12-08` | `pytest` | `PASS (10/10)` | `main@{sha}` | `cleaned` | Edit `src/worker.py` |\n",
                encoding="utf-8",
            )
            clean_gate = subprocess.run(
                [sys.executable, "-B", str(CHECK_GATE_PY), "--root", tmp, "--fast", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(clean_gate.returncode, 0, clean_gate.stdout)
            self.assertEqual(json.loads(clean_gate.stdout)["warnings"], [])

            worker_py.write_text("def run():\n    return 2\n", encoding="utf-8")
            stale_fast = subprocess.run(
                [sys.executable, "-B", str(CHECK_GATE_PY), "--root", tmp, "--fast", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(stale_fast.returncode, 0, stale_fast.stdout)
            self.assertIn("stale receipt", "\n".join(json.loads(stale_fast.stdout)["warnings"]))

            (root / "docs" / "feature_list.json").write_text(
                json.dumps({"project": "p", "features": [{"id": "F-001", "status": "verified", "passes": True}]}),
                encoding="utf-8",
            )
            stale_rel = subprocess.run(
                [sys.executable, "-B", str(CHECK_GATE_PY), "--root", tmp, "--fast", "--require-all-verified", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(stale_rel.returncode, 1, stale_rel.stdout)
            self.assertIn("stale receipt", "\n".join(json.loads(stale_rel.stdout)["errors"]))


if __name__ == "__main__":
    unittest.main()
