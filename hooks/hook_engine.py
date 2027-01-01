#!/usr/bin/env python3
"""Cross-Agent Deterministic Lifecycle Hook Engine v4.0 (Python 3.9+ stdlib-only)."""

from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
from diff_guard import check_feature_list  # noqa: E402
from safety_rules import SHELL_TOK_RE, is_local_or_mock_url, is_sensitive_path, match_dangerous_command, normalize_target_url  # noqa: E402

MAX_IDENTICAL_FAIL_REPEATS = 2
STOP_UNVERIFIED_EDITS_LIMIT = 2
SILENT_DRIFT_MILESTONES = (8, 16)
STEP_BUDGET_MILESTONES = (40, 60)
ASK_USER_TOOLS = frozenset({"ask_question", "askuserquestion", "ask_user", "request_user_input"})
EDIT_TOOL_NAMES = frozenset({"edit_file", "write_file", "write_to_file", "replace_file_content", "multi_replace_file_content", "edit", "write", "strreplace", "apply_patch"})
CODE_OR_UI_EXTS = frozenset({".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".css", ".scss", ".html", ".go", ".rs", ".java", ".kt", ".swift", ".dart", ".cs", ".rb", ".php", ".sh", ".ps1", ".sql"})
PHASE_GATE_SOURCE_DIRS = frozenset({"src", "app", "admin", "frontend", "backend", "packages", "lib", "web", "ui", "components", "pages"})
PHASE_GATE_EXEMPT_TOP = frozenset({"docs", "openspec", "harness", "tests", "test", ".agents", ".claude", ".cursor", ".github", ".windsurf"})
APPLY_PATCH_PATH_RE = re.compile(r"^\*\*\*\s+(?:Add|Update|Delete)\s+File:\s*(.+)$|^\*\*\*\s+Move\s+to:\s*(.+)$", re.M)
TEST_CMD_RE = re.compile(
    r"\b(?:pytest|vitest|jest|unittest|cargo\s+test|go\s+test|make\s+(?:check|test|lint|typecheck|contractcheck)|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:test|build|lint|typecheck)|"
    r"expo\s+lint|tsc\s+--noEmit|flutter\s+(?:test|analyze)|ruff\s+check|oxlint|biome\s+check|ast-grep\s+scan|impeccable\s+detect|check_gate\.py|diff_guard\.py|verify_\w+\.py|playwright\s+test|maestro\s+test|agent-device\s+test)\b",
    re.I,
)
VALID_GATE_SCRIPT_RE = re.compile(r"^(?:(?:.+/)?(?:[a-z0-9._-]+-)?harness/)?tools/check_gate\.py$", re.I)
DIRECT_CHAIN_RE = re.compile(r"[;&|\n\r`]|\$\(|(?:^|\s)#")
EXIT_HEADER_RE = re.compile(r"(?:^|\n)\s*(?:(?:Command|Process)\s+exited\s+with\s+code|Exit\s+code:)\s+(-?\d+)\b", re.I)
CANARY_SKIP_FLAGS = frozenset({"-h", "--help", "--version", "-V", "--fast"})
GATE_BOOL_FLAGS = frozenset({"--changed-only", "--strict-ui", "--strict-complexity", "--require-all-verified", "--require-storyboard", "--check-diff-integrity", "--strict-stale-paths", "--strict-all", "--json"})
UV_RUN_ARG_OPTS = frozenset({"--directory", "--project", "--python", "-p", "--with", "--env-file", "--index", "--config-file"})
PY_EXEC_RE = re.compile(r"^(?:python[0-9.]*|py)(?:\.exe)?$", re.I)
SPEC_FILE_RE = re.compile(r"(?:^|[_\-.])(spec|plan|prd|design)\.md$", re.I)
OPENSPEC_PROMOTE_RE = re.compile(r"(?:^|[;&|()\s])openspec(?:\.cmd|\.exe)?\s+(?:sync|archive)\b", re.I)
PLAIN_HANDOFF_REMINDER = (
    "[Proportional 3-Block Plain Handoff Active (<400 words)] Layer 1 (top of reply, plain user language, ZERO code/CLI jargon): "
    "(1) Summary & Live URL (<=3 lines), (2) Evidence (`S`: 5-line receipt only; `M`/`L` UI: native slide walkthrough artifact / Before-After shots from Playwright, NEVER raw `docs/*.html`), "
    "(3) Merge Danger (One-Way vs Two-Way Door + Blast Radius + honest limits). Layer 2: tuck commands/logs/receipts inside `<details>`."
)

def _user_tag() -> str:
    try:
        raw = getpass.getuser()
    except Exception:  # noqa: BLE001
        raw = os.environ.get("USERNAME") or os.environ.get("USER") or "user"
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", raw)[:24] or "user"

def _read_stdin_json() -> dict[str, Any]:
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}

def _resolve_cwd(payload: dict[str, Any]) -> Path:
    raw = payload.get("cwd") or ""
    if isinstance(raw, str) and raw.strip() and Path(raw).expanduser().is_dir():
        return Path(raw).expanduser().resolve()
    for list_key in ("workspacePaths", "workspace_roots"):
        ws = payload.get(list_key)
        if isinstance(ws, list) and ws and isinstance(ws[0], str) and Path(ws[0]).expanduser().is_dir():
            return Path(ws[0]).expanduser().resolve()
    return Path.cwd().resolve()

def _extract_tool_info(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    tc = payload.get("toolCall") or payload.get("tool_call")
    if isinstance(tc, dict):
        name = str(tc.get("name") or tc.get("toolName") or "")
        raw_args = tc.get("args") if tc.get("args") is not None else tc.get("input")
    else:
        name = str(payload.get("tool_name") or payload.get("toolName") or "")
        raw_args = payload.get("tool_input") if payload.get("tool_input") is not None else payload.get("toolInput")
    if isinstance(raw_args, dict):
        return name, raw_args
    return (name, {"input": raw_args}) if (isinstance(raw_args, str) and name.lower() == "apply_patch") else (name, {})

def _extract_command(args: dict[str, Any]) -> str:
    for key in ("CommandLine", "command", "cmd", "script"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""

def _extract_file_paths(tool_name: str, args: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    for key in ("Path", "AbsolutePath", "TargetFile", "SearchPath", "file_path", "path", "target_file"):
        val = args.get(key)
        if isinstance(val, str) and val.strip() and val.strip() not in paths:
            paths.append(val.strip())
    if tool_name.lower() == "apply_patch" and isinstance(args.get("input") or args.get("patch"), str):
        for m in APPLY_PATCH_PATH_RE.finditer(str(args.get("input") or args.get("patch"))):
            p = (m.group(1) or m.group(2) or "").strip()
            if p and p not in paths:
                paths.append(p)
    return paths

def _extract_session_id(payload: dict[str, Any]) -> str:
    return str(payload.get("conversationId") or payload.get("session_id") or payload.get("conversation_id") or "default")

def _state_file_path(cwd: Path, session_id: str) -> Path:
    norm = str(cwd.resolve()).lower() if os.name == "nt" else str(cwd.resolve())
    cwd_hash = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]
    safe_sid = re.sub(r"[^a-zA-Z0-9._-]+", "_", session_id or "default")[:48]
    return Path(tempfile.gettempdir()) / f"sdlc_harness_v4_{_user_tag()}" / f"{cwd_hash}_{safe_sid}.json"

def _load_state(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"recent_failures": [], "pending_feedback": [], "edits_since_test": 0, "step_count": 0}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"recent_failures": [], "pending_feedback": []}
    except (OSError, json.JSONDecodeError):
        return {"recent_failures": [], "pending_feedback": []}

def _save_state(path: Path, state: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass

def _cmd_signature(cmd: str) -> str:
    return hashlib.sha256(" ".join(cmd.split()).encode("utf-8")).hexdigest()[:16]

def _consecutive_tail_count(items: list[str], sig: str) -> int:
    count = 0
    for item in reversed(items):
        if item != sig:
            break
        count += 1
    return count

def _deny_response(runtime: str, reason: str) -> dict[str, Any]:
    if runtime == "antigravity":
        return {"decision": "deny", "reason": reason}
    if runtime == "cursor":
        return {"permission": "deny", "user_message": reason, "agent_message": reason}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}

def _allow_response(runtime: str, default_decision: str = "allow") -> dict[str, Any]:
    if runtime == "antigravity":
        return {"decision": default_decision}
    if runtime == "cursor":
        return {"permission": default_decision}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask"}} if default_decision == "ask" else {}

def _dir_has_spec(base: Path) -> bool:
    if any((base / rel).exists() for rel in ("SPEC.md", "plan.md", "openspec")):
        return True
    docs = base / "docs"
    return docs.is_dir() and any(p.is_file() and bool(SPEC_FILE_RE.search(p.name)) for p in docs.iterdir())

def _phase_gate_block_reason(cwd: Path, tool_name: str, fpath: str, enabled: bool) -> str | None:
    if not enabled or os.environ.get("GATE_BYPASS") == "1" or not fpath or tool_name.lower() not in EDIT_TOOL_NAMES:
        return None
    target = Path(fpath)
    resolved = (target if target.is_absolute() else (cwd / target)).resolve()
    try:
        rel_parts = resolved.relative_to(cwd.resolve()).parts
    except ValueError:
        return None
    if not rel_parts or rel_parts[0].lower() in PHASE_GATE_EXEMPT_TOP or not any(part.lower() in PHASE_GATE_SOURCE_DIRS for part in rel_parts[:-1]):
        return None
    sub = cwd / rel_parts[0] if len(rel_parts) >= 2 and (cwd / rel_parts[0]).is_dir() else None
    if _dir_has_spec(cwd) or (sub is not None and sub != cwd and _dir_has_spec(sub)):
        return None
    return "Phase Gate blocked source edit before Spec Freeze: create `docs/<feature>_SPEC.md` first, or set `GATE_BYPASS=1` for surgical S fixes."

def _has_unverified_debt(state: dict[str, Any]) -> bool:
    return int(state.get("edits_since_test", 0)) > 0 or bool(state.get("last_verify_failed"))

def _canonical_truth_target(cwd: Path, fpath: str) -> str | None:
    if not fpath:
        return None
    resolved = (Path(fpath) if Path(fpath).is_absolute() else (cwd / fpath)).resolve()
    try:
        parts = resolved.relative_to(cwd.resolve()).parts
    except ValueError:
        return None
    low_parts = tuple(p.lower() for p in parts)
    if not low_parts or "templates" in low_parts:
        return None
    rel = "/".join(low_parts)
    if rel.startswith("openspec/specs/") or "/openspec/specs/" in f"/{rel}":
        return "openspec/specs/"
    for suffix, label in (("ops_receipts.md", "OPS_RECEIPTS.md"), ("handoff.md", "HANDOFF.md"), ("agents.md", "AGENTS.md"), ("claude.md", "CLAUDE.md")):
        if low_parts[-1] == suffix and (len(low_parts) == 1 or low_parts[-2] == "docs" or suffix in {"agents.md", "claude.md"}):
            return label
    return None

def _proof_before_promote_reason(cwd: Path, state: dict[str, Any], tool_name: str, cmd: str, fpaths: list[str]) -> str | None:
    if os.environ.get("GATE_BYPASS") == "1" or not _has_unverified_debt(state):
        return None
    if cmd and OPENSPEC_PROMOTE_RE.search(cmd):
        return "Proof-Before-Promote blocked `openspec sync/archive`: unverified code edits or failed verification in session. Run passing tests / `check_gate.py` (exit 0) first."
    if tool_name.lower() in EDIT_TOOL_NAMES:
        for fp in fpaths:
            if target := _canonical_truth_target(cwd, fp):
                return f"Proof-Before-Promote blocked canonical memory write ({target}): unverified code edits or failed test in session. Draft in `openspec/changes/<slug>/` and pass verification (exit 0) before recording truth."
    return None

def handle_pre_tool(
    runtime: str, payload: dict[str, Any], default_cmd_decision: str = "allow", *, phase_gate: bool = False, unattended: bool = False,
) -> dict[str, Any]:
    tool_name, args = _extract_tool_info(payload)
    cwd, sid = _resolve_cwd(payload), _extract_session_id(payload)
    if tool_name.lower() in ASK_USER_TOOLS and (unattended or os.environ.get("HARNESS_UNATTENDED") == "1"):
        return _deny_response(runtime, "Blocked in unattended mode (HARNESS_UNATTENDED=1): NEVER stall waiting on user input. Apply house ADR / 98-2 defaults and log `Ruling:` in `docs/DECISIONS_NEEDED.md`.")
    cmd, fpaths = _extract_command(args), _extract_file_paths(tool_name, args)
    state = _load_state(_state_file_path(cwd, sid))
    if pbp_reason := _proof_before_promote_reason(cwd, state, tool_name, cmd, fpaths):
        return _deny_response(runtime, pbp_reason)
    if cmd:
        if blocked_label := match_dangerous_command(cmd):
            return _deny_response(runtime, f"Blocked by SDLC Harness safety hook ({blocked_label}).")
        streak = _consecutive_tail_count(list(state.get("recent_failures", [])), _cmd_signature(cmd))
        if streak >= MAX_IDENTICAL_FAIL_REPEATS:
            return _deny_response(runtime, f"Circuit breaker triggered: this exact command failed {streak} times in a row with no code edit in between. Edit code to fix root cause.")
        return _allow_response(runtime, default_cmd_decision)
    pg_enabled = phase_gate or os.environ.get("HARNESS_PHASE_GATE") == "1"
    for fpath in fpaths:
        if is_sensitive_path(fpath):
            return _deny_response(runtime, f"Blocked by Tier-0 secret policy: refusing access to {fpath}")
        if pg_reason := _phase_gate_block_reason(cwd, tool_name, fpath, pg_enabled):
            return _deny_response(runtime, pg_reason)
    return _allow_response(runtime, "allow")

def _collect_response_texts(obj: Any) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, list):
        return [s for x in obj for s in _collect_response_texts(x)]
    if isinstance(obj, dict):
        return [s for k in ("output", "stdout", "stderr", "result", "text", "content", "response") if k in obj for s in _collect_response_texts(obj[k])]
    return []

def _detect_tool_status(payload: dict[str, Any], force_failed: bool) -> tuple[bool, bool]:
    if force_failed or bool(payload.get("error")) or bool(payload.get("is_error")) or str(payload.get("status") or "").lower() in {"error", "failed"}:
        return True, False
    texts: list[str] = []
    for key in ("tool_response", "toolResponse", "tool_result", "toolResult", "result", "output", "toolCall", "tool_call"):
        res = payload.get(key)
        if isinstance(res, dict):
            if res.get("is_error") or res.get("error") or str(res.get("status") or "").lower() in {"error", "failed"}:
                return True, False
            if any(isinstance(res.get(ck), int) and res.get(ck) != 0 for ck in ("exit_code", "exitCode")):
                return True, False
        texts.extend(_collect_response_texts(res))
    joined = "\n".join(t for t in texts if t.strip())
    head = joined.split("Command output:", 1)[0][:1000]
    if "Tool is running as a background task" in head:
        return False, True
    m_exit = EXIT_HEADER_RE.search(head)
    return (int(m_exit.group(1)) != 0 if m_exit else False), False

def _emit_post_feedback(runtime: str, sfile: Path, state: dict[str, Any], notes: list[str], *, force_failed: bool = False) -> dict[str, Any]:
    if not notes:
        _save_state(sfile, state)
        return {}
    if runtime == "antigravity":
        merged = list(state.get("pending_feedback", []))
        merged.extend(n for n in notes if n not in merged)
        state["pending_feedback"] = merged[-5:]
        _save_state(sfile, state)
        return {}
    _save_state(sfile, state)
    joined = " | ".join(notes)
    return {"additional_context": joined} if runtime == "cursor" else {"hookSpecificOutput": {"hookEventName": ("PostToolUseFailure" if force_failed else "PostToolUse"), "additionalContext": joined}}

def _skip_py_launcher(toks: list[str]) -> int:
    idx = 0
    while idx < len(toks) and "=" in toks[idx] and not toks[idx].startswith("-"):
        idx += 1
    if idx + 1 < len(toks) and Path(toks[idx]).stem.lower() == "uv" and toks[idx + 1] == "run":
        idx += 2
        while idx < len(toks) and toks[idx].startswith("-"):
            idx += 2 if toks[idx] in UV_RUN_ARG_OPTS else 1
    if idx < len(toks) and PY_EXEC_RE.match(Path(toks[idx]).name):
        idx += 1
        while idx < len(toks) and toks[idx] in {"-B", "-u", "-O", "-E", "-s", "-S"}:
            idx += 1
    return idx

def _unquote(tok: str) -> str:
    return tok[1:-1] if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'" else tok

def _extract_gate_canary_and_root(rest: list[str]) -> tuple[str, str]:
    raw_url = raw_root = ""
    i = 0
    while i < len(rest):
        t = rest[i]
        if t in GATE_BOOL_FLAGS or t.startswith("--url="):
            i += 1
        elif t.startswith("--canary-url="):
            raw_url, i = _unquote(t.split("=", 1)[1]), i + 1
        elif t == "--canary-url" and i + 1 < len(rest) and not rest[i + 1].startswith("#"):
            raw_url, i = _unquote(rest[i + 1]), i + 2
        elif t.startswith("--root="):
            raw_root, i = _unquote(t.split("=", 1)[1]), i + 1
        elif t == "--root" and i + 1 < len(rest):
            raw_root, i = _unquote(rest[i + 1]), i + 2
        elif t == "--url" and i + 1 < len(rest):
            i += 2
        else:
            return "", ""
    return raw_url, raw_root

def _record_canary_if_verified(cmd: str, failed: bool, state: dict[str, Any], cwd: Path) -> None:
    if failed or "check_gate.py" not in cmd or DIRECT_CHAIN_RE.search(cmd):
        return
    toks = [_unquote(t) for t in SHELL_TOK_RE.findall(cmd) if t.strip()]
    if any(t in CANARY_SKIP_FLAGS for t in toks):
        return
    idx = _skip_py_launcher(toks)
    script = toks[idx].replace("\\", "/").lower() if idx < len(toks) else ""
    if not VALID_GATE_SCRIPT_RE.match(script):
        return
    raw_url, raw_root = _extract_gate_canary_and_root(toks[idx + 1 :])
    if raw_root and raw_root != ".":
        cand = (Path(raw_root).expanduser() if Path(raw_root).is_absolute() else (cwd / raw_root)).resolve()
        if cand != cwd.resolve() or not cand.is_dir():
            return
    if raw_url and not is_local_or_mock_url(raw_url):
        norm = normalize_target_url(raw_url)
        verified = list(state.get("canary_verified_urls") or [])
        if norm and norm not in verified:
            state["canary_verified_urls"] = (verified + [norm])[-10:]

def handle_post_tool(runtime: str, payload: dict[str, Any], *, force_failed: bool = False) -> dict[str, Any]:
    cwd, sid = _resolve_cwd(payload), _extract_session_id(payload)
    sfile = _state_file_path(cwd, sid)
    state = _load_state(sfile)
    tool_name, args = _extract_tool_info(payload)
    cmd, fpaths = _extract_command(args), _extract_file_paths(tool_name, args)
    is_edit = tool_name.lower() in EDIT_TOOL_NAMES
    if not cmd and not is_edit:
        return {}
    failed, in_flight = _detect_tool_status(payload, force_failed)
    if cmd and in_flight:
        state["step_count"] = int(state.get("step_count", 0)) + 1
        return _emit_post_feedback(runtime, sfile, state, [], force_failed=False)
    notes: list[str] = []
    is_code_edit = is_edit and ((not fpaths) or any(Path(fp).suffix.lower() in CODE_OR_UI_EXTS for fp in fpaths))
    if is_code_edit and state.get("recent_failures"):
        state["recent_failures"] = []
    if cmd:
        state["recent_failures"] = (list(state.get("recent_failures", [])) + [_cmd_signature(cmd)])[-10:] if failed else []
        if TEST_CMD_RE.search(cmd):
            state["last_verify_failed"] = bool(failed)
        _record_canary_if_verified(cmd, failed, state, cwd)
    if is_edit:
        state["needs_handoff_reminder"] = True
    steps = int(state.get("step_count", 0)) + 1
    state["step_count"] = steps
    if steps in STEP_BUDGET_MILESTONES:
        has_mem = any((cwd / rel).exists() for rel in ("openspec", "docs/HANDOFF.md"))
        ckpt = "checkpoint active openspec tasks.md & overwrite docs/HANDOFF.md (<=35 lines), then " if has_mem else ""
        notes.append(f"Context budget milestone ({steps} tool steps): {ckpt}consider delegating the next slice to a fresh subagent.")
    if bool(cmd and TEST_CMD_RE.search(cmd) and not failed):
        state["edits_since_test"] = 0
        state["last_verify_failed"] = False
        if runtime == "antigravity" and state.get("needs_handoff_reminder"):
            state["needs_handoff_reminder"] = False
            notes.append(PLAIN_HANDOFF_REMINDER)
    elif is_code_edit:
        state["canary_verified_urls"] = []
        drift = int(state.get("edits_since_test", 0)) + 1
        state["edits_since_test"] = drift
        if drift in SILENT_DRIFT_MILESTONES:
            notes.append(f"Silent-Drift Nudge ({drift} code edits without verification): run targeted tests or `python -B harness/tools/check_gate.py --root .` now.")
    return _emit_post_feedback(runtime, sfile, state, notes, force_failed=force_failed)

def _memory_grounding_hint(cwd: Path) -> str:
    found = [rel for rel in ("openspec", "docs/HANDOFF.md", "docs/OPS_RECEIPTS.md") if (cwd / rel).exists()]
    return (
        f" [Anti-Amnesia State ({', '.join(found)})] Re-ground from active OpenSpec/HANDOFF/OPS_RECEIPTS first, and ALWAYS re-verify live git/DB/process state before trusting cached notes (Stale-Memory Guard)."
        if found
        else ""
    )

def handle_session_start(runtime: str, payload: dict[str, Any]) -> dict[str, Any]:
    if runtime != "antigravity":
        return {}
    msg = (
        "[SDLC Harness v4.0 (Zero-NIH) Active] (1) Research social pulse (`last30days`/`agent-reach`) + GitHub top repos & reuse OSS/`shadcn`/`@base-ui` BEFORE custom code; "
        "(2) Derive plain User-Story AC + verbatim `deliverables` + `Out of Scope`; (3) Start live preview daemon (`IsDaemon=true`) + screenshot at ~20%; "
        "(4) Verify via real OSS CLIs (`check_gate.py`: `openspec`, `ruff`, `ast-grep`, `impeccable detect <url>`, `--canary-url <prod>`, Playwright)."
        + _memory_grounding_hint(_resolve_cwd(payload))
        + " "
        + PLAIN_HANDOFF_REMINDER
    )
    return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}

