#!/usr/bin/env python3
"""Zero-NIH Unified Quality, Anti-Slop, OpenSpec & Post-Deploy Canary Gate Runner v4.0 (Python 3.9+ stdlib)."""
from __future__ import annotations
import argparse, http.client, json, os, shutil, subprocess, sys, urllib.error, urllib.request  # noqa: E401
from pathlib import Path
from typing import Any
sys.dont_write_bytecode = True
HARNESS_DIR, TOOLS_DIR = Path(__file__).resolve().parents[1], Path(__file__).resolve().parent
SGCONFIG_PATH = HARNESS_DIR / "sgconfig.yml"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
from diff_guard import SKIP_DIRS, _iter_source_files, run_all_guards  # noqa: E402
from safety_rules import is_local_or_mock_url  # noqa: E402
RUFF_BASE_RULES, RUFF_EXCLUDES = "E9,F63,F7,F82,PGH003,PGH004", ",".join(sorted(SKIP_DIRS))
def _run_cmd(cmd: list[str], cwd: Path, timeout: int = 90) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return subprocess.CompletedProcess(cmd, 124, "", str(exc))
def _uvx_cached_or_online(pkg_args: list[str], probe_arg: str = "--version") -> list[str] | None:
    if not shutil.which("uvx"):
        return None
    offline_cmd = ["uvx", "--offline", *pkg_args]
    return offline_cmd if _run_cmd([*offline_cmd, probe_arg], cwd=HARNESS_DIR, timeout=10).returncode == 0 else ["uvx", *pkg_args]
def _find_ruff_cmd() -> list[str] | None:
    return ["ruff"] if shutil.which("ruff") else _uvx_cached_or_online(["ruff"])
def _find_ast_grep_cmd() -> list[str] | None:
    return ["ast-grep"] if shutil.which("ast-grep") else _uvx_cached_or_online(["--from", "ast-grep-cli", "ast-grep"])
def _find_impeccable_cmd(root: Path) -> list[str] | None:
    if shutil.which("impeccable"):
        return ["impeccable"]
    cache_root = Path.home() / ".impeccable" / "bin"
    candidates = sorted(cache_root.glob(f"*/{'impeccable.exe' if os.name == 'nt' else 'impeccable'}"), reverse=True) if cache_root.is_dir() else []
    if candidates:
        return [str(candidates[0])]
    for base_dir in (root, HARNESS_DIR.parent):
        launcher = base_dir / ".agents" / "skills" / "impeccable" / "scripts" / ("impeccable.cmd" if os.name == "nt" else "impeccable")
        if launcher.is_file():
            return [str(launcher)]
    npx = shutil.which("npx")
    return [npx, "-y", "impeccable@4.11.1"] if npx else None
def _collect_changed_files(root: Path) -> set[Path] | None:
    top = _run_cmd(["git", "-C", str(root), "rev-parse", "--show-toplevel"], cwd=root, timeout=10)
    if top.returncode != 0 or not top.stdout.strip():
        return None
    git_root = Path(top.stdout.strip()).resolve()
    diff_res = _run_cmd(["git", "-C", str(git_root), "diff", "--name-only", "HEAD"], cwd=root, timeout=15)
    untracked = _run_cmd(["git", "-C", str(git_root), "ls-files", "--others", "--exclude-standard"], cwd=root, timeout=15)
    cands = ((git_root / r.strip()).resolve() for r in f"{diff_res.stdout}\n{untracked.stdout}".splitlines() if r.strip())
    return {c for c in cands if c.is_relative_to(root) and c.is_file() and not any(p in SKIP_DIRS for p in c.relative_to(root).parts)}
def _parse_openspec_json(raw: str) -> dict[str, Any]:
    idx = raw.find("{")
    if idx >= 0:
        try:
            obj = json.loads(raw[idx:])
            return obj if isinstance(obj, dict) else {}
        except json.JSONDecodeError:
            pass
    return {}
