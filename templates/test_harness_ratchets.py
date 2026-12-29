"""Reusable Structural Ratchet Tests (Works with BOTH `pytest` AND `python -m unittest`).

Copy to `<repo>/tests/test_harness_ratchets.py`. Encodes universal Phase-4 invariants:
1. Root AGENTS.md stays a concise map (<= 120 lines).
2. At least one installed agent skills root contains valid SDLC skills with valid frontmatter.
3. Every installed SDLC skill directory matches `harness/skills/` file-for-file (zero drift).
4. `feature_list.json` conforms to `harness/templates/feature_list.schema.json` symmetrically.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import unittest
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[1]
MAX_AGENTS_MD_LINES = 120
EXPECTED_SKILLS = (
    "sdlc-00-router",
    "sdlc-01-intake-research",
    "sdlc-02-prototype-build",
    "sdlc-03-whitebox-audit",
    "sdlc-04-ratchet-compound",
)
AGENT_SKILL_ROOTS = (".agents/skills", ".claude/skills", ".cursor/skills", ".github/skills", ".windsurf/skills")
TEXT_EXTENSIONS = {".md", ".json", ".py", ".ts", ".tsx", ".js", ".yml", ".yaml", ".tsv", ".txt", ".sh", ".ps1", ".tmpl", ".mdc"}
SLICE_ID_RE = re.compile(r"^F-[0-9]{3}$")
DELIVERABLE_ID_RE = re.compile(r"^D-[0-9]{3}$")
VALID_STATUSES = {"pending", "in_progress", "verified", "blocked"}
LOCAL_HOSTS = {"localhost", "host.docker.internal", "example.com", "example.org", "example.net", "lvh.me", "localtest.me", "nip.io", "sslip.io"}
LOCAL_SUFFIXES = (".localhost", ".local", ".test", ".invalid", ".example", ".example.com", ".example.org", ".example.net", ".lvh.me", ".nip.io", ".sslip.io", ".localtest.me")
NUMERIC_TLD_RE = re.compile(r"(?:\d+|0x[0-9a-f]+)", re.I)
EVIDENCE_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
MOCK_EVIDENCE_RE = re.compile(
    r"(?:\blocalhost\b|\b127\.\d+\.\d+\.\d+\b|\b0\.0\.0\.0\b|(?:^|[\s\[/\"'])(?:::1|0(?::0){1,7}:1)(?:[\]:/\s\"']|$)|"
    r"\.localhost\b|\bhost\.docker\.internal\b|\b(?:[\w-]+\.)?example\.(?:com|org|net)\b|"
    r"\b(?:[\w-]+\.)?(?:lvh\.me|localtest\.me|nip\.io|sslip\.io)\b|\bfake[-_][a-z0-9_-]+\b|\bmock[-_]?server\b|\bmsw\b|\brespx\b)",
    re.I,
)


def _is_local_or_mock_url(url: str) -> bool:
    try:
        p = urlsplit((url or "").strip())
        _ = p.port
        host = (p.hostname or "").lower().rstrip(".")
    except ValueError:
        return True
    if p.scheme.lower() not in {"http", "https"} or not host:
        return True
    try:
        ip = ipaddress.ip_address(host)
        v4c = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF) if (isinstance(ip, ipaddress.IPv6Address) and (int(ip) >> 32) == 0) else None
        return bool(ip.is_loopback or ip.is_unspecified or ip.is_link_local or any(x and (x.is_loopback or x.is_unspecified) for x in (getattr(ip, "ipv4_mapped", None), v4c)))
    except ValueError:
        tld = host.rsplit(".", 1)[-1]
        return True if ("." not in host or ":" in host or NUMERIC_TLD_RE.fullmatch(tld)) else (host in LOCAL_HOSTS or host.endswith(LOCAL_SUFFIXES))


def _has_mock_evidence(text: str) -> bool:
    return bool(MOCK_EVIDENCE_RE.search(text or "")) or any(_is_local_or_mock_url(u.rstrip(".,;:)]}")) for u in EVIDENCE_URL_RE.findall(text or ""))


def _file_digest(path: Path) -> str:
    raw = path.read_bytes()
    if path.suffix.lower() in TEXT_EXTENSIONS:
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def _dir_manifest(root: Path) -> dict[str, str]:
    manifest: dict[str, str] = {}
    for item in sorted(root.rglob("*")):
        if "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        if item.is_file():
            manifest[item.relative_to(root).as_posix()] = _file_digest(item)
    return manifest


def _installed_harness_roots() -> list[Path]:
    found: list[Path] = []
    for rel in AGENT_SKILL_ROOTS:
        root = REPO_ROOT / rel
        if root.is_dir() and any((root / s).exists() for s in EXPECTED_SKILLS):
            found.append(root)
    return found


class HarnessStructuralRatchetsTest(unittest.TestCase):
    def test_agents_md_stays_concise_map_not_manual(self) -> None:
        agents_md = REPO_ROOT / "AGENTS.md"
        self.assertTrue(agents_md.is_file(), f"Missing root control map: {agents_md}")
        lines = agents_md.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lines), MAX_AGENTS_MD_LINES, f"AGENTS.md grew to {len(lines)} lines (cap={MAX_AGENTS_MD_LINES}).")

    def test_installed_sdlc_skills_have_valid_frontmatter(self) -> None:
        active_roots = _installed_harness_roots()
        self.assertTrue(active_roots, "No installed SDLC skills found. Run `python harness/install.py --target . --agents core` first.")
        for root in active_roots:
            for skill_name in EXPECTED_SKILLS:
                skill_file = root / skill_name / "SKILL.md"
                if not skill_file.is_file():
                    self.fail(f"Missing skill {skill_name} in {root}")
                text = skill_file.read_text(encoding="utf-8").replace("\r\n", "\n")
                self.assertTrue(text.startswith("---\n"), f"{skill_file} missing frontmatter")
                self.assertIn(f"name: {skill_name}", text, f"{skill_file} name mismatch")
                self.assertIn("description:", text, f"{skill_file} missing description")

    def test_installed_skills_match_canonical_harness_source(self) -> None:
        canonical_root = REPO_ROOT / "harness" / "skills"
        if not canonical_root.is_dir():
            self.skipTest("Repo uses globally installed harness without local harness/ folder")
        installed_roots = _installed_harness_roots()
        self.assertTrue(installed_roots, "Local harness/ exists, but no agent skill directory has sdlc-* skills installed.")
        for target_root in installed_roots:
            for skill_name in EXPECTED_SKILLS:
                src, dst = canonical_root / skill_name, target_root / skill_name
                self.assertTrue(dst.is_dir(), f"Missing synced skill dir: {dst}")
                self.assertEqual(_dir_manifest(src), _dir_manifest(dst), f"Skill drift detected in {dst} vs {src}.")

    def test_feature_list_conforms_to_schema_if_present(self) -> None:
        fl_path = next((p for p in (REPO_ROOT / "docs" / "feature_list.json", REPO_ROOT / "feature_list.json") if p.is_file()), None)
        if fl_path is None:
            self.skipTest("No feature_list.json yet")

        schema_path = REPO_ROOT / "harness" / "templates" / "feature_list.schema.json"
        data = json.loads(fl_path.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict, f"{fl_path} root JSON must be an object")
        if schema_path.is_file():
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            for req_key in schema["required"]:
                self.assertIn(req_key, data, f"{fl_path} missing required key: {req_key}")
            item_req = schema["properties"]["features"]["items"]["required"]
        else:
            item_req = ["id", "title", "slice_type", "status", "passes", "acceptance_criteria", "verification_cmd"]

        features = data.get("features")
        self.assertTrue(isinstance(features, list) and len(features) >= 1, f"{fl_path} must contain at least one slice")
        for feat in features:
            self.assertIsInstance(feat, dict)
            for key in item_req:
                self.assertIn(key, feat, f"Slice {feat.get('id')} missing required field: {key}")
            self.assertRegex(str(feat["id"]), SLICE_ID_RE)
            self.assertIn(feat["status"], VALID_STATUSES)
            self.assertTrue(feat["acceptance_criteria"], f"Slice {feat['id']} criteria empty")
            self.assertIsInstance(feat["passes"], bool, f"Slice {feat['id']} passes must be bool")
            self.assertEqual(feat["passes"], feat["status"] == "verified")
            arts = feat.get("expected_artifacts")
            if arts is not None:
                self.assertIsInstance(arts, list)
            if feat["status"] == "verified":
                for art in arts or []:
                    self.assertTrue(isinstance(art, str) and bool(art.strip()) and not bool(Path(art.strip()).anchor))
                    art_p = (REPO_ROOT / art.strip()).resolve()
                    self.assertTrue(art_p.is_relative_to(REPO_ROOT.resolve()) and art_p.is_file() and art_p.stat().st_size > 0)
            elif feat["status"] == "blocked":
                self.assertTrue(str(feat.get("blocked_reason") or "").strip())

        target_url = data.get("target_url")
        if target_url is not None:
            self.assertIsInstance(target_url, str)
            self.assertFalse(_is_local_or_mock_url(target_url), f"target_url must be non-local: {target_url!r}")
            delivs = data.get("deliverables")
            self.assertTrue(isinstance(delivs, list) and any(isinstance(d, dict) and d.get("env") == "live" for d in delivs))

        if "deliverables" in data:
            delivs = data["deliverables"]
            self.assertTrue(isinstance(delivs, list) and len(delivs) >= 1, f"{fl_path} deliverables must be non-empty")
            for d in delivs:
                self.assertIsInstance(d, dict)
                self.assertRegex(str(d.get("id", "")), DELIVERABLE_ID_RE)
                self.assertTrue(str(d.get("requirement") or "").strip(), f"Deliverable {d.get('id')} empty requirement")
                self.assertIn(d.get("env"), {"local", "live"})
                self.assertIn(d.get("status"), VALID_STATUSES)
                if d["status"] == "verified":
                    ev = str(d.get("evidence") or "").strip()
                    self.assertTrue(ev, f"Deliverable {d['id']} verified without evidence")
                    if d["env"] == "live":
                        self.assertFalse(_has_mock_evidence(ev), f"Live deliverable {d['id']} cites mock/local evidence: {ev}")
                elif d["status"] == "blocked":
                    self.assertTrue(str(d.get("blocked_reason") or "").strip(), f"Deliverable {d['id']} blocked without blocked_reason")


if __name__ == "__main__":
    unittest.main()
