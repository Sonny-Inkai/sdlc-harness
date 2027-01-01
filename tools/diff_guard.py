#!/usr/bin/env python3
"""Repository, Backlog, Deliverable Authenticity, Shelfware & Diff Integrity Guard v4.0 (stdlib)."""
from __future__ import annotations
import fnmatch, json, re, subprocess, sys  # noqa: E401
from pathlib import Path
from typing import Any
sys.dont_write_bytecode = True
TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
from safety_rules import has_local_or_mock_evidence, is_local_or_mock_url, normalize_target_url  # noqa: E402
SKIP_DIRS = frozenset({".git", ".agents", ".claude", ".cursor", ".codex", ".github", ".windsurf", "node_modules", ".venv", "venv", "dist", "build", ".next", "__pycache__", ".pytest_cache", ".ruff_cache", ".hypothesis", "coverage", "vendor", "third_party", "drop-in"})
SLICE_ID_RE, DELIVERABLE_ID_RE = re.compile(r"^F-[0-9]{3}$"), re.compile(r"^D-[0-9]{3}$")
VALID_STATUSES = frozenset({"pending", "in_progress", "verified", "blocked"})
INLINE_PATH_RE = re.compile(r"`((?:src|app|web|admin-web|mcp-widgets|scripts|tests|harness|docs|studio)/[A-Za-z0-9_./-]+)`")
ASSERT_RE = re.compile(r"(?:\bassert\b|\bself\.assert\w+\b|\bexpect\s*\(|\bassert_(?:eq|ne)!\b)")
TEST_DEF_RE = re.compile(r"(?:^\s*(?:async\s+)?def\s+test_\w+|^\s*(?:it|test)\s*\()")
DIFF_BAN_PATTERNS = (("added test skip", re.compile(r"(?:\b(?:it|test|describe)\.skip\s*\(|@pytest\.mark\.skip\b|@unittest\.skip\b)")), ("added @ts-ignore", re.compile(r"@ts-ignore\b|@ts-expect-error(?!\s+\S)")), ("added bare eslint-disable", re.compile(r"eslint-disable(?!-next-line\s+\S+\s+--)")))
RECEIPT_SHA_RE = re.compile(r"(?:([A-Za-z0-9_.-]+)@)?([0-9a-f]{7,40})(\+wt)?\b", re.I)
RECEIPT_FILE_EXTS = (".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".sh", ".ps1", ".sql", ".conf", ".yml", ".yaml", ".json", ".toml")
def _is_test_path(rel_path: str) -> bool:
    return any(tok in f"/{rel_path.replace(chr(92), '/').lower()}" for tok in ("/test_", "_test.", ".test.", ".spec.", "/tests/"))
def _iter_source_files(root: Path, suffixes: set[str]) -> list[Path]:
    return sorted(p for p in root.rglob("*") if not any(part in SKIP_DIRS for part in (p.relative_to(root).parts if p.is_relative_to(root) else p.parts)) and p.is_file() and p.suffix.lower() in suffixes)
def _valid_rel_artifact(root: Path, raw: Any) -> bool:
    if not isinstance(raw, str) or not raw.strip() or bool(Path(raw.strip()).anchor):
        return False
    cand = (root / raw.strip()).resolve()
    return cand.is_relative_to(root.resolve()) and cand.is_file() and cand.stat().st_size > 0
def check_agents_md(root: Path, *, check_stale_paths: bool = False) -> tuple[list[str], list[str]]:
    agents_md = root / "AGENTS.md"
    if not agents_md.is_file():
        return [], []
    text = agents_md.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    errors = [f"AGENTS.md has {len(lines)} lines (exceeds hard cap 120)"] if len(lines) > 120 else []
    warnings = [f"AGENTS.md has {len(lines)} lines (target <= 100)"] if 100 < len(lines) <= 120 else []
    if check_stale_paths:
        for m in INLINE_PATH_RE.finditer(text):
            rel = m.group(1).rstrip(".,:;)")
            if not any(ch in rel for ch in "*<>") and not (root / rel).exists() and not (root.parent / rel).exists():
                errors.append(f"AGENTS.md references missing path `{rel}`")
    return errors, warnings
def _expand_inv_patterns(inv_col: str) -> list[str]:
    pats: list[str] = []
    for raw in re.findall(r"`([^`]+)`", inv_col):
        tok = raw.strip()
        if not tok or " " in tok or tok.startswith("/") or not ("/" in tok or "*" in tok or tok.endswith(RECEIPT_FILE_EXTS)):
            continue
        if m := re.search(r"\{([^{}]+)\}", tok):
            pats.extend(tok[: m.start()] + opt.strip() + tok[m.end() :] for opt in m.group(1).split(",") if opt.strip())
        else:
            pats.append(tok)
    return pats
def _changed_files_since(repo_dir: Path, sha: str, committed_only: bool, cache: dict[tuple[str, str, bool], list[str]]) -> list[str]:
    key = (str(repo_dir), sha, committed_only)
    if key not in cache:
        ref = f"{sha}..HEAD" if committed_only else sha
        res = subprocess.run(["git", "-C", str(repo_dir), "diff", "--name-only", ref], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        cache[key] = [ln.strip().replace("\\", "/") for ln in res.stdout.splitlines() if ln.strip()] if res.returncode == 0 else []
    return cache[key]
def _find_stale_receipt_hit(root: Path, sha_col: str, pats: list[str], cache: dict[tuple[str, str, bool], list[str]]) -> tuple[str, str, str] | None:
    for repo_name, sha, plus_wt in RECEIPT_SHA_RE.findall(sha_col):
        repo_dir = (root / repo_name) if (repo_name and (root / repo_name / ".git").exists()) else (root if (root / ".git").exists() else None)
        if repo_dir is None:
            continue
        for cf in _changed_files_since(repo_dir, sha, bool(plus_wt), cache):
            for pat in pats:
                if fnmatch.fnmatch(cf, pat) or ("/" not in pat and fnmatch.fnmatch(Path(cf).name, pat)) or cf.startswith(pat.rstrip("/") + "/"):
                    return cf, sha, pat
    return None
def _is_receipt_data_row(ln: str, cells: list[str]) -> bool:
    if len(cells) < 7 or cells[0].lower().startswith("receipt") or ("<" in ln and ">" in ln) or "YYYY-MM-DD" in cells[1]:
        return False
    return not all(set(c) <= set(":- ") for c in cells if c)
def _check_handoff_lines(root: Path) -> tuple[list[str], list[str]]:
    handoff = next((root / r for r in ("docs/HANDOFF.md", "HANDOFF.md") if (root / r).is_file()), None)
    if handoff is None:
        return [], []
    n = len(handoff.read_text(encoding="utf-8", errors="replace").splitlines())
    return ([f"HANDOFF.md has {n} lines (exceeds hard cap 45 — overwrite in place <=35 lines)"] if n > 45 else []), ([f"HANDOFF.md has {n} lines (target <= 35)"] if 35 < n <= 45 else [])
def check_memory_hygiene(root: Path, *, require_all_verified: bool = False) -> tuple[list[str], list[str]]:
    errors, warnings = _check_handoff_lines(root)
    receipts = next((root / r for r in ("docs/OPS_RECEIPTS.md", "OPS_RECEIPTS.md") if (root / r).is_file()), None)
    if receipts is None:
        return errors, warnings
    diff_cache: dict[tuple[str, str, bool], list[str]] = {}
    for ln in receipts.read_text(encoding="utf-8", errors="replace").splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")] if ln.lstrip().startswith("|") else []
        if not _is_receipt_data_row(ln, cells):
            continue
        rid, sha_col, inv_col = cells[0].strip("*` ") or "row", cells[4], cells[6]
        if not RECEIPT_SHA_RE.search(sha_col):
            errors.append(f"OPS_RECEIPTS ({rid}): missing git commit SHA provenance in column 5 (`{sha_col[:40]}`)")
        if not inv_col or inv_col.lower().strip("`* ") in {"-", "none", "n/a", "tbd", "todo"}:
            errors.append(f"OPS_RECEIPTS ({rid}): missing actionable `Invalidated-If` trigger in column 7")
        elif hit := _find_stale_receipt_hit(root, sha_col, _expand_inv_patterns(inv_col), diff_cache):
            (errors if require_all_verified else warnings).append(f"OPS_RECEIPTS ({rid}): stale receipt — `{hit[0]}` changed since `{hit[1]}` (matches Invalidated-If `{hit[2]}`)")
    return errors, warnings
def _check_deliverable_item(item: dict[str, Any], fl_name: str, require_verified: bool) -> list[str]:
    errs: list[str] = []
    did, env, status = str(item.get("id", "")), item.get("env"), item.get("status")
    req, ev = str(item.get("requirement") or "").strip(), str(item.get("evidence") or "").strip()
    if not DELIVERABLE_ID_RE.match(did):
        errs.append(f"{fl_name}: invalid deliverable id {did!r}")
    if not req:
        errs.append(f"{fl_name} ({did}): deliverable missing non-empty requirement")
    if env not in {"local", "live"}:
        errs.append(f"{fl_name} ({did}): deliverable env must be 'local' or 'live', got {env!r}")
    if status not in VALID_STATUSES:
        errs.append(f"{fl_name} ({did}): invalid deliverable status {status!r}")
    elif status == "verified":
        if not ev:
            errs.append(f"{fl_name} ({did}): deliverable marked verified without evidence")
        elif env == "live" and has_local_or_mock_evidence(ev):
            errs.append(f"Artifact authenticity violation ({did}): live deliverable cites local/mock evidence `{ev[:80]}`")
    elif status == "blocked":
        if not str(item.get("blocked_reason") or "").strip():
            errs.append(f"{fl_name} ({did}): deliverable blocked without blocked_reason")
    elif require_verified:
        errs.append(f"{fl_name} ({did}): deliverable status is {status!r} (not yet verified)")
    return errs
def _check_target_url_contract(data: dict[str, Any], fl_name: str, delivs: Any, *, require_all_verified: bool, canary_url: str, verified_canary_urls: set[str] | None) -> list[str]:
    raw_target = data.get("target_url")
    if raw_target is None:
        return []
    if not isinstance(raw_target, str) or not raw_target.strip() or is_local_or_mock_url(raw_target):
        return [f"{fl_name}: target_url `{raw_target}` must be null or a real non-local staging/production URL"]
    live_items = [d for d in (delivs if isinstance(delivs, list) else []) if isinstance(d, dict) and d.get("env") == "live"]
    if not live_items:
        return [f"{fl_name}: live target_url `{raw_target}` requires deliverables with at least one env='live' item"]
    if all(d.get("status") == "blocked" for d in live_items):
        return []
    norm_t = normalize_target_url(raw_target)
    if (require_all_verified or bool(canary_url.strip())) and normalize_target_url(canary_url) != norm_t:
        return [f"{fl_name}: live target_url `{raw_target}` requires matching `--canary-url {raw_target}`"]
    if verified_canary_urls is not None and norm_t not in verified_canary_urls:
        return [f"live target_url `{raw_target}` not verified since last edit — run `python -B harness/tools/check_gate.py --root . --canary-url {raw_target}`"]
    return []
def _check_slice_item(root: Path, feat: Any, fl_name: str, require_all_verified: bool) -> list[str]:
    if not isinstance(feat, dict):
        return [f"{fl_name}: invalid non-object slice entry"]
    errs: list[str] = []
    fid, status, passes, arts = str(feat.get("id", "")), feat.get("status"), feat.get("passes"), feat.get("expected_artifacts")
    if not SLICE_ID_RE.match(fid):
        errs.append(f"{fl_name}: invalid slice id {fid!r}")
    if status not in VALID_STATUSES:
        errs.append(f"{fl_name} ({fid}): invalid slice status {status!r}")
    if not isinstance(passes, bool) or passes != (status == "verified"):
        errs.append(f"{fl_name} ({fid}): passes={passes!r} must be bool matching status=='verified' ({status!r})")
    if arts is not None and not isinstance(arts, list):
        errs.append(f"{fl_name} ({fid}): expected_artifacts must be a list")
    elif status == "verified" and arts:
        errs.extend(f"{fl_name} ({fid}): missing or invalid expected_artifact `{a}`" for a in arts if not _valid_rel_artifact(root, a))
    elif status == "blocked" and not str(feat.get("blocked_reason") or "").strip():
        errs.append(f"{fl_name} ({fid}): slice blocked without blocked_reason")
    elif require_all_verified and status in {"pending", "in_progress"}:
        errs.append(f"{fl_name} ({fid}): slice status is {status!r} (not yet verified)")
    return errs
def validate_feature_list_data(root: Path, data: Any, fl_name: str = "feature_list.json", *, require_all_verified: bool = False, require_deliverables_verified: bool = False, canary_url: str = "", verified_canary_urls: set[str] | None = None) -> list[str]:
    if not isinstance(data, dict):
        return [f"{fl_name}: root JSON must be an object"]
    feats, delivs, errors = data.get("features"), data.get("deliverables"), []
    if not isinstance(feats, list) or not feats:
        errors.append(f"{fl_name}: features must be a non-empty list")
    else:
        errors.extend(e for feat in feats for e in _check_slice_item(root, feat, fl_name, require_all_verified))
    req_deliv = require_all_verified or require_deliverables_verified
    if delivs is not None:
        if not isinstance(delivs, list) or not delivs:
            errors.append(f"{fl_path_lbl}: deliverables must be a non-empty list" if (fl_path_lbl := fl_name) else "")
        else:
            errors.extend(e for d in delivs for e in (_check_deliverable_item(d, fl_name, req_deliv) if isinstance(d, dict) else [f"{fl_name}: invalid deliverable"]))
    errors.extend(_check_target_url_contract(data, fl_name, delivs, require_all_verified=require_all_verified, canary_url=canary_url, verified_canary_urls=verified_canary_urls))
    return errors
def check_feature_list(root: Path, *, require_all_verified: bool = False, require_deliverables_verified: bool = False, canary_url: str = "", verified_canary_urls: set[str] | None = None) -> tuple[list[str], list[str]]:
    fl_path = next((root / r for r in ("docs/feature_list.json", "feature_list.json") if (root / r).is_file()), None)
    if fl_path is None:
        return (["Missing feature_list.json under --require-all-verified"] if require_all_verified else []), []
    try:
        data = json.loads(fl_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"Invalid JSON in {fl_path.name}: {exc}"], []
    return validate_feature_list_data(root, data, fl_path.name, require_all_verified=require_all_verified, require_deliverables_verified=require_deliverables_verified, canary_url=canary_url, verified_canary_urls=verified_canary_urls), []
def check_design_system_shelfware(root: Path) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    for pkg_json in _iter_source_files(root, {".json"}):
        if pkg_json.name != "package.json" or not (pkg_json.parent / "src").is_dir():
            continue
        src_dir = pkg_json.parent / "src"
        try:
            pkg = json.loads(pkg_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        ui_libs = [k for k in {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})} if k == "@base-ui/react" or k.startswith("@radix-ui/")]
        tsx_files = _iter_source_files(src_dir, {".ts", ".tsx", ".js", ".jsx"})
        if not ui_libs or not tsx_files:
            continue
        corpus = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in tsx_files)
        inline_styles, rel_pkg = len(re.findall(r"\bstyle=\{\{", corpus)), pkg_json.relative_to(root).as_posix()
        if not any(lib in corpus for lib in ui_libs):
            errors.append(f"Design-system shelfware ({rel_pkg}): {', '.join(ui_libs)} installed but imported 0 times in src/ ({inline_styles} inline `style={{{{}}}}`).")
        elif not (src_dir / "components" / "ui").is_dir() and inline_styles >= 50:
            errors.append(f"Design-system bypass ({rel_pkg}): missing `src/components/ui/` while using {inline_styles} inline `style={{{{}}}}` overrides.")
        elif inline_styles > 40:
            warnings.append(f"{rel_pkg}: {inline_styles} inline `style={{{{}}}}` blocks found; prefer Tailwind/CSS tokens.")
    return errors, warnings