def run_openspec_gate(root: Path, *, check_archived: bool = False) -> tuple[list[str], list[str]]:
    os_dir = root / "openspec"
    if not os_dir.is_dir():
        return [], []
    if not any((os_dir / k).exists() for k in ("config.yaml", "specs", "changes")):
        return ["openspec/ directory is uninitialized (missing config.yaml/specs/changes) — run `openspec init` or remove empty openspec/"], []
    os_bin = shutil.which("openspec")
    if not os_bin:
        return [], ["openspec/ found but `openspec` CLI is not installed (`npm i -g @fission-ai/openspec@latest`)"]
    errors: list[str] = []
    for flag in (("--all", "--archived") if check_archived else ("--all",)):
        res = _run_cmd([os_bin, "validate", flag, "--strict", "--no-interactive", "--json"], cwd=root, timeout=30)
        data = _parse_openspec_json(res.stdout or "")
        os_root = str((data.get("root") or {}).get("path") or "") if isinstance(data.get("root"), dict) else ""
        if os_root and Path(os_root).resolve() != root.resolve():
            return [f"openspec resolved parent root `{os_root}` instead of `{root}` — initialize `{os_dir}`"], []
        items = data.get("items") if isinstance(data.get("items"), list) else []
        bad = [it for it in items if isinstance(it, dict) and not it.get("valid", True)]
        for it in bad:
            msgs = "; ".join(str(x.get("message") or "invalid") for x in (it.get("issues") or [])[:3] if isinstance(x, dict)) or "invalid"
            errors.append(f"openspec [{it.get('type')}:{it.get('id')}]: {msgs}")
        if res.returncode != 0 and not bad:
            errors.append(f"openspec validate {flag} failed (exit {res.returncode}): {(res.stderr or res.stdout).strip()[:200]}")
    return errors, []
def run_ruff_gate(root: Path, *, strict_complexity: bool = False, only_files: set[Path] | None = None) -> tuple[list[str], list[str]]:
    py_files = [p for p in _iter_source_files(root, {".py"}) if only_files is None or p.resolve() in only_files]
    if not py_files:
        return [], []
    base = _find_ruff_cmd()
    if not base:
        return ["Missing required OSS scanner `ruff` (install `uv` or `ruff`)"], []
    rules, targets = (f"{RUFF_BASE_RULES},C901" if strict_complexity else RUFF_BASE_RULES), ([str(p) for p in py_files] if only_files is not None else [str(root)])
    res = _run_cmd([*base, "check", "--no-cache", "--output-format", "concise", "--exclude", RUFF_EXCLUDES, "--select", rules, "--per-file-ignores", "**/tests/*:C901", "--per-file-ignores", "tests/*:C901", "--per-file-ignores", "**/test_*.py:C901", "--config", "lint.mccabe.max-complexity=15", *targets], cwd=root)
    lines = [ln.strip() for ln in (res.stdout or res.stderr).splitlines() if ln.strip() and not ln.startswith("Found ")] if res.returncode != 0 else []
    return [f"ruff: {ln}" for ln in lines[:25]], []
def run_ast_grep_gate(root: Path, *, only_files: set[Path] | None = None) -> tuple[list[str], list[str]]:
    src_files = [p for p in _iter_source_files(root, {".py", ".ts", ".tsx", ".js", ".jsx"}) if only_files is None or p.resolve() in only_files]
    if not src_files:
        return [], []
    base = _find_ast_grep_cmd()
    if not base:
        return ["Missing required OSS scanner `ast-grep` (install `uv` or `ast-grep-cli`)"], []
    res = _run_cmd([*base, "scan", "-c", str(SGCONFIG_PATH), "--json=stream", *([str(p) for p in src_files] if only_files is not None else [str(root)])], cwd=root)
    errors, warnings = [], []
    for raw in res.stdout.splitlines():
        if not raw.strip():
            continue
        try:
            item = json.loads(raw)
        except json.JSONDecodeError:
            continue
        fpath = str(item.get("file") or "")
        if not any(part in SKIP_DIRS for part in Path(fpath).parts):
            line_no = int((item.get("range") or {}).get("start", {}).get("line", 0)) + 1
            entry = f"ast-grep [{item.get('ruleId') or 'rule'}] {fpath}:{line_no}: {item.get('message') or 'violation'}"
            (warnings if str(item.get("severity") or "error").lower() == "warning" else errors).append(entry)
    if res.returncode not in (0, 1) and not errors:
        errors.append(f"ast-grep execution failed (exit {res.returncode}): {(res.stderr or res.stdout).strip()[:240]}")
    return errors, warnings
def _discover_frontend_dirs(root: Path) -> list[Path]:
    return [p.parent for p in _iter_source_files(root, {".json"}) if p.name == "package.json" and (p.parent / "src").is_dir()]
