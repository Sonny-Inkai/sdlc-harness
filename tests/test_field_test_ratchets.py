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

    def test_ast_grep_raw_select_rule_blocks_native_select_outside_ui_primitives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "FilterBar.tsx").write_text(
                'export function FilterBar() {\n  return <select aria-label="Type"><option>All</option></select>;\n}\n',
                encoding="utf-8",
            )
            code, payload = _run_gate(root)
            self.assertEqual(code, 1)
            self.assertTrue(any("tsx-raw-select" in e for e in payload["errors"]))

            (root / "src" / "FilterBar.tsx").unlink()
            (root / "src" / "components" / "ui").mkdir(parents=True)
            (root / "src" / "components" / "ui" / "select.tsx").write_text(
                'export function Select() {\n  return <select className="sr-only" />;\n}\n',
                encoding="utf-8",
            )
            code_ok, payload_ok = _run_gate(root)
            self.assertEqual(code_ok, 0, f"Unexpected errors: {payload_ok['errors']}")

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
            "TOOLKIT_RADAR.md` Section `1.A3`",
            "TOOLKIT_RADAR.md` Section `1.A4`",
            "Visual Reference Receipt",
            "Chrome vs. Signal Color",
            "Anti-Card-Soup",
        ):
            self.assertIn(token, s1)

        for token in (
            "Pre-Code Interactive HTML Preview",
            "depth_strategy",
            "component measurements",
            "Squint & Grayscale Test",
            "Krug Trunk Test",
            "Race-Free, Flicker-Free Master-Detail",
            "synchronously during render",
            "AbortController",
            "Search, Queue & Error-Copy Fidelity",
            "queue_ahead",
            "Chrome vs. Signal Color",
            "Kibo UI",
        ):
            self.assertIn(token, s2)
        self.assertNotIn("#F8FAFC", s2, "sdlc-02 must not hardcode cold-slate #F8FAFC across domains")

        for token in (
            "Single-Fact violations",
            "multi-line wrapped badge/chip soup",
            "fixed dead/empty tabs",
            "empty `...` row popovers",
            "false-positive green",
            "accentless/`ID` queries",
            "Squint & Grayscale Test",
            "Krug Trunk Test",
            "Visual Reference Receipt",
            "rainbow chrome icon clutter",
            "Card-Soup",
        ):
            self.assertIn(token, s3)

        design_tmpl = (HARNESS_DIR / "templates" / "DESIGN.md").read_text(encoding="utf-8")
        for dt_token in (
            "archetype:",
            "canvas_temperature:",
            "layout_pattern:",
            "editorial-focal",
            "visual_references:",
            "chrome_color_policy:",
            "brand_accent_map:",
            "depth_strategy:",
            "spacing_scale_px:",
            "color_budget:",
            "component_measurements:",
            "steps_to_core_value_max: 3",
            "KEEP / CUT / DRAWER",
            "Grayscale-First & Squint Test",
            "Chrome vs. Signal Color",
            "Anti-Card-Soup",
        ):
            self.assertIn(dt_token, design_tmpl)
        for hardcoded_hex in ("#F8FAFC", "#0F172A", "single_reference:", 'control_height: "36px"'):
            self.assertNotIn(hardcoded_hex, design_tmpl, f"templates/DESIGN.md must not hardcode `{hardcoded_hex}`")

        smoke_tmpl = (HARNESS_DIR / "templates" / "playwright-smoke.spec.ts").read_text(encoding="utf-8")
        for sm_token in (
            "clippedInteractive",
            "wrappedPills",
            "wrappedTablists",
            "deepNestedBorders",
        ):
            self.assertIn(sm_token, smoke_tmpl)

        radar = (HARNESS_DIR / "TOOLKIT_RADAR.md").read_text(encoding="utf-8")
        for repo_token in (
            "A2. Danh bạ Repo GitHub Mẫu Chuẩn",
            "A3. Bộ Tinh Túy Thiết Kế UI/UX",
            "A4. Thang Tham Chiếu Thị Giác",
            "satnaing/shadcn-admin",
            "sadmann7/tablecn",
            "openstatusHQ/data-table-filters",
            "hatchet-dev/hatchet",
            "triggerdotdev/trigger.dev",
            "langfuse/langfuse",
            "Kibo UI",
            "ibelick/prompt-kit",
            "Kombai Gallery",
            "The Component Gallery",
            "FasterUI MCP",
            "Awwwards-mcp",
            "dembrandt",
            "SaaSFrame",
            "Refero MCP",
            "VoltAgent/awesome-design-md",
            "VoltAgent/official-design-md",
            "nextlevelbuilder/ui-ux-pro-max-skill",
            "wondelai/skills",
            "Dammyjay93/interface-design",
            "Leonxlnx/taste-skill",
            "AGPL-3.0",
            "ee/",
            "tremorlabs/tremor",
        ):
            self.assertIn(repo_token, radar)

        for contradiction in ("1 tham chiếu duy nhất", "mỏ neo duy nhất"):
            self.assertNotIn(contradiction, radar, f"TOOLKIT_RADAR.md contradicts 1.A4 multi-reference rule: `{contradiction}`")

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
            "nexus build",
            "cyclepilot",
            "soniox",
            "/gem ",
        )
        scan_targets = [
            *sorted(skills_dir.glob("*/SKILL.md")),
            HARNESS_DIR / "README.md",
            HARNESS_DIR / "templates" / "DESIGN.md",
            *sorted((HARNESS_DIR / "rules").glob("*.yml")),
        ]
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            text = skill_md.read_text(encoding="utf-8")
            self.assertLessEqual(len(text.splitlines()), 60, f"{skill_md.parent.name} bloated past 60 lines")
            self.assertLessEqual(len(text.split()), 950, f"{skill_md.parent.name} bloated past 950 words")
        for doc_path in scan_targets:
            lower = doc_path.read_text(encoding="utf-8").lower()
            for term in forbidden_jargon:
                self.assertNotIn(term, lower, f"Project-specific leakage `{term}` in {doc_path.name}")

    def test_frontier_research_stack_ratchets(self) -> None:
        s0 = (HARNESS_DIR / "skills" / "sdlc-00-router" / "SKILL.md").read_text(encoding="utf-8")
        s1 = (HARNESS_DIR / "skills" / "sdlc-01-intake-research" / "SKILL.md").read_text(encoding="utf-8")
        radar = (HARNESS_DIR / "TOOLKIT_RADAR.md").read_text(encoding="utf-8")
        readme = (HARNESS_DIR / "README.md").read_text(encoding="utf-8")
        agents = (HARNESS_DIR / "templates" / "AGENTS.md").read_text(encoding="utf-8")

        for token in ("Research-Only", "Parallel", "Exa", "DeepWiki", "Grep.app", "Context7", "last30days"):
            self.assertIn(token, s0, f"sdlc-00-router missing `{token}`")
            self.assertIn(token, s1, f"sdlc-01-intake-research missing `{token}`")
        for url in ("https://mcp.parallel.ai/mcp", "https://mcp.exa.ai/mcp", "https://mcp.deepwiki.com/mcp", "https://mcp.grep.app"):
            self.assertIn(url, radar, f"TOOLKIT_RADAR.md missing `{url}`")
            self.assertIn(url, readme, f"README.md missing `{url}`")
        self.assertIn("Standalone Research Mode", s1)
        self.assertIn("Parallel", agents)
        self.assertIn("Grep.app", agents)
        self.assertLessEqual(len(agents.splitlines()), 100)


if __name__ == "__main__":
    unittest.main()