def check_file_bloat(root: Path, max_lines: int = 600, only_files: set[Path] | None = None) -> list[str]:
    errors: list[str] = []
    for path in _iter_source_files(root, {".py", ".ts", ".tsx", ".js", ".jsx", ".dart"}):
        rel = path.relative_to(root).as_posix()
        if (only_files is None or path.resolve() in only_files) and not _is_test_path(rel):
            count = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
            if count > max_lines:
                errors.append(f"File bloat ({rel}): {count} lines exceeds threshold {max_lines}; split module/component.")
    return errors
def _parse_diff_header(line: str, cur_file: str, old_file: str, is_test: bool, errors: list[str]) -> tuple[bool, str, str, bool]:
    if line.startswith("--- a/"):
        old_file = line[6:].strip()
        return True, old_file, old_file, _is_test_path(old_file)
    if not line.startswith("+++ "):
        return False, cur_file, old_file, is_test
    if line.startswith("+++ /dev/null") and old_file and _is_test_path(old_file):
        errors.append(f"Test tampering: deleted test file `{old_file}` in git diff")
        return True, cur_file, old_file, True
    cur_file = line[6:].strip() if line.startswith("+++ b/") else cur_file
    return True, cur_file, old_file, (_is_test_path(cur_file) if line.startswith("+++ b/") else is_test)
