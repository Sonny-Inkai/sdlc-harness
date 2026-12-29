"""Portable Verification CLI Template (Zero External Dependencies · Python 3.9+).

Drop into `<repo>/scripts/verify_app.py` and customize `verify_app.config.json` (optional)
or pass flags directly. Implements deterministic `doctor`, `smoke`, and `cleanup` gates.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent if SCRIPT_DIR.name == "scripts" else Path.cwd().resolve()
MAX_AGENTS_WARN = 100
MAX_AGENTS_HARD = 120
SLICE_ID_RE = re.compile(r"^F-[0-9]{3}$")
DELIVERABLE_ID_RE = re.compile(r"^D-[0-9]{3}$")
VALID_STATUSES = {"pending", "in_progress", "verified", "blocked"}
LOCAL_HOSTS = {"localhost", "host.docker.internal", "example.com", "example.org", "example.net", "lvh.me", "localtest.me", "nip.io", "sslip.io"}
LOCAL_SUFFIXES = (".localhost", ".local", ".test", ".invalid", ".example", ".example.com", ".example.org", ".example.net", ".lvh.me", ".nip.io", ".sslip.io", ".localtest.me")
NUMERIC_TLD_RE = re.compile(r"(?:\d+|0x[0-9a-f]+)", re.I)
EVIDENCE_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
MOCK_EVIDENCE_RE = re.compile(r"(?:\blocalhost\b|\b127\.\d+\.\d+\.\d+\b|\b0\.0\.0\.0\b|(?:^|[\s\[/\"'])(?:::1|0(?::0){1,7}:1)(?:[\]:/\s\"']|$)|\.localhost\b|\bhost\.docker\.internal\b|\b(?:[\w-]+\.)?example\.(?:com|org|net)\b|\b(?:[\w-]+\.)?(?:lvh\.me|localtest\.me|nip\.io|sslip\.io)\b|\bfake[-_][a-z0-9_-]+\b|\bmock[-_]?server\b|\bmsw\b|\brespx\b)", re.I)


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
        return True if ("." not in host or ":" in host or NUMERIC_TLD_RE.fullmatch(host.rsplit(".", 1)[-1])) else (host in LOCAL_HOSTS or host.endswith(LOCAL_SUFFIXES))


def _has_mock_evidence(text: str) -> bool:
    return bool(MOCK_EVIDENCE_RE.search(text or "")) or any(_is_local_or_mock_url(u.rstrip(".,;:)]}")) for u in EVIDENCE_URL_RE.findall(text or ""))


def _valid_rel_artifact(root: Path, raw: Any) -> bool:
    if not isinstance(raw, str) or not raw.strip() or bool(Path(raw.strip()).anchor):
        return False
    cand = (root / raw.strip()).resolve()
    return cand.is_relative_to(root.resolve()) and cand.is_file() and cand.stat().st_size > 0


def _is_subpath(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def _join_url(base_url: str, route: str) -> str:
    clean_base = base_url.rstrip("/")
    clean_route = "/" + route.lstrip("/") if route else "/"
    return f"{clean_base}{clean_route}"


def _load_config(config_path: Path | None) -> dict[str, Any]:
    if config_path is not None:
        if not config_path.is_file():
            raise FileNotFoundError(f"Explicit --config file not found: {config_path}")
        return json.loads(config_path.read_text(encoding="utf-8"))
    default_cfg = REPO_ROOT / "verify_app.config.json"
    if default_cfg.is_file():
        return json.loads(default_cfg.read_text(encoding="utf-8"))
    return {}


def _newest_mtime(directory: Path) -> float:
    latest = 0.0
    if not directory.is_dir():
        return latest
    for item in directory.rglob("*"):
        if item.is_file():
            latest = max(latest, item.stat().st_mtime)
    return latest


def _find_feature_list(override: str | None) -> tuple[Path | None, bool]:
    if override:
        p = Path(override)
        return (p if p.is_absolute() else (REPO_ROOT / p)), True
    for rel in ("docs/feature_list.json", "feature_list.json"):
        cand = REPO_ROOT / rel
        if cand.is_file():
            return cand, False
    return None, False


def _http_get(url: str, timeout: float = 5.0) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "verify-app-doctor/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            body = resp.read(65536).decode("utf-8", errors="replace")
            return resp.status, body
    except urllib.error.HTTPError as exc:
        body = exc.read(4096).decode("utf-8", errors="replace")
        return exc.code, body


def _check_agents_md(cfg: dict[str, Any]) -> bool:
    agents_md = REPO_ROOT / cfg.get("agents_md", "AGENTS.md")
    if not agents_md.is_file():
        print(f"[WARN] Missing root AGENTS.md at {agents_md}")
        return True
    lines = len(agents_md.read_text(encoding="utf-8").splitlines())
    if lines > MAX_AGENTS_HARD:
        print(f"[FAIL] AGENTS.md bloat: {lines} lines > {MAX_AGENTS_HARD} hard cap")
        return False
    if lines > MAX_AGENTS_WARN:
        print(f"[WARN] AGENTS.md approaching cap: {lines} lines (target <= {MAX_AGENTS_WARN})")
    else:
        print(f"[ OK ] AGENTS.md concise map ({lines} lines <= {MAX_AGENTS_WARN})")
    return True


def _check_frontend_bundle(args: argparse.Namespace, cfg: dict[str, Any]) -> bool:
    frontend_src = args.frontend_src or cfg.get("frontend_src")
    frontend_dist = args.frontend_dist or cfg.get("frontend_dist")
    if not (frontend_src or frontend_dist):
        return True
    if not (frontend_src and frontend_dist):
        print("[FAIL] Both --frontend-src and --frontend-dist must be provided together")
        return False
    src_dir = (REPO_ROOT / frontend_src).resolve()
    dist_path = (REPO_ROOT / frontend_dist).resolve()
    if not src_dir.is_dir():
        print(f"[FAIL] Missing frontend source directory: {src_dir}")
        return False
    if not dist_path.exists():
        print(f"[FAIL] Missing frontend build output: {dist_path}")
        return False
    src_mtime = _newest_mtime(src_dir)
    dist_mtime = _newest_mtime(dist_path) if dist_path.is_dir() else dist_path.stat().st_mtime
    if src_mtime == 0.0:
        print(f"[FAIL] Frontend source directory is empty: {src_dir}")
        return False
    if src_mtime > dist_mtime + 1.0:
        print(f"[FAIL] STALE BUILD: {frontend_src} is newer than {frontend_dist}")
        return False
    print(f"[ OK ] Frontend bundle is fresh ({frontend_dist})")
    return True


def _validate_feature_entries(root: Path, feats: list[Any]) -> list[str]:
    bad: list[str] = []
    for feat in feats:
        if not isinstance(feat, dict):
            bad.append("non-object slice entry")
            continue
        fid, status, passes, arts = str(feat.get("id", "")), feat.get("status"), feat.get("passes"), feat.get("expected_artifacts")
        if not SLICE_ID_RE.match(fid):
            bad.append(f"invalid id {fid!r}")
        if status not in VALID_STATUSES:
            bad.append(f"{fid}: invalid status {status!r}")
        if not isinstance(passes, bool) or passes != (status == "verified"):
            bad.append(f"{fid}: inconsistent passes={passes!r} with status={status!r}")
        if arts is not None and not isinstance(arts, list):
            bad.append(f"{fid}: expected_artifacts must be a list")
        elif status == "verified" and arts:
            bad.extend(f"{fid}: missing/invalid expected_artifact `{a}`" for a in arts if not _valid_rel_artifact(root, a))
        elif status == "blocked" and not str(feat.get("blocked_reason") or "").strip():
            bad.append(f"{fid}: slice blocked without blocked_reason")
    return bad


def _validate_deliverables_and_target(data: dict[str, Any]) -> list[str]:
    bad: list[str] = []
    delivs = data.get("deliverables")
    if delivs is not None:
        if not isinstance(delivs, list) or not delivs:
            bad.append("deliverables must be a non-empty list")
        else:
            for d in delivs:
                if not isinstance(d, dict):
                    bad.append("non-object deliverable")
                    continue
                did, env, st = str(d.get("id", "")), d.get("env"), d.get("status")
                req, ev = str(d.get("requirement") or "").strip(), str(d.get("evidence") or "").strip()
                if not DELIVERABLE_ID_RE.match(did) or not req or env not in {"local", "live"} or st not in VALID_STATUSES:
                    bad.append(f"{did or 'deliverable'}: invalid fields")
                elif st == "verified" and (not ev or (env == "live" and _has_mock_evidence(ev))):
                    bad.append(f"{did}: missing or local/mock evidence on verified deliverable")
                elif st == "blocked" and not str(d.get("blocked_reason") or "").strip():
                    bad.append(f"{did}: deliverable blocked without blocked_reason")
    raw_target = data.get("target_url")
    if raw_target is not None:
        if not isinstance(raw_target, str) or not raw_target.strip() or _is_local_or_mock_url(raw_target):
            bad.append(f"invalid or local/mock target_url {raw_target!r}")
        elif not isinstance(delivs, list) or not any(isinstance(d, dict) and d.get("env") == "live" for d in delivs):
            bad.append("live target_url requires deliverables with at least one env='live' item")
    return bad


def _check_feature_list(args: argparse.Namespace, cfg: dict[str, Any]) -> bool:
    fl_path, fl_explicit = _find_feature_list(args.feature_list or cfg.get("feature_list"))
    if fl_explicit and (fl_path is None or not fl_path.is_file()):
        print(f"[FAIL] Configured feature list not found: {fl_path}")
        return False
    if not (fl_path and fl_path.is_file()):
        print("[INFO] No feature_list.json found (skipping backlog check)")
        return True
    try:
        data = json.loads(fl_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"[FAIL] Failed to parse {fl_path}: {exc}")
        return False
    if not isinstance(data, dict):
        print(f"[FAIL] {fl_path.name}: root JSON must be an object")
        return False
    feats = data.get("features", [])
    if not isinstance(feats, list) or not feats:
        print(f"[FAIL] {fl_path.name}: must contain at least one feature slice")
        return False
    root_for_art = fl_path.parent.parent if fl_path.parent.name == "docs" else fl_path.parent
    bad = [*_validate_feature_entries(root_for_art, feats), *_validate_deliverables_and_target(data)]
    if bad:
        print(f"[FAIL] {fl_path.name} consistency errors: {', '.join(bad)}")
        return False
    verified = sum(1 for f in feats if isinstance(f, dict) and f.get("status") == "verified")
    blocked = sum(1 for f in feats if isinstance(f, dict) and f.get("status") == "blocked")
    print(f"[ OK ] {fl_path.name}: {verified}/{len(feats)} verified ({blocked} blocked)")
    return True


def _check_live_health(args: argparse.Namespace, cfg: dict[str, Any]) -> bool:
    base_url = (args.base_url or cfg.get("base_url") or "").rstrip("/")
    if not base_url:
        return True
    url = _join_url(base_url, args.health_path or cfg.get("health_path", "/healthz"))
    try:
        status, _ = _http_get(url)
    except (OSError, ValueError, urllib.error.URLError) as exc:
        print(f"[FAIL] Could not reach {url}: {exc}")
        return False
    if 200 <= status < 300:
        print(f"[ OK ] Live health probe {url} -> HTTP {status}")
        return True
    print(f"[FAIL] Live health probe {url} -> HTTP {status}")
    return False


def cmd_doctor(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    print(f"=== verify_app :: doctor ({REPO_ROOT.name}) ===")
    results = [
        _check_agents_md(cfg),
        _check_frontend_bundle(args, cfg),
        _check_feature_list(args, cfg),
        _check_live_health(args, cfg),
    ]
    ok = all(results)
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def cmd_smoke(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    base_url = (args.base_url or cfg.get("base_url") or "").rstrip("/")
    if not base_url:
        print("[FAIL] smoke requires --base-url (or `base_url` in verify_app.config.json)")
        return 1
    routes = cfg.get("smoke_routes") or [cfg.get("health_path", "/healthz"), "/"]
    ok = True
    print(f"=== verify_app :: smoke ({base_url}) ===")
    for route in routes:
        url = _join_url(base_url, route)
        try:
            status, body = _http_get(url)
            if 200 <= status < 400:
                print(f"[ OK ] GET {route} -> HTTP {status} ({len(body)} chars)")
            else:
                print(f"[FAIL] GET {route} -> HTTP {status}")
                ok = False
        except (OSError, ValueError, urllib.error.URLError) as exc:
            print(f"[FAIL] GET {route} -> {exc}")
            ok = False
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def cmd_cleanup(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    print(f"=== verify_app :: cleanup ({REPO_ROOT.name}) ===")
    temp_globs = cfg.get("cleanup_globs") or []
    repo_resolved = REPO_ROOT.resolve()
    removed = 0
    ok = True
    for pattern in temp_globs:
        if ".." in Path(pattern).parts or Path(pattern).is_absolute():
            print(f"[FAIL] Unsafe cleanup_globs pattern outside repo root: {pattern!r}")
            ok = False
            continue
        for path in REPO_ROOT.glob(pattern):
            if path.is_symlink() or not _is_subpath(path.resolve(), repo_resolved):
                print(f"[FAIL] Refusing unsafe path during cleanup: {path}")
                ok = False
                continue
            if path.is_file():
                path.unlink()
                removed += 1
    if not ok:
        print("RESULT: FAIL")
        return 1
    if temp_globs:
        print(f"[ OK ] Removed {removed} synthetic test artifact(s)")
    else:
        print("[ OK ] No project cleanup hooks configured yet")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Portable SDLC Harness Verification CLI")
    parser.add_argument("--config", type=Path, default=None, help="Optional JSON config path")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Run deterministic static/build/health checks")
    p_doc.add_argument("--base-url", default="", help="Optional running app URL to probe")
    p_doc.add_argument("--health-path", default="", help="Health route (default: /healthz)")
    p_doc.add_argument("--frontend-src", default="", help="Optional frontend source dir")
    p_doc.add_argument("--frontend-dist", default="", help="Optional frontend dist file/dir")
    p_doc.add_argument("--feature-list", default="", help="Optional feature_list.json path")

    p_smoke = sub.add_parser("smoke", help="Run live HTTP smoke probes")
    p_smoke.add_argument("--base-url", default="", help="Running app base URL")
    sub.add_parser("cleanup", help="Clean synthetic test artifacts/records")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        cfg = _load_config(args.config)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    if args.command == "doctor":
        return cmd_doctor(args, cfg)
    if args.command == "smoke":
        return cmd_smoke(args, cfg)
    if args.command == "cleanup":
        return cmd_cleanup(args, cfg)
    return 1


if __name__ == "__main__":
    sys.exit(main())