def _parse_impeccable_findings(raw_out: str) -> list[dict[str, Any]]:
    text = raw_out.strip()
    for candidate in ((text, text[text.find("[") :] if "[" in text else "") if text else ()):
        if candidate:
            try:
                parsed = json.loads(candidate)
                items = parsed if isinstance(parsed, list) else (parsed.get("findings") or parsed.get("issues") or parsed.get("results") or [] if isinstance(parsed, dict) else [])
                return [x for x in items if isinstance(x, dict)]
            except json.JSONDecodeError:
                continue
    return []
def _classify_impeccable_item(item: dict[str, Any], target: str, is_live_url: bool) -> tuple[bool, str]:
    sev = str(item.get("severity") or "warning").lower()
    advisory = bool(item.get("advisory")) or sev == "advisory"
    rid = item.get("antipattern") or item.get("ruleId") or item.get("id") or "ui"
    snippet, desc = str(item.get("snippet") or "").strip(), str(item.get("description") or item.get("message") or "").strip()
    detail = f"{snippet} — {desc}" if snippet and desc else (snippet or desc)
    return ((not advisory) and (sev in {"error", "high", "critical"} or (is_live_url and sev == "warning"))), f"impeccable [{rid}] ({item.get('selector') or item.get('file') or target}): {detail}"
def run_impeccable_gate(root: Path, url: str = "", *, strict_ui: bool = False) -> tuple[list[str], list[str]]:
    targets = [(url.strip(), True)] if url.strip() else ([(str(d / "src"), False) for d in _discover_frontend_dirs(root)] if strict_ui else [])
    if not targets:
        return [], []
    base = _find_impeccable_cmd(root)
    if not base:
        return ["Missing required OSS UI scanner `impeccable` (`npx -y impeccable@4.11.1`)"], []
    errors, warnings = [], []
    for target, is_live in targets:
        res = _run_cmd([*base, "detect", target, "--json"], cwd=root, timeout=90)
        findings = _parse_impeccable_findings(res.stdout or "")
        for f in findings:
            is_err, formatted = _classify_impeccable_item(f, target, is_live)
            (errors if is_err else warnings).append(formatted)
        if res.returncode != 0 and not findings:
            errors.append(f"impeccable detect failed on {target} (exit {res.returncode}): {' | '.join((res.stderr or res.stdout).strip().splitlines()[:4]) or 'target unreachable or scan error'}")
    return errors, warnings
class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if is_local_or_mock_url(newurl):
            raise urllib.error.URLError(f"redirected to local/mock target `{newurl}`")
        return super().redirect_request(req, fp, code, msg, headers, newurl)
def _probe_http_url(url: str, timeout: int = 15) -> tuple[int, str, str, str]:
    with urllib.request.build_opener(_SafeRedirect()).open(urllib.request.Request(url, headers={"User-Agent": "SDLC-Harness-Canary/4.0"}), timeout=timeout) as resp:
        return int(getattr(resp, "status", 200)), str(resp.headers.get("Content-Type") or ""), resp.read(4096).decode("utf-8", errors="replace"), str(resp.geturl() or url)
def run_canary_gate(root: Path, canary_url: str, *, fast: bool = False, strict_ui: bool = False) -> tuple[list[str], list[str]]:
    url = canary_url.strip()
    if not url:
        return [], []
    if is_local_or_mock_url(url):
        return [f"canary-url rejected local/mock target `{url}` — must be a live staging/production URL"], []
    try:
        status, ctype, body, final_url = _probe_http_url(url)
    except urllib.error.HTTPError as exc:
        return [f"canary-url HTTP {exc.code} on {url}"], []
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError, ValueError) as exc:
        return [f"canary-url unreachable ({url}): {exc}"], []
    if is_local_or_mock_url(final_url):
        return [f"canary-url redirected to local/mock target `{final_url}`"], []
    if status != 200 or not body.strip():
        return [f"canary-url unhealthy response (HTTP {status}, {len(body.strip())} bytes) on {url}"], []
    has_fe = strict_ui or bool(_discover_frontend_dirs(root))
    if not fast and has_fe and "text/html" not in ctype.lower():
        return [f"canary-url expected rendered text/html for UI app on {url}, got `{ctype or 'unknown'}`"], []
    return run_impeccable_gate(root, final_url, strict_ui=False) if (not fast and (has_fe or "text/html" in ctype.lower())) else ([], [])
