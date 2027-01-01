#!/usr/bin/env python3
"""Lean Cross-Agent Skill Sync, Hook Wirer & Parity Checker v4.0 (stdlib-only)."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any
sys.dont_write_bytecode = True
HARNESS_DIR = Path(__file__).resolve().parent
TOOLS_DIR = HARNESS_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
from diff_guard import validate_feature_list_data  # noqa: E402
MANIFEST_PATH = HARNESS_DIR / "MANIFEST.json"
SKILLS_SRC_DIR = HARNESS_DIR / "skills"
TEMPLATES_DIR = HARNESS_DIR / "templates"
SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
SLICE_ID_RE = re.compile(r"^F-[0-9]{3}$")
DELIVERABLE_ID_RE = re.compile(r"^D-[0-9]{3}$")
HOOK_CONFIG_CANDIDATES = (".agents/hooks.json", ".claude/settings.local.json", ".cursor/hooks.json", ".codex/hooks.json")
TEXT_EXTS = frozenset({".md", ".json", ".py", ".ts", ".tsx", ".js", ".yml", ".yaml", ".tsv", ".txt", ".sh", ".ps1", ".tmpl", ".mdc"})
def _is_subpath(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False
def _path_present(p: Path) -> bool:
    return p.exists() or p.is_symlink()
def _remove_safely(p: Path) -> None:
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.is_dir():
        shutil.rmtree(p)
def _dir_manifest(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in sorted(root.rglob("*")):
        if "__pycache__" in item.parts or item.suffix == ".pyc" or not item.is_file():
            continue
        raw = item.read_bytes()
        if item.suffix.lower() in TEXT_EXTS:
            raw = raw.replace(b"\r\n", b"\n")
        out[item.relative_to(root).as_posix()] = hashlib.sha256(raw).hexdigest()
    return out
def _copy_skill_dir(src: Path, dst: Path, mode: str, dry_run: bool) -> str:
    existed = _path_present(dst)
    if dry_run:
        return "would-overwrite" if existed else "would-install"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if existed:
        _remove_safely(dst)
    if mode == "symlink":
        os.symlink(src.resolve(), dst, target_is_directory=True)
    else:
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return "updated" if existed else "installed"
def _write_or_copy(*, dst: Path, force: bool, dry_run: bool, content: str | None = None, src: Path | None = None) -> str:
    existed = _path_present(dst)
    if existed and not force:
        return "skipped-exists"
    if dry_run:
        return "would-overwrite" if existed else "would-write"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if content is not None:
        dst.write_text(content, encoding="utf-8")
    elif src is not None:
        shutil.copy2(src, dst)
    return "overwritten" if existed else "written"
def load_manifest() -> dict[str, Any]:
    if not MANIFEST_PATH.is_file():
        raise FileNotFoundError(f"Missing harness manifest: {MANIFEST_PATH}")
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
def _resolve_agents(raw_agents: str | list[str], manifest: dict[str, Any]) -> list[str]:
    known, presets = manifest["agents"], manifest["presets"]
    raw_items = [raw_agents] if isinstance(raw_agents, str) else raw_agents
    tokens = [t.strip().lower() for chunk in raw_items for t in chunk.split(",") if t.strip()]
    resolved: list[str] = []
    for token in tokens:
        if token in presets:
            resolved.extend(m for m in presets[token] if m not in resolved)
        elif token in known:
            if token not in resolved:
                resolved.append(token)
        else:
            valid = ", ".join(sorted([*presets.keys(), *known.keys()]))
            raise ValueError(f"Unknown agent/preset {token!r}. Valid options: {valid}")
    if not resolved:
        raise ValueError("No valid agents specified in --agents.")
    return resolved
def _collect_skill_destinations(
    agents: list[str], scope: str, target_root: Path, home_dir: Path, manifest: dict[str, Any]
) -> list[tuple[Path, list[str], str]]:
    grouped: dict[tuple[str, Path], list[str]] = {}
    for sc in (["project", "global"] if scope == "both" else [scope]):
        for key in agents:
            entry = manifest["agents"][key]
            raw_g = entry["global_skills_dir"]
            dest = (
                (target_root / entry["project_skills_dir"]).resolve()
                if sc == "project"
                else ((home_dir / raw_g[2:]).resolve() if raw_g.startswith("~/") else Path(raw_g).expanduser().resolve())
            )
            grouped.setdefault((sc, dest), []).append(key)
    return [(dest, keys, sc) for (sc, dest), keys in grouped.items()]
def _check_canonical(manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for s in manifest["skills"]:
        md = SKILLS_SRC_DIR / s / "SKILL.md"
        if not SKILL_NAME_RE.match(s) or not md.is_file():
            errors.append(f"Missing/invalid canonical skill: {md}")
            continue
        txt = md.read_text(encoding="utf-8").replace("\r\n", "\n")
        if not txt.startswith("---\n") or f"name: {s}" not in txt or "description:" not in txt:
            errors.append(f"{md}: invalid YAML frontmatter")
    for rel in manifest.get("tools", []):
        if not (HARNESS_DIR / rel).is_file():
            errors.append(f"Missing canonical harness file: {HARNESS_DIR / rel}")
    for section in ("templates", "optional_templates", "testing_templates"):
        for tmpl in (manifest.get(section) or {}):
            if not (TEMPLATES_DIR / tmpl).is_file():
                errors.append(f"Missing canonical template ({section}): {TEMPLATES_DIR / tmpl}")
    schema_p, ex_p = TEMPLATES_DIR / "feature_list.schema.json", TEMPLATES_DIR / "feature_list.example.json"
    if not schema_p.is_file() or not ex_p.is_file():
        return [*errors, "Missing feature_list.schema.json or feature_list.example.json"]
    schema = json.loads(schema_p.read_text(encoding="utf-8"))
    example = json.loads(ex_p.read_text(encoding="utf-8"))
    errors.extend(f"example missing key: {k}" for k in schema.get("required", []) if k not in example)
    errors.extend(validate_feature_list_data(TEMPLATES_DIR, example, "feature_list.example.json"))
    item_req = schema.get("properties", {}).get("features", {}).get("items", {}).get("required", [])
    for feat in example.get("features") if isinstance(example.get("features"), list) else []:
        if isinstance(feat, dict):
            errors.extend(f"slice {feat.get('id')} missing {k}" for k in item_req if k not in feat)
    deliv_req = schema.get("properties", {}).get("deliverables", {}).get("items", {}).get("required", [])
    for d in example.get("deliverables") if isinstance(example.get("deliverables"), list) else []:
        if isinstance(d, dict):
            errors.extend(f"deliverable {d.get('id')} missing {k}" for k in deliv_req if k not in d)
    return errors
def _replace_tokens(obj: Any, token: str, repl: str) -> Any:
    if isinstance(obj, str):
        return obj.replace(token, repl)
    if isinstance(obj, list):
        return [_replace_tokens(x, token, repl) for x in obj]
    if isinstance(obj, dict):
        return {k: _replace_tokens(v, token, repl) for k, v in obj.items()}
    return obj
def _render_hook_config(src: Path, target_root: Path, agent_key: str, use_local_bundle: bool) -> str:
    data = json.loads(src.read_text(encoding="utf-8"))
    if use_local_bundle or (target_root / "harness" / "hooks" / "hook_engine.py").is_file():
        engine_arg = "../harness/hooks/hook_engine.py" if agent_key == "agy" else "harness/hooks/hook_engine.py"
    else:
        abs_eng = (HARNESS_DIR / "hooks" / "hook_engine.py").resolve().as_posix()
        engine_arg = f'"{abs_eng}"' if " " in abs_eng else abs_eng
    return json.dumps(_replace_tokens(data, "__HARNESS_HOOK_ENGINE__", engine_arg), indent=2) + "\n"
def _check_hooks_installed(target_root: Path, *, strict_hooks: bool) -> tuple[list[str], list[str]]:
    for rel in HOOK_CONFIG_CANDIDATES:
        cfg = target_root / rel
        if cfg.is_file() and "hook_engine.py" in cfg.read_text(encoding="utf-8", errors="replace"):
            return [], []
    msg = f"No active hook_engine.py wiring found in {target_root} ({', '.join(HOOK_CONFIG_CANDIDATES)})"
    return ([msg], []) if strict_hooks else ([], [msg])
def _verify_dest_dir(dest_dir: Path, skills: list[str], require_all: bool) -> list[str]:
    if not dest_dir.is_dir():
        return [f"Missing skills directory: {dest_dir}"] if require_all else []
    errs: list[str] = []
    for s in skills:
        src_d, dst_d = SKILLS_SRC_DIR / s, dest_dir / s
        if not dst_d.is_dir():
            errs.append(f"Missing skill `{s}` in {dest_dir}")
        elif _dir_manifest(src_d) != _dir_manifest(dst_d):
            errs.append(f"Drift detected in {dst_d} vs canonical {src_d}")
    return errs
def _resolve_check_dests(
    args: argparse.Namespace, manifest: dict[str, Any], target_root: Path, home_dir: Path
) -> tuple[list[tuple[Path, list[str], str]], bool, list[str]]:
    if args.canonical_only:
        return [], False, []
    if args.agents is not None:
        return _collect_skill_destinations(_resolve_agents(args.agents, manifest), args.scope, target_root, home_dir, manifest), True, []
    all_d = _collect_skill_destinations(list(manifest["agents"].keys()), args.scope, target_root, home_dir, manifest)
    found = [(d, k, sc) for d, k, sc in all_d if d.is_dir() and any(_path_present(d / s) for s in manifest["skills"])]
    errs = [] if found else [f"No installed sdlc-* skills detected in {target_root} (scope={args.scope})."]
    return found, False, errs
def cmd_check(args: argparse.Namespace, manifest: dict[str, Any], target_root: Path, home_dir: Path) -> int:
    errors = _check_canonical(manifest)
    warnings: list[str] = []
    amd = target_root / "AGENTS.md"
    if args.scope in ("project", "both") and amd.is_file():
        cnt = len(amd.read_text(encoding="utf-8").splitlines())
        (errors if cnt > 120 else warnings if cnt > 100 else []).append(f"{amd}: {cnt} lines")
    dests, require_all, dest_errs = _resolve_check_dests(args, manifest, target_root, home_dir)
    errors.extend(dest_errs)
    checked_dirs: list[dict[str, Any]] = []
    for dest_dir, agent_keys, sc in dests:
        dir_errs = _verify_dest_dir(dest_dir, manifest["skills"], require_all)
        errors.extend(dir_errs)
        checked_dirs.append({"scope": sc, "path": str(dest_dir), "agents": agent_keys, "status": "ok" if not dir_errs else "fail", "errors": dir_errs})
    if args.scope in ("project", "both") and not args.canonical_only:
        he, hw = _check_hooks_installed(target_root, strict_hooks=args.require_hooks)
        errors.extend(he)
        warnings.extend(hw)
    payload = {"mode": "check", "version": manifest["version"], "target": str(target_root), "status": "pass" if not errors else "fail", "checked_dirs": checked_dirs, "warnings": warnings, "errors": errors}
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"=== General SDLC Harness v{manifest['version']} :: check -> {'PASS' if not errors else 'FAIL'} ===")
        for e in errors:
            print(f"[FAIL] {e}")
    return 0 if not errors else 1
def _bundle_harness(target_root: Path, force: bool, dry_run: bool) -> dict[str, Any]:
    dst_h = (target_root / "harness").resolve()
    if dst_h == HARNESS_DIR.resolve():
        return {"path": str(dst_h), "status": "already-in-target"}
    if _path_present(dst_h) and not force:
        return {"path": str(dst_h), "status": "skipped-exists"}
    if dry_run:
        return {"path": str(dst_h), "status": "would-bundle"}
    if _path_present(dst_h):
        _remove_safely(dst_h)
    shutil.copytree(HARNESS_DIR, dst_h, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "eval"))
    return {"path": str(dst_h), "status": "bundled"}
def _install_project_files(
    args: argparse.Namespace, manifest: dict[str, Any], selected: list[str], target_root: Path, has_bundle: bool
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    shims, hooks, scaffold = [], [], []
    for key in selected:
        entry = manifest["agents"][key]
        if args.shims and entry.get("shim_adapter") and entry.get("shim_target"):
            dst = target_root / entry["shim_target"]
            shims.append({"agent": key, "path": str(dst), "status": _write_or_copy(dst=dst, force=args.force, dry_run=args.dry_run, src=HARNESS_DIR / entry["shim_adapter"])})
        if not args.no_hooks and entry.get("hook_adapter") and entry.get("hook_target"):
            dst = target_root / entry["hook_target"]
            rendered = _render_hook_config(HARNESS_DIR / entry["hook_adapter"], target_root, key, has_bundle)
            hooks.append({"agent": key, "path": str(dst), "status": _write_or_copy(dst=dst, force=args.force, dry_run=args.dry_run, content=rendered)})
    if args.scaffold or args.scaffold_all:
        mapping = {**manifest["templates"], **(manifest.get("optional_templates", {}) if args.scaffold_all else {})}
        for tmpl, rel in mapping.items():
            dst = target_root / rel
            scaffold.append({"template": tmpl, "path": str(dst), "status": _write_or_copy(dst=dst, force=args.force, dry_run=args.dry_run, src=TEMPLATES_DIR / tmpl)})
    return shims, hooks, scaffold
def cmd_install(args: argparse.Namespace, manifest: dict[str, Any], target_root: Path, home_dir: Path) -> int:
    in_project = args.scope in ("project", "both")
    if in_project and _is_subpath(target_root, HARNESS_DIR):
        raise ValueError(f"Refusing to install inside canonical harness directory: {target_root}")
    pre_errors = _check_canonical(manifest)
    if pre_errors:
        for e in pre_errors:
            print(f"[FAIL] {e}", file=sys.stderr)
        return 1
    selected = _resolve_agents(args.agents or "core", manifest)
    dests = _collect_skill_destinations(selected, args.scope, target_root, home_dir, manifest)
    bundle_info = _bundle_harness(target_root, args.force, args.dry_run) if (in_project and args.bundle) else None
    skill_records = [
        {"scope": sc, "skill": s, "path": str(dest_dir / s), "agents": keys, "status": _copy_skill_dir(SKILLS_SRC_DIR / s, dest_dir / s, args.mode, args.dry_run)}
        for dest_dir, keys, sc in dests
        for s in manifest["skills"]
    ]
    shims, hooks, scaffold = _install_project_files(args, manifest, selected, target_root, bool(bundle_info)) if in_project else ([], [], [])
    report = {"mode": "install", "version": manifest["version"], "target": str(target_root), "scope": args.scope, "agents": selected, "dry_run": args.dry_run, "bundle": bundle_info, "skills": skill_records, "shims": shims, "hooks": hooks, "scaffold": scaffold}
    print(json.dumps(report, indent=2) if args.json else f"=== SDLC Harness v{manifest['version']} :: synced {len(skill_records)} skills, {len(hooks)} hook files ===")
    return 0
def cmd_uninstall(args: argparse.Namespace, manifest: dict[str, Any], target_root: Path, home_dir: Path) -> int:
    dests = _collect_skill_destinations(_resolve_agents(args.agents or "core", manifest), args.scope, target_root, home_dir, manifest)
    actions = []
    for dest_dir, keys, sc in dests:
        for s in manifest["skills"]:
            dst = dest_dir / s
            if _path_present(dst):
                if not args.dry_run:
                    _remove_safely(dst)
                actions.append({"scope": sc, "path": str(dst), "agents": keys, "status": "would-remove" if args.dry_run else "removed"})
    print(json.dumps({"mode": "uninstall", "actions": actions}, indent=2) if args.json else f"Removed {len(actions)} skill folder(s).")
    return 0
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Install/verify General SDLC Agent Harness v4.0.")
    p.add_argument("--target", type=Path, default=None)
    p.add_argument("--agents", nargs="+", default=None)
    p.add_argument("--scope", choices=("project", "global", "both"), default="project")
    p.add_argument("--mode", choices=("copy", "symlink"), default="copy")
    p.add_argument("--bundle", action="store_true")
    p.add_argument("--shims", action="store_true")
    p.add_argument("--hooks", action="store_true", default=True)
    p.add_argument("--no-hooks", action="store_true")
    p.add_argument("--require-hooks", action="store_true")
    p.add_argument("--scaffold", action="store_true")
    p.add_argument("--scaffold-all", action="store_true")
    p.add_argument("--check", action="store_true")
    p.add_argument("--canonical-only", action="store_true")
    p.add_argument("--uninstall", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--home-dir", type=Path, default=None)
    p.add_argument("--list-agents", action="store_true")
    p.add_argument("--json", action="store_true")
    return p
def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        manifest = load_manifest()
        if args.list_agents:
            print(json.dumps({"presets": manifest["presets"], "agents": manifest["agents"]}, indent=2))
            return 0
        cwd = Path.cwd().resolve()
        target = args.target.expanduser().resolve() if args.target else (HARNESS_DIR.parent if _is_subpath(cwd, HARNESS_DIR) else cwd)
        home = args.home_dir.expanduser().resolve() if args.home_dir else Path.home().resolve()
        if args.check:
            return cmd_check(args, manifest, target, home)
        if args.uninstall:
            return cmd_uninstall(args, manifest, target, home)
        return cmd_install(args, manifest, target, home)
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
if __name__ == "__main__":
    sys.exit(main())