def check_git_diff_integrity(root: Path) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    res = subprocess.run(["git", "-C", str(root), "diff", "--unified=0", "HEAD", "--", "."], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if res.returncode != 0 or not res.stdout.strip():
        return errors, warnings
    cur_file = old_file = ""
    is_test = False
    added_code = added_asserts = removed_asserts = added_tests = removed_tests = 0
    for line in res.stdout.splitlines():
        handled, cur_file, old_file, is_test = _parse_diff_header(line, cur_file, old_file, is_test, errors)
        if handled:
            continue
        if line.startswith("+"):
            body, added_code = line[1:], added_code + 1
            errors.extend(f"Diff integrity ({cur_file}): {lbl}" for lbl, pat in DIFF_BAN_PATTERNS if pat.search(body))
            if is_test:
                added_asserts += len(ASSERT_RE.findall(body))
                added_tests += 1 if TEST_DEF_RE.search(body) else 0
        elif line.startswith("-") and is_test:
            removed_asserts += len(ASSERT_RE.findall(line[1:]))
            removed_tests += 1 if TEST_DEF_RE.search(line[1:]) else 0
    if removed_tests > added_tests:
        errors.append(f"Test tampering: net deleted {removed_tests - added_tests} test case(s) in git diff")
    if removed_asserts > added_asserts:
        errors.append(f"Test tampering: net deleted {removed_asserts - added_asserts} assertion(s) in git diff")
    if added_code > 400:
        warnings.append(f"Diff blast radius: +{added_code} added lines (>400); run a `/simplify` pass before ship.")
    return errors, warnings
def check_storyboard(root: Path) -> list[str]:
    if (root / "docs" / "USER_FLOW_STORYBOARD.html").is_file() or (root / "USER_FLOW_STORYBOARD.html").is_file():
        return ["Banned raw HTML storyboard (`USER_FLOW_STORYBOARD.html`) in repo — emit gitignored `test-results/storyboard/WALKTHROUGH.md` instead"]
    sb_dir = next((root / r for r in ("e2e/test-results/storyboard", "test-results/storyboard") if (root / r).is_dir()), None)
    if sb_dir is None or not _valid_rel_artifact(sb_dir, "WALKTHROUGH.md") or not (sb_dir / "manifest.json").is_file():
        return ["Missing or empty `test-results/storyboard/WALKTHROUGH.md` or `manifest.json` under --require-storyboard"]
    try:
        data = json.loads((sb_dir / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"Invalid storyboard manifest.json: {exc}"]
    flows = data.get("flows") if isinstance(data, dict) else None
    tf, ts = (data.get("total_flows"), data.get("total_steps")) if isinstance(data, dict) else (0, 0)
    if not isinstance(flows, list) or not flows or not (isinstance(tf, int) and not isinstance(tf, bool) and tf == len(flows) and isinstance(ts, int) and not isinstance(ts, bool) and ts >= 3):
        return ["Storyboard incomplete: manifest `flows`, matching `total_flows`, and `total_steps>=3` required"]
    step_imgs = [s.get("imageFile") if isinstance(s, dict) else None for f in flows for s in (f.get("steps") if isinstance(f, dict) and isinstance(f.get("steps"), list) and f.get("steps") else [None])]
    bad = next((str(img) for img in step_imgs if not _valid_rel_artifact(sb_dir, img) or Path(str(img).strip()).suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}), None)
    if bad is not None or ts != len(step_imgs):
        return [f"Storyboard invalid step artifact or mismatched total_steps ({bad})"]
    return [] if len({(sb_dir / str(i).strip()).resolve() for i in step_imgs}) >= 3 else ["Storyboard incomplete: need >=3 distinct step images"]
def run_all_guards(root: Path, *, require_all_verified: bool = False, require_storyboard: bool = False, strict_complexity: bool = False, check_diff: bool = False, strict_stale_paths: bool = False, canary_url: str = "", only_files: set[Path] | None = None) -> dict[str, Any]:
    errors, warnings = [], []
    for errs, warns in (check_agents_md(root, check_stale_paths=strict_stale_paths), check_memory_hygiene(root, require_all_verified=require_all_verified), check_feature_list(root, require_all_verified=require_all_verified, canary_url=canary_url), check_design_system_shelfware(root), (check_git_diff_integrity(root) if check_diff else ([], []))):
        errors.extend(errs)
        warnings.extend(warns)
    errors.extend(check_storyboard(root) if require_storyboard else [])
    errors.extend(check_file_bloat(root, only_files=only_files) if strict_complexity else [])
    return {"errors": errors, "warnings": warnings}