def handle_user_prompt(runtime: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": PLAIN_HANDOFF_REMINDER}} if runtime == "claude" else {}

def handle_pre_invocation(runtime: str, payload: dict[str, Any]) -> dict[str, Any]:
    if runtime != "antigravity":
        return {}
    sfile = _state_file_path(_resolve_cwd(payload), _extract_session_id(payload))
    if not sfile.is_file():
        return {}
    state = _load_state(sfile)
    pending = state.get("pending_feedback") or []
    if not pending:
        return {}
    state["pending_feedback"] = []
    _save_state(sfile, state)
    return {"injectSteps": [{"systemMessage": {"systemMessage": "[SDLC Harness v4.0] " + " | ".join(pending)}}]}

def _stop_already_active(runtime: str, payload: dict[str, Any]) -> bool:
    if payload.get("continuationActive") or payload.get("stop_hook_active") or payload.get("fullyIdle") is False:
        return True
    if runtime == "cursor":
        lc = payload.get("loop_count", 0)
        if (isinstance(lc, int) and lc >= 1) or str(payload.get("status") or "").lower() in {"aborted", "error"}:
            return True
    tr = str(payload.get("terminationReason") or "")
    return bool(tr and tr != "NO_TOOL_CALL")

def handle_stop(runtime: str, payload: dict[str, Any]) -> dict[str, Any]:
    if _stop_already_active(runtime, payload):
        return {}
    cwd, sid = _resolve_cwd(payload), _extract_session_id(payload)
    state = _load_state(_state_file_path(cwd, sid))
    issues: list[str] = []
    agents_md = cwd / "AGENTS.md"
    if agents_md.is_file() and len(agents_md.read_text(encoding="utf-8").splitlines()) > 120:
        issues.append("AGENTS.md exceeds hard cap (> 120 lines)")
    unverified = int(state.get("edits_since_test", 0))
    if unverified >= STOP_UNVERIFIED_EDITS_LIMIT:
        issues.append(f"{unverified} code/UI edits since last passing verification — run tests and `python -B harness/tools/check_gate.py --root .`")
    fl_errs, _ = check_feature_list(cwd, require_deliverables_verified=True, verified_canary_urls=set(state.get("canary_verified_urls") or []))
    issues.extend(fl_errs)
    if not issues:
        return {}
    reason = "SDLC Harness Stop Gate blocked premature completion: " + "; ".join(issues)
    return {"decision": "continue", "reason": reason} if runtime == "antigravity" else ({"followup_message": reason} if runtime == "cursor" else {"decision": "block", "reason": reason})

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-agent SDLC Harness v4.0 lifecycle hook engine.")
    parser.add_argument("--runtime", choices=("antigravity", "claude", "cursor", "codex"), required=True)
    parser.add_argument("--event", choices=("session_start", "user_prompt", "pre_tool", "post_tool", "post_tool_failure", "pre_invocation", "stop"), required=True)
    parser.add_argument("--default-cmd-decision", choices=("allow", "ask"), default="allow")
    parser.add_argument("--phase-gate", action="store_true", help="Block source edits before Spec exists")
    parser.add_argument("--unattended", action="store_true", help="Block ask_question in overnight /goal runs")
    args = parser.parse_args(argv)
    payload = _read_stdin_json()
    dispatch = {
        "session_start": lambda: handle_session_start(args.runtime, payload),
        "user_prompt": lambda: handle_user_prompt(args.runtime, payload),
        "pre_tool": lambda: handle_pre_tool(args.runtime, payload, args.default_cmd_decision, phase_gate=args.phase_gate, unattended=args.unattended),
        "post_tool": lambda: handle_post_tool(args.runtime, payload, force_failed=False),
        "post_tool_failure": lambda: handle_post_tool(args.runtime, payload, force_failed=True),
        "pre_invocation": lambda: handle_pre_invocation(args.runtime, payload),
        "stop": lambda: handle_stop(args.runtime, payload),
    }
    print(json.dumps(dispatch[args.event]()))
    return 0

if __name__ == "__main__":
    sys.exit(main())
