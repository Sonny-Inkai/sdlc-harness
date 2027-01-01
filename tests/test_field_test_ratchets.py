"""Empirical field-test ratchets verified via real OSS `ast-grep` + `check_gate.py` (v4.0)."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True

HARNESS_DIR = Path(__file__).resolve().parents[1]
TOOLS_DIR = HARNESS_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import check_gate  # noqa: E402

CHECK_GATE_PY = TOOLS_DIR / "check_gate.py"


def _run_gate(root: Path, *extra_args: str) -> tuple[int, dict]:
    res = subprocess.run(
        [sys.executable, "-B", str(CHECK_GATE_PY), "--root", str(root), "--fast", "--json", *extra_args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    return res.returncode, json.loads(res.stdout)


class FieldTestRatchetsTest(unittest.TestCase):
    def test_ast_grep_base_ui_tab_data_selected_rule(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "BadTabs.tsx").write_text(
                '<Tabs.Tab value="a" className="rounded data-[selected]:bg-blue-600">A</Tabs.Tab>\n',
                encoding="utf-8",
            )
            code, payload = _run_gate(root)
            self.assertEqual(code, 1)
            self.assertTrue(any("tsx-base-ui-tab-data-selected" in e for e in payload["errors"]))

            (root / "BadTabs.tsx").unlink()
            (root / "BareBad.tsx").write_text(
                '<Tabs.Tab value="a" className="data-selected:bg-blue-600">A</Tabs.Tab>\n',
                encoding="utf-8",
            )
            code2, payload2 = _run_gate(root)
            self.assertEqual(code2, 1)
            self.assertTrue(any("tsx-base-ui-tab-data-selected" in e for e in payload2["errors"]))

            (root / "BareBad.tsx").unlink()
            (root / "GoodTabs.tsx").write_text(
                '<Tabs.Tab value="a" className="aria-selected:bg-blue-600">A</Tabs.Tab>\n'
                '<Tabs.Tab value="b" className="data-active:bg-blue-600">B</Tabs.Tab>\n',
                encoding="utf-8",
            )
            code3, payload3 = _run_gate(root)
            self.assertEqual(code3, 0, f"Unexpected errors: {payload3['errors']}")

    def test_require_all_verified_blocks_pending_empty_or_missing_feature_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# Control Map\n", encoding="utf-8")
            fl = root / "docs" / "feature_list.json"
            fl.parent.mkdir(parents=True)
            fl.write_text(
                json.dumps({"features": [{"id": "F-001", "status": "pending", "passes": False}]}),
                encoding="utf-8",
            )
            mid_code, _ = _run_gate(root)
            self.assertEqual(mid_code, 0)

            ship_code, ship_payload = _run_gate(root, "--require-all-verified")
            self.assertEqual(ship_code, 1)
            self.assertTrue(any("not yet verified" in e for e in ship_payload["errors"]))

            fl.write_text(json.dumps({"features": []}), encoding="utf-8")
            empty_code, _ = _run_gate(root, "--require-all-verified")
            self.assertEqual(empty_code, 1)

            fl.unlink()
            miss_code, _ = _run_gate(root, "--require-all-verified")
            self.assertEqual(miss_code, 1)

    def test_strict_complexity_flags_oversized_tsx_and_high_cc_python(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            big_tsx = root / "web" / "src" / "GodPage.tsx"
            big_tsx.parent.mkdir(parents=True)
            big_tsx.write_text(
                "export function GodPage() {\n"
                + "".join(f"  const x{i} = {i};\n" for i in range(610))
                + "  return <div />;\n}\n",
                encoding="utf-8",
            )
            code, payload = _run_gate(root, "--strict-complexity")
            self.assertEqual(code, 1)
            self.assertTrue(any("GodPage.tsx" in e and "threshold 600" in e for e in payload["errors"]))
            big_tsx.unlink()

            big_js = root / "src" / "screens" / "GodMobileScreen.js"
            big_js.parent.mkdir(parents=True)
            big_js.write_text(
                "export function GodMobileScreen() {\n"
                + "".join(f"  const y{i} = {i};\n" for i in range(605))
                + "  return null;\n}\n",
                encoding="utf-8",
            )
            js_code, js_payload = _run_gate(root, "--strict-complexity")
            self.assertEqual(js_code, 1)
            self.assertTrue(any("GodMobileScreen.js" in e and "threshold 600" in e for e in js_payload["errors"]))

    def test_ast_grep_mobile_rn_rules_and_hook_verification_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_js = root / "CheckoutScreen.js"
            bad_js.write_text(
                "import React from 'react';\n"
                "import { View, Text, SafeAreaView as RNSafe, ScrollView, FlatList } from 'react-native';\n"
                "import { FlashList } from '@shopify/flash-list';\n"
                "export function CheckoutScreen() {\n"
                "  fetch('/api/quote').catch(() => {});\n"
                "  return (\n"
                "    <RNSafe>\n"
                "      <Text>Simulate Live Turn</Text>\n"
                "      <ScrollView>\n"
                "        <FlatList data={[]} renderItem={() => null} />\n"
                "        <FlashList data={[]} estimatedItemSize={56} renderItem={() => null} />\n"
                "      </ScrollView>\n"
                "    </RNSafe>\n"
                "  );\n"
                "}\n",
                encoding="utf-8",
            )
            code, payload = _run_gate(root)
            self.assertEqual(code, 1)
            for err_id in ("rn-deprecated-safe-area-js", "rn-nested-virtualized-list-js", "js-dev-jargon-in-ui"):
                self.assertTrue(any(err_id in e for e in payload["errors"]), f"Missing {err_id} in {payload['errors']}")
            for warn_id in ("js-empty-catch", "rn-flashlist-v2-estimated-size-js"):
                self.assertTrue(any(warn_id in w for w in payload["warnings"]), f"Missing {warn_id} in {payload['warnings']}")
            bad_js.unlink()

            bad_tsx = root / "ProfileScreen.tsx"
            bad_tsx.write_text(
                'import { SafeAreaView, ScrollView } from "react-native";\n'
                'import { FlashList } from "@shopify/flash-list";\n'
                "export const ProfileScreen = () => (\n"
                "  <SafeAreaView><ScrollView><FlashList data={[]} renderItem={() => null} /></ScrollView></SafeAreaView>\n"
                ");\n",
                encoding="utf-8",
            )
            t_code, t_payload = _run_gate(root)
            self.assertEqual(t_code, 1)
            for err_id in ("rn-deprecated-safe-area-tsx", "rn-nested-virtualized-list-tsx"):
                self.assertTrue(any(err_id in e for e in t_payload["errors"]), f"Missing {err_id} in {t_payload['errors']}")
            bad_tsx.unlink()

            good_tsx = root / "CleanMobileScreen.tsx"
            good_tsx.write_text(
                'import { SafeAreaView } from "react-native-safe-area-context";\n'
                'import { ScrollView, FlatList } from "react-native";\n'
                "export const CleanMobileScreen = () => (\n"
                "  <SafeAreaView>\n"
                "    <ScrollView>\n"
                "      <FlatList horizontal data={[]} renderItem={() => null} />\n"
                "    </ScrollView>\n"
                "  </SafeAreaView>\n"
                ");\n",
                encoding="utf-8",
            )
            g_code, g_payload = _run_gate(root)
            self.assertEqual(g_code, 0, f"Unexpected RN errors: {g_payload['errors']}")

            # Verify hook_engine recognizes `make check` and `npx expo lint` as valid verification commands
            hook_py = HARNESS_DIR / "hooks" / "hook_engine.py"
            sid = "test_mobile_test_cmd_v4"
            for cmd in ("make check", "npx expo lint"):
                for idx in (1, 2):
                    subprocess.run(
                        [sys.executable, "-B", str(hook_py), "--runtime", "antigravity", "--event", "post_tool"],
                        input=json.dumps({"cwd": tmp, "conversationId": sid, "toolName": "edit_file", "toolInput": {"Path": f"{tmp}/Screen{idx}.js"}}),
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                stop_blocked = json.loads(
                    subprocess.run(
                        [sys.executable, "-B", str(hook_py), "--runtime", "antigravity", "--event", "stop"],
                        input=json.dumps({"cwd": tmp, "conversationId": sid}),
                        capture_output=True,
                        text=True,
                        check=True,
                    ).stdout
                )
                self.assertEqual(stop_blocked.get("decision"), "continue")
                subprocess.run(
                    [sys.executable, "-B", str(hook_py), "--runtime", "antigravity", "--event", "post_tool"],
                    input=json.dumps(
                        {"cwd": tmp, "conversationId": sid, "toolName": "run_command", "toolInput": {"CommandLine": cmd}, "toolResponse": {"exitCode": 0}}
                    ),
                    capture_output=True,
                    text=True,
                    check=True,
                )
                stop_ok = json.loads(
                    subprocess.run(
                        [sys.executable, "-B", str(hook_py), "--runtime", "antigravity", "--event", "stop"],
                        input=json.dumps({"cwd": tmp, "conversationId": sid}),
                        capture_output=True,
                        text=True,
                        check=True,
                    ).stdout
                )
                self.assertEqual(stop_ok, {})

    def test_require_storyboard_enforces_html_and_annotated_step_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            miss_code, miss_payload = _run_gate(root, "--require-storyboard")
            self.assertEqual(miss_code, 1)
            self.assertTrue(any("WALKTHROUGH.md" in e for e in miss_payload["errors"]))

            (root / "docs").mkdir(parents=True)
            raw_html = root / "docs" / "USER_FLOW_STORYBOARD.html"
            raw_html.write_text("<html></html>", encoding="utf-8")
            ban_code, ban_payload = _run_gate(root, "--require-storyboard")
            self.assertEqual(ban_code, 1)
            self.assertTrue(any("USER_FLOW_STORYBOARD.html" in e for e in ban_payload["errors"]))
            raw_html.unlink()

            sb_dir = root / "e2e" / "test-results" / "storyboard"
            sb_dir.mkdir(parents=True)
            (sb_dir / "WALKTHROUGH.md").write_text("# Walkthrough\n", encoding="utf-8")
            mf = sb_dir / "manifest.json"
            mf.write_text(json.dumps({"total_flows": 1, "total_steps": 2}), encoding="utf-8")
            short_code, _ = _run_gate(root, "--require-storyboard")
            self.assertEqual(short_code, 1)

            for idx in (1, 2, 3):
                (sb_dir / f"flow-1-step-0{idx}.jpg").write_bytes(b"\xff\xd8\xff\xd9")
            for bad_mf in (
                {"total_flows": 1, "total_steps": 3, "flows": []},
                {"total_flows": "oops", "total_steps": 3, "flows": [{"id": "f1", "steps": [{"imageFile": "flow-1-step-01.jpg"}]}]},
                {"total_flows": 1, "total_steps": 3, "flows": [{"id": "f1", "steps": [{"imageFile": "WALKTHROUGH.md"}] * 3}]},
                {"total_flows": 1, "total_steps": 3, "flows": [{"id": "f1", "steps": [{"imageFile": "flow-1-step-01.jpg"}] * 3}]},
            ):
                mf.write_text(json.dumps(bad_mf), encoding="utf-8")
                self.assertEqual(_run_gate(root, "--require-storyboard")[0], 1)

            mf.write_text(
                json.dumps(
                    {
                        "total_flows": 1,
                        "total_steps": 3,
                        "flows": [{"id": "flow-1", "steps": [{"imageFile": f"flow-1-step-0{i}.jpg"} for i in (1, 2, 3)]}],
                    }
                ),
                encoding="utf-8",
            )
            ok_code, ok_payload = _run_gate(root, "--require-storyboard")
            self.assertEqual(ok_code, 0, f"Unexpected storyboard errors: {ok_payload['errors']}")

    def test_deliverable_authenticity_and_post_deploy_canary_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fl = root / "docs" / "feature_list.json"
            fl.parent.mkdir(parents=True)
            doc = {
                "project": "demo",
                "schema_version": "4.0",
                "profile": "lean",
                "target_url": "https://prod.acme-studio.io",
                "non_goals": [],
                "deliverables": [
                    {
                        "id": "D-001",
                        "requirement": "Live domain deployment and full-flow video",
                        "env": "live",
                        "status": "verified",
                        "evidence": "Recorded from http://localhost:8090 with fake_oauth",
                    }
                ],
                "features": [{"id": "F-001", "status": "verified", "passes": True}],
            }
            fl.write_text(json.dumps(doc), encoding="utf-8")

            # 1. Mock/localhost evidence on a live deliverable fails even on --fast
            c1, p1 = _run_gate(root)
            self.assertEqual(c1, 1)
            self.assertTrue(any("Artifact authenticity violation" in e for e in p1["errors"]))

            # 2. Clean evidence, but --require-all-verified without --canary-url fails when target_url is set
            doc["deliverables"][0]["evidence"] = "Verified live on https://prod.acme-studio.io"
            fl.write_text(json.dumps(doc), encoding="utf-8")
            c2, p2 = _run_gate(root, "--require-all-verified")
            self.assertEqual(c2, 1)
            self.assertTrue(any("requires matching `--canary-url" in e for e in p2["errors"]))

            # 3. Localhost / IPv6 / wildcard loopback / malformed --canary-url is rejected without crashing
            for local_u in (
                "http://127.0.0.1:8090",
                "http://localhost:3000",
                "http://[::1]:8090",
                "http://[0:0:0:0:0:0:0:1]:8090",
                "http://[::ffff:127.0.0.1]:8090",
                "http://127-0-0-1.sslip.io",
                "http://localhost.:8090",
                "https://app.example.com.",
                "http://2130706433:8090",
                "http://0x7f000001:8090",
                "http://0177.0.0.1:8090",
                "http://127.1:8090",
                "http://0:8090",
                "http://studio:8090",
                "http://[::127.0.0.1]:8090",
                "https://nip.io",
                "https://app.example.com",
                "http://[::1",
                "https://prod.acme-studio.io:99999",
            ):
                cl, pl = _run_gate(root, "--canary-url", local_u)
                self.assertEqual(cl, 1, f"Expected canary block on: {local_u}")
                self.assertTrue(any("canary-url rejected local/mock target" in e for e in pl["errors"]))

            # 3b. Malformed status, empty deliverables/features, non-bool passes, or missing live item fail even on --fast
            for bad_patch in (
                {"deliverables": []},
                {"features": []},
                {"features": [{"id": "F-001", "status": "verified", "passes": "yes"}]},
                {"deliverables": [{"id": "D-001", "requirement": "ok", "env": "local", "status": "verified", "evidence": "ok"}]},
                {"deliverables": [{"id": "D-001", "requirement": "", "env": "live", "status": "verified", "evidence": "https://prod.acme-studio.io"}]},
                {"deliverables": [{"id": "D-001", "requirement": "ok", "env": "live", "status": "done", "evidence": "https://prod.acme-studio.io"}]},
            ):
                fl.write_text(json.dumps({**doc, **bad_patch}), encoding="utf-8")
                cb, _ = _run_gate(root)
                self.assertEqual(cb, 1)
            fl.write_text(json.dumps(doc), encoding="utf-8")

            # 4. HTTP 502 or HTTP 302 redirect-to-localhost fails closed; HTTP 200 with HTML passes
            err_502 = urllib.error.HTTPError("https://prod.acme-studio.io", 502, "Bad Gateway", Message(), io.BytesIO(b""))
            with patch.object(check_gate, "_probe_http_url", side_effect=err_502), contextlib.redirect_stdout(io.StringIO()):
                rc_fail = check_gate.main(
                    ["--root", str(root), "--fast", "--require-all-verified", "--canary-url", "https://prod.acme-studio.io", "--json"]
                )
                self.assertEqual(rc_fail, 1)

            with patch.object(
                check_gate, "_probe_http_url", return_value=(200, "text/html; charset=utf-8", "<html><body>OK</body></html>", "http://localhost:8090/login")
            ), contextlib.redirect_stdout(io.StringIO()):
                rc_redir = check_gate.main(
                    ["--root", str(root), "--fast", "--require-all-verified", "--canary-url", "https://prod.acme-studio.io", "--json"]
                )
                self.assertEqual(rc_redir, 1)

            with patch.object(
                check_gate, "_probe_http_url", return_value=(200, "text/html; charset=utf-8", "<html><body>OK</body></html>", "https://prod.acme-studio.io")
            ), contextlib.redirect_stdout(io.StringIO()):
                rc_ok = check_gate.main(
                    ["--root", str(root), "--fast", "--require-all-verified", "--canary-url", "https://prod.acme-studio.io", "--json"]
                )
                self.assertEqual(rc_ok, 0)

    def test_generalized_ui_craft_laws_present_and_domain_agnostic(self) -> None:
        skills_dir = HARNESS_DIR / "skills"
        s1 = (skills_dir / "sdlc-01-intake-research" / "SKILL.md").read_text(encoding="utf-8")
        s2 = (skills_dir / "sdlc-02-prototype-build" / "SKILL.md").read_text(encoding="utf-8")
        s3 = (skills_dir / "sdlc-03-whitebox-audit" / "SKILL.md").read_text(encoding="utf-8")

        for token in (
            "Surface Mode & `3-Thing` IA Law",
            "<=3` steps to core value",
            "Grayscale-First, `60/30/10` Budget & Single Depth Strategy",
            "Single-Fact & Anti-Crowding Layout Law",
            "1 flat line",
            "1 primary CTA + 1 grouped secondary menu",
            "Context-Aware Inspection Law",
            "Truthful State Signifiers & Unmerged Metrics Law",
            "TOOLKIT_RADAR.md` Section `1.A2`",
            "TOOLKIT_RADAR.md` Section `1.B2`",
            "TOOLKIT_RADAR.md` Section `1.A3`",
            "Mobile Native Ergonomics & `AppState` Draft Law",
            "New UI primitives/icons invented: 0",
        ):
            self.assertIn(token, s1)

        for token in (
            "Pre-Code Interactive HTML Preview",
            "Mobile Zero-APK-Wait Live Preview & CNG Guardrail",
            "expo-dev-client",
            "Mobile Anti-Slop Craft Floor",
            "react-native-safe-area-context",
            "depth_strategy",
            "component measurements",
            "Squint & Grayscale Test",
            "Krug Trunk Test",
            "Race-Free, Flicker-Free Master-Detail",
            "synchronously during render",
            "AbortController",
            "Search, Queue & Error-Copy Fidelity",
            "queue_ahead",
        ):
            self.assertIn(token, s2)

        for token in (
            "callstack/agent-device",
            "adb shell am kill",
            "Single-Fact violations",
            "multi-line wrapped badge/chip soup",
            "fixed dead/empty tabs",
            "empty `...` row popovers",
            "false-positive green",
            "accentless/`ID` queries",
            "Squint & Grayscale Test",
            "Krug Trunk Test",
        ):
            self.assertIn(token, s3)

        design_tmpl = (HARNESS_DIR / "templates" / "DESIGN.md").read_text(encoding="utf-8")
        for dt_token in (
            "depth_strategy:",
            "spacing_scale_px:",
            "color_budget:",
            "component_measurements:",
            "mobile_touch_target_min:",
            "steps_to_core_value_max: 3",
            "KEEP / CUT / DRAWER",
            "Grayscale-First & Squint Test",
            "Mobile Native Ergonomics",
        ):
            self.assertIn(dt_token, design_tmpl)

        smoke_tmpl = (HARNESS_DIR / "templates" / "playwright-smoke.spec.ts").read_text(encoding="utf-8")
        for sm_token in (
            "wrappedPills",
            "wrappedTablists",
            "deepNestedBorders",
        ):
            self.assertIn(sm_token, smoke_tmpl)

        radar = (HARNESS_DIR / "TOOLKIT_RADAR.md").read_text(encoding="utf-8")
        for repo_token in (
            "A2. Danh bạ Repo GitHub Mẫu Chuẩn",
            "A3. Bộ Tinh Túy Thiết Kế UI/UX",
            "satnaing/shadcn-admin",
            "sadmann7/tablecn",
            "openstatusHQ/data-table-filters",
            "hatchet-dev/hatchet",
            "triggerdotdev/trigger.dev",
            "langfuse/langfuse",
            "VoltAgent/awesome-design-md",
            "VoltAgent/official-design-md",
            "nextlevelbuilder/ui-ux-pro-max-skill",
            "wondelai/skills",
            "Dammyjay93/interface-design",
            "Leonxlnx/taste-skill",
            "AGPL-3.0",
            "ee/",
            "tremorlabs/tremor",
            "B2. Danh bạ Repo GitHub Mẫu Mobile",
            "Expensify/App",
            "bluesky-social/social-app",
            "mattermost/mattermost-mobile",
            "rainbow-me/rainbow",
            "GPL-3.0",
            "expo/skills",
            "callstack/agent-device",
            "gorhom/react-native-bottom-sheet",
        ):
            self.assertIn(repo_token, radar)

        forbidden_jargon = (
            "spark3",
            "ai spark",
            "v2a",
            "v2h",
            "nvme",
            "hackathon",
            "btc admin",
            "vòng loại",
            "đội thi",
        )
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            text = skill_md.read_text(encoding="utf-8")
            self.assertLessEqual(len(text.splitlines()), 60, f"{skill_md.parent.name} bloated past 60 lines")
            lower = text.lower()
            for term in forbidden_jargon:
                self.assertNotIn(term, lower, f"Project-specific leakage `{term}` in {skill_md.parent.name}")


if __name__ == "__main__":
    unittest.main()