def run_oxlint_gate(root: Path) -> tuple[list[str], list[str]]:
    fe_dirs, npx = _discover_frontend_dirs(root), shutil.which("npx")
    if not fe_dirs or not npx:
        return [], []
    errors, warnings = [], []
    for fe in fe_dirs:
        local_bin = fe / "node_modules" / ".bin" / ("oxlint.cmd" if os.name == "nt" else "oxlint")
        res = _run_cmd([str(local_bin), "src"] if local_bin.is_file() else [npx, "--offline", "--yes", "oxlint", "src"], cwd=fe, timeout=60)
        combined = f"{res.stdout}\n{res.stderr}"
        if res.returncode != 0 and any(tok in combined for tok in ("ENOTCACHED", "EAI_AGAIN", "ENOTFOUND")):
            warnings.append(f"oxlint skipped offline ({fe.relative_to(root).as_posix()}): not in local npm cache")
        elif res.returncode != 0:
            errors.append(f"oxlint ({fe.relative_to(root).as_posix()}): {' | '.join([ln.strip() for ln in combined.splitlines() if ln.strip()][:10])}")
    return errors, warnings
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Zero-NIH SDLC Harness v4.0 Unified Gate (`ruff` + `ast-grep` + `openspec` + `impeccable` + `--canary-url`).", allow_abbrev=False)
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--url", default="", help="Live rendered URL for `impeccable detect <url>`")
    p.add_argument("--canary-url", default="", help="Post-deploy non-local staging/production URL for live HTTP 200 + DOM canary check")
    for flag in ("--fast", "--changed-only", "--strict-ui", "--strict-complexity", "--require-all-verified", "--require-storyboard", "--check-diff-integrity", "--strict-stale-paths", "--strict-all", "--json"):
        p.add_argument(flag, action="store_true")
    return p
def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.root.expanduser().resolve()
    if not root.is_dir():
        payload = {"version": "4.0.0", "root": str(root), "url": args.url or None, "canary_url": args.canary_url or None, "status": "fail", "error_count": 1, "warning_count": 0, "errors": [f"Target --root directory does not exist: {root}"], "warnings": []}
        print(json.dumps(payload, indent=2) if args.json else f"[FAIL] Target --root directory does not exist: {root}\nRESULT: FAIL (1 errors, 0 warnings)")
        return 1
    strict_ui, strict_cc = (args.strict_ui or args.strict_all), (args.strict_complexity or args.strict_all)
    changed = _collect_changed_files(root) if args.changed_only else None
    no_git_changed = args.changed_only and changed is None
    effective_cc = strict_cc and not no_git_changed
    guards = run_all_guards(root, require_all_verified=args.require_all_verified, require_storyboard=args.require_storyboard, strict_complexity=effective_cc, check_diff=(args.check_diff_integrity or args.strict_all), strict_stale_paths=(args.strict_stale_paths or args.strict_all), canary_url=args.canary_url, only_files=(set() if no_git_changed else changed))
    errors, warnings = list(guards["errors"]), list(guards["warnings"])
    if no_git_changed:
        warnings.append("--changed-only: no .git metadata found; skipped legacy file-bloat/C901 while running full bug/AST/UI checks.")
    gates = (run_openspec_gate(root, check_archived=(args.require_all_verified or args.strict_all)), run_ruff_gate(root, strict_complexity=effective_cc, only_files=changed), run_ast_grep_gate(root, only_files=changed), (([], []) if args.fast and not args.url else run_impeccable_gate(root, args.url, strict_ui=strict_ui)), run_canary_gate(root, args.canary_url, fast=args.fast, strict_ui=strict_ui), (run_oxlint_gate(root) if args.strict_all else ([], [])))
    for e, w in gates:
        errors.extend(e)
        warnings.extend(w)
    payload = {"version": "4.0.0", "root": str(root), "url": args.url or None, "canary_url": args.canary_url or None, "status": "pass" if not errors else "fail", "error_count": len(errors), "warning_count": len(warnings), "errors": errors, "warnings": warnings}
    print(json.dumps(payload, indent=2) if args.json else "\n".join([f"=== SDLC Harness v4.0 Zero-NIH Gate ({root.name}) ===", *[f"[WARN] {w}" for w in warnings], *[f"[FAIL] {e}" for e in errors], f"RESULT: {'PASS' if not errors else 'FAIL'} ({len(errors)} errors, {len(warnings)} warnings)"]))
    return 0 if not errors else 1
if __name__ == "__main__":
    sys.exit(main())
