#!/usr/bin/env python3
"""Windows-Native Zero-Fork Critical-Path Mutation Runner (Python 3.9+ stdlib-only).

Unlike POSIX-only mutation tools (`mutmut` relies on `os.fork()`), this runner copies
`src_dir` into an isolated temporary directory, verifies the unmutated test baseline passes
(including when `test_target` is omitted), validates Python syntax via `ast.parse` before
running tests, injects targeted mutants via `PYTHONPATH`, and counts ONLY exit code `1`
(genuine test assertion failure) as `[KILLED]`. Your real workspace files are NEVER modified.

Usage:
    python -B scripts/mutation_check.py --init-example > mutants.json
    python -B scripts/mutation_check.py --config mutants.json --root .
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

EXAMPLE_CONFIG: dict[str, Any] = {
    "src_dir": "src",
    "test_cmd": ["pytest", "-x", "-q", "--no-header", "--tb=no"],
    "timeout_seconds": 90,
    "mutants": [
        {
            "id": "M01-auth-active-guard",
            "file": "my_pkg/auth.py",
            "target": "if not user.is_active:",
            "replacement": "if False and not user.is_active:",
            "test_target": "tests/test_auth.py",
            "description": "Disabling inactive-user check must fail auth tests",
        }
    ],
}


def _safe_rel_path(base_dir: Path, rel_file: str) -> Path | None:
    rel = Path(rel_file)
    if rel.is_absolute() or ".." in rel.parts:
        return None
    resolved = (base_dir / rel).resolve()
    try:
        resolved.relative_to(base_dir.resolve())
    except ValueError:
        return None
    return resolved


def _run_test_cmd(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout_s: int,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-m", *cmd],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )


def _check_baselines(
    mutants: list[dict[str, Any]],
    test_cmd: list[str],
    root: Path,
    env: dict[str, str],
    timeout_s: int,
) -> list[str]:
    errors: list[str] = []
    # Include "" when any mutant omits test_target so baseline is NEVER skipped.
    targets = sorted({str(m.get("test_target") or "").strip() for m in mutants})
    for target in targets:
        cmd = [*test_cmd, target] if target else list(test_cmd)
        label = target or "<default test_cmd>"
        try:
            res = _run_test_cmd(cmd, cwd=root, env=env, timeout_s=timeout_s)
        except subprocess.TimeoutExpired:
            errors.append(f"Baseline timed out for '{label}' after {timeout_s}s")
            continue
        if res.returncode != 0:
            snippet = (res.stdout or res.stderr or "").strip()[:300]
            errors.append(f"Baseline failed for '{label}' (rc={res.returncode}): {snippet}")
    return errors


def _validate_python_syntax(fpath: Path, source: str, rel_file: str) -> str | None:
    if fpath.suffix.lower() != ".py":
        return None
    try:
        ast.parse(source, filename=rel_file)
    except SyntaxError as exc:
        return f"invalid Python syntax in mutant ({exc.msg} at line {exc.lineno})"
    return None


def _execute_mutated_tests(
    cmd: list[str],
    *,
    mid: str,
    desc: str,
    root: Path,
    env: dict[str, str],
    timeout_s: int,
) -> dict[str, Any]:
    try:
        res = _run_test_cmd(cmd, cwd=root, env=env, timeout_s=timeout_s)
    except subprocess.TimeoutExpired:
        return {"id": mid, "status": "errored", "reason": f"timed out after {timeout_s}s"}
    if res.returncode == 1:
        return {"id": mid, "status": "killed", "description": desc}
    if res.returncode == 0:
        return {"id": mid, "status": "survived", "description": desc}
    return {"id": mid, "status": "errored", "rc": res.returncode, "description": desc}


def _evaluate_mutant(
    mutant: dict[str, Any],
    mut_src: Path,
    test_cmd: list[str],
    root: Path,
    env: dict[str, str],
    timeout_s: int,
) -> dict[str, Any]:
    mid = str(mutant.get("id") or "<unnamed>")
    rel_file = str(mutant.get("file") or "")
    target = str(mutant.get("target") or "")
    replacement = str(mutant.get("replacement") or "")
    test_target = str(mutant.get("test_target") or "").strip()
    desc = str(mutant.get("description") or "")

    fpath = _safe_rel_path(mut_src, rel_file)
    if fpath is None or not fpath.is_file():
        return {"id": mid, "status": "skipped", "reason": f"file not found or unsafe: {rel_file}"}
    original = fpath.read_text(encoding="utf-8")
    if not target or target not in original:
        return {"id": mid, "status": "skipped", "reason": f"target snippet not found in {rel_file}"}

    mutated = original.replace(target, replacement, 1)
    syntax_err = _validate_python_syntax(fpath, mutated, rel_file)
    if syntax_err is not None:
        return {"id": mid, "status": "errored", "reason": syntax_err}

    fpath.write_text(mutated, encoding="utf-8")
    try:
        cmd = [*test_cmd, test_target] if test_target else list(test_cmd)
        return _execute_mutated_tests(
            cmd, mid=mid, desc=desc, root=root, env=env, timeout_s=timeout_s
        )
    finally:
        fpath.write_text(original, encoding="utf-8")


def _summarize_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {
        k: sum(1 for r in results if r["status"] == k)
        for k in ("killed", "survived", "skipped", "errored")
    }
    evaluated = counts["killed"] + counts["survived"]
    score = round(100.0 * counts["killed"] / evaluated, 1) if evaluated else 0.0
    ok = (
        counts["killed"] > 0
        and counts["survived"] == 0
        and counts["skipped"] == 0
        and counts["errored"] == 0
    )
    return {"status": "pass" if ok else "fail", "score_pct": score, **counts, "results": results}


def run_mutation_config(root: Path, config: dict[str, Any]) -> dict[str, Any]:
    src_dir = (root / str(config.get("src_dir") or "src")).resolve()
    test_cmd = [str(x) for x in (config.get("test_cmd") or EXAMPLE_CONFIG["test_cmd"])]
    timeout_s = int(config.get("timeout_seconds") or 90)
    mutants = list(config.get("mutants") or [])
    if not src_dir.is_dir():
        return {"status": "error", "error": f"src_dir not found: {src_dir}", "results": []}
    if not mutants:
        return {"status": "error", "error": "No mutants defined in config", "results": []}

    with tempfile.TemporaryDirectory(prefix="harness_mutants_") as tmp:
        mut_src = Path(tmp) / "src"
        shutil.copytree(
            src_dir,
            mut_src,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
        )
        env = os.environ.copy()
        env["PYTHONPATH"] = str(mut_src) + os.pathsep + env.get("PYTHONPATH", "")
        baseline_errs = _check_baselines(mutants, test_cmd, root, env, timeout_s)
        if baseline_errs:
            return {"status": "baseline_fail", "errors": baseline_errs, "results": []}
        results = [_evaluate_mutant(m, mut_src, test_cmd, root, env, timeout_s) for m in mutants]
    return _summarize_results(results)


def _print_human_report(report: dict[str, Any]) -> None:
    if report["status"] in {"error", "baseline_fail"}:
        print(f"[FAIL] {report.get('error') or report.get('errors')}", file=sys.stderr)
        return
    for r in report["results"]:
        tag = r["status"].upper().ljust(8)
        detail = r.get("description") or r.get("reason") or f"rc={r.get('rc')}"
        print(f"[{tag}] {r['id']} — {detail}")
    print(
        f"\nMutation Score: {report['killed']}/{report['killed'] + report['survived']} "
        f"({report['score_pct']}%) | survived={report['survived']} "
        f"| skipped={report['skipped']} | errored={report['errored']}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zero-fork critical-path mutation check.")
    parser.add_argument("--config", type=Path, default=Path("mutants.json"), help="Mutants JSON")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Project root directory")
    parser.add_argument("--init-example", action="store_true", help="Print starter JSON config")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    args = parser.parse_args(argv)

    if args.init_example:
        print(json.dumps(EXAMPLE_CONFIG, indent=2))
        return 0
    if not args.config.is_file():
        print(f"[FAIL] Config not found: {args.config} (use --init-example)", file=sys.stderr)
        return 1

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    report = run_mutation_config(args.root.resolve(), cfg)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_human_report(report)
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
