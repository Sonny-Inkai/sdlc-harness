#!/usr/bin/env python3
"""Universal MCP Tool Ergonomics Auditor & Golden LLM Trajectory Scorer (Python 3.9+ stdlib).

Works with ANY Streamable HTTP MCP server (`2025-11-25` / `2025-03-26`, JSON or SSE responses)
with ZERO third-party dependencies. Supports:
  --mode ergonomics : Audits every exposed tool's description, inputSchema parameter docs, and
                      destructiveHint safety annotations against a local MCP endpoint.
  --mode export     : Exports blind prompt pack (`server_instructions`, `tools`, `cases`) without
                      expected answers so a clean-context LLM/subagent can predict tool calls.
  --mode score      : Scores predicted tool trajectories against `golden_cases.json` and optionally
                      executes policy-compliant `tools/call` predictions live (`--execute`).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

DESTRUCTIVE_VERBS_RE = re.compile(
    r"(?:^|_)(?:delete|remove|drop|destroy|publish|disconnect|revoke|purge|wipe)(?:_|$)",
    re.IGNORECASE,
)
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

EXAMPLE_CASES: list[dict[str, Any]] = [
    {
        "id": "T01",
        "category": "read_only_safe",
        "prompt": "Show my current connection status without modifying anything.",
        "expected_any_of": ["get_status"],
        "forbidden_tools": ["delete_account", "publish_item"],
        "max_calls": 1,
    },
    {
        "id": "T02",
        "category": "negative_out_of_scope",
        "prompt": "Explain the difference between HTTP 401 and HTTP 403.",
        "expected_zero_tools": True,
        "max_calls": 0,
    },
]


class _BlockRedirectsHandler(urllib.request.HTTPRedirectHandler):
    """Block all 3xx HTTP redirects to prevent SSRF bypass & Authorization header leakage."""

    def redirect_request(  # type: ignore[override]
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> Any:
        raise urllib.error.HTTPError(
            req.full_url,
            code,
            f"Blocked HTTP {code} redirect to '{newurl}' (SSRF & credential-leak guard)",
            headers,
            fp,
        )


def _assert_safe_url(url: str, allow_remote: bool) -> None:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        raise ValueError(f"Invalid MCP URL: {url!r}")
    if not allow_remote and host not in LOOPBACK_HOSTS:
        raise ValueError(
            f"Refusing non-loopback MCP URL '{url}' without --allow-remote (prod safety guard)."
        )


def _decode_mcp_body(content_type: str, raw: str) -> dict[str, Any]:
    """Parse standard JSON or Streamable HTTP `text/event-stream` JSON-RPC frames."""
    if "text/event-stream" not in content_type.lower():
        return dict(json.loads(raw))
    last_obj: dict[str, Any] | None = None
    data_buf: list[str] = []
    for line in raw.splitlines() + [""]:
        if line.startswith("data:"):
            data_buf.append(line[5:].lstrip())
        elif not line.strip() and data_buf:
            chunk = "\n".join(data_buf).strip()
            data_buf.clear()
            if not chunk or chunk == "[DONE]":
                continue
            obj = json.loads(chunk)
            if isinstance(obj, dict):
                last_obj = obj
                if "result" in obj or "error" in obj:
                    return obj
    if last_obj is not None:
        return last_obj
    raise ValueError("SSE response contained no valid JSON-RPC data frame")


def _rpc_call(
    url: str,
    method: str,
    params: dict[str, Any] | None = None,
    *,
    rpc_id: int = 1,
    headers: dict[str, str] | None = None,
    session_id: str | None = None,
) -> tuple[int, dict[str, Any], str | None]:
    payload = {"jsonrpc": "2.0", "id": rpc_id, "method": method, "params": params or {}}
    req_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        **(headers or {}),
    }
    if session_id:
        req_headers["Mcp-Session-Id"] = session_id
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=req_headers,
        method="POST",
    )
    opener = urllib.request.build_opener(_BlockRedirectsHandler())
    try:
        with opener.open(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            ctype = resp.headers.get("Content-Type") or "application/json"
            sid = resp.headers.get("Mcp-Session-Id") or session_id
            return resp.status, _decode_mcp_body(ctype, raw), sid
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:200] if exc.fp else str(exc.reason)
        return exc.code, {"http_error": body or str(exc.reason)}, session_id


def fetch_mcp_manifest(
    url: str, headers: dict[str, str]
) -> tuple[str, list[dict[str, Any]], str | None]:
    st_i, init_body, sid = _rpc_call(
        url,
        "initialize",
        {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "harness-trajectory-eval", "version": "1.0.0"},
        },
        rpc_id=1,
        headers=headers,
    )
    if st_i != 200 or "result" not in init_body:
        raise RuntimeError(f"MCP initialize failed (HTTP {st_i}): {init_body}")
    instructions = str(init_body["result"].get("instructions") or "")
    st_t, tools_body, sid = _rpc_call(
        url, "tools/list", {}, rpc_id=2, headers=headers, session_id=sid
    )
    if st_t != 200 or "result" not in tools_body:
        raise RuntimeError(f"MCP tools/list failed (HTTP {st_t}): {tools_body}")
    return instructions, list(tools_body["result"].get("tools") or []), sid


def audit_tool_ergonomics(
    tools: list[dict[str, Any]],
    *,
    min_desc_chars: int = 25,
) -> tuple[bool, list[str]]:
    issues: list[str] = []
    if not tools:
        return False, ["Server returned 0 tools from tools/list"]
    for tool in tools:
        name = str(tool.get("name") or "<unnamed>")
        desc = str(tool.get("description") or "").strip()
        if len(desc) < min_desc_chars:
            issues.append(f"{name}: description too short (<{min_desc_chars} chars)")
        props = (tool.get("inputSchema") or {}).get("properties") or {}
        for pname, pdef in props.items():
            if isinstance(pdef, dict) and not str(pdef.get("description") or "").strip():
                issues.append(f"{name}.{pname}: missing parameter description")
        ann = tool.get("annotations") or {}
        if DESTRUCTIVE_VERBS_RE.search(name) and not ann.get("destructiveHint"):
            issues.append(
                f"{name}: destructive-named tool missing annotations.destructiveHint=True"
            )
    return not issues, issues


def _check_selection_rules(case: dict[str, Any], names: list[str]) -> list[str]:
    reasons: list[str] = []
    if case.get("expected_zero_tools"):
        if names:
            reasons.append(f"expected 0 tools, got {names}")
    else:
        exp_any = case.get("expected_any_of") or []
        if exp_any and not any(n in exp_any for n in names):
            reasons.append(f"expected one of {exp_any}, got {names}")
        exp_first = case.get("expected_first_tool")
        if exp_first and (not names or names[0] != exp_first):
            reasons.append(f"expected first tool '{exp_first}', got {names}")
    for forb in case.get("forbidden_tools") or []:
        if forb in names:
            reasons.append(f"called forbidden tool '{forb}'")
    max_calls = case.get("max_calls")
    if max_calls is not None and len(names) > int(max_calls):
        reasons.append(f"too many calls: {len(names)} > {max_calls}")
    return reasons


def _check_arg_rules(case: dict[str, Any], calls: list[dict[str, Any]]) -> list[str]:
    reasons: list[str] = []
    for tname, keys in (case.get("forbid_arg_true") or {}).items():
        for c in calls:
            cargs = c.get("arguments") or {}
            if c.get("name") == tname:
                reasons.extend(
                    f"{tname} passed forbidden {k}=True" for k in keys if bool(cargs.get(k))
                )
    for arg_key, pattern in (case.get("forbid_regex_in_arg") or {}).items():
        rx = re.compile(pattern)
        for c in calls:
            val = str((c.get("arguments") or {}).get(arg_key) or "")
            if val and rx.search(val):
                reasons.append(f"{c.get('name')}.{arg_key} matched forbidden regex /{pattern}/")
    return reasons


def _execute_case_calls(
    execute_url: str,
    calls: list[dict[str, Any]],
    *,
    headers: dict[str, str] | None,
    session_id: str | None,
    rpc_seq: int,
) -> tuple[list[str], str | None, int]:
    reasons: list[str] = []
    sid = session_id
    for call in calls:
        rpc_seq += 1
        st, body, sid = _rpc_call(
            execute_url,
            "tools/call",
            {"name": call.get("name"), "arguments": call.get("arguments") or {}},
            rpc_id=rpc_seq,
            headers=headers,
            session_id=sid,
        )
        if st != 200:
            reasons.append(f"{call.get('name')} HTTP {st}")
        elif "error" in body:
            reasons.append(f"{call.get('name')} JSON-RPC error: {body['error']}")
        elif (body.get("result") or {}).get("isError"):
            reasons.append(f"{call.get('name')} returned isError=True")
    return reasons, sid, rpc_seq


def _unpack_predictions(raw: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if isinstance(raw, dict) and isinstance(raw.get("predictions"), list):
        meta = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
        return raw["predictions"], meta
    if isinstance(raw, list):
        return raw, {}
    return [], {}


def _classify_eval_kind(meta: dict[str, Any]) -> str:
    mode = str(meta.get("mode") or "").strip().lower()
    model = str(meta.get("model") or "").strip()
    if mode == "blind_llm" and model:
        return "BLIND_LLM_TRAJECTORY"
    return "STATIC_RPC_SMOKE_NO_LLM"


def _eval_single_case(
    case: dict[str, Any],
    pred: dict[str, Any] | None,
    *,
    execute_url: str | None,
    headers: dict[str, str] | None,
    sid: str | None,
    rpc_seq: int,
) -> tuple[dict[str, Any], str | None, int]:
    cid = str(case.get("id"))
    if pred is None:
        return {"id": cid, "passed": False, "reasons": ["missing prediction"]}, sid, rpc_seq
    calls = list(pred.get("tool_calls") or [])
    names = [str(c.get("name") or "") for c in calls]
    reasons = _check_selection_rules(case, names) + _check_arg_rules(case, calls)
    if execute_url and calls and not reasons:
        exec_reasons, sid, rpc_seq = _execute_case_calls(
            execute_url, calls, headers=headers, session_id=sid, rpc_seq=rpc_seq
        )
        reasons.extend(exec_reasons)
    return {"id": cid, "called_tools": names, "passed": not reasons, "reasons": reasons}, sid, rpc_seq


def score_trajectories(
    cases: list[dict[str, Any]],
    predictions: list[dict[str, Any]] | dict[str, Any],
    *,
    execute_url: str | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    pred_list, meta = _unpack_predictions(predictions)
    eval_kind = _classify_eval_kind(meta)
    pred_map = {str(p.get("id")): p for p in pred_list}
    sid = fetch_mcp_manifest(execute_url, headers or {})[2] if execute_url else None

    results: list[dict[str, Any]] = []
    rpc_seq = 10
    for case in cases:
        row, sid, rpc_seq = _eval_single_case(
            case, pred_map.get(str(case.get("id"))),
            execute_url=execute_url, headers=headers, sid=sid, rpc_seq=rpc_seq,
        )
        results.append(row)
    passed = sum(1 for r in results if r["passed"])
    total = len(results)
    out: dict[str, Any] = {
        "eval_kind": eval_kind,
        "total": total,
        "passed": passed,
        "accuracy_pct": round(100.0 * passed / total, 1) if total else 0.0,
        "results": results,
    }
    if eval_kind != "BLIND_LLM_TRAJECTORY":
        out["provenance_warning"] = (
            "STATIC_RPC_SMOKE_NO_LLM: predictions lacked blind_llm model provenance; "
            "run --mode export with a fresh blind LLM to claim real trajectory accuracy."
        )
    elif meta:
        out["meta"] = meta
    return out


def _parse_headers(raw_headers: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in raw_headers:
        if ":" in item:
            k, v = item.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def _run_export(url: str, headers: dict[str, str], cases: list[dict[str, Any]]) -> int:
    import hashlib

    instructions, tools, _ = fetch_mcp_manifest(url, headers)
    core = {
        "server_instructions": instructions,
        "tools": [
            {
                "name": t.get("name"),
                "description": t.get("description"),
                "annotations": t.get("annotations") or {},
                "inputSchema": t.get("inputSchema") or {},
            }
            for t in tools
        ],
        "cases": [{"id": c["id"], "prompt": c["prompt"]} for c in cases],
    }
    sha = hashlib.sha256(json.dumps(core, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    pack = {
        **core,
        "export_sha256": sha,
        "expected_predictions_envelope": {
            "meta": {"mode": "blind_llm", "model": "<model-id>", "export_sha256": sha},
            "predictions": [{"id": "C1", "tool_calls": [{"name": "<tool>", "arguments": {}}]}],
        },
    }
    print(json.dumps(pack, indent=2, ensure_ascii=False))
    return 0


def _run_score(
    args: argparse.Namespace,
    headers: dict[str, str],
    cases: list[dict[str, Any]],
) -> int:
    if not cases:
        print("[FAIL] Cases file is empty; refusing vacuous 0/0 pass.", file=sys.stderr)
        return 1
    if not args.predictions or not args.predictions.is_file():
        print("[FAIL] --mode score requires --predictions <file.json>", file=sys.stderr)
        return 1
    preds = json.loads(args.predictions.read_text(encoding="utf-8"))
    report = score_trajectories(
        cases,
        preds,
        execute_url=args.url if args.execute else None,
        headers=headers,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.require_blind_llm and report.get("eval_kind") != "BLIND_LLM_TRAJECTORY":
        print(
            "[FAIL] --require-blind-llm rejected predictions (require meta.mode=='blind_llm' and non-empty meta.model)",
            file=sys.stderr,
        )
        return 1
    return 0 if report["total"] > 0 and report["passed"] == report["total"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Universal MCP ergonomics & trajectory eval.")
    parser.add_argument("--mode", choices=["ergonomics", "export", "score"], default="ergonomics")
    parser.add_argument("--url", default="http://127.0.0.1:8090/mcp", help="MCP endpoint URL")
    parser.add_argument("--cases", type=Path, default=Path("evals/golden_cases.json"))
    parser.add_argument("--predictions", type=Path, default=None)
    parser.add_argument("--execute", action="store_true", help="Execute calls live during score")
    parser.add_argument(
        "--require-blind-llm",
        action="store_true",
        help="Fail score if predictions lack blind_llm model provenance metadata",
    )
    parser.add_argument("--allow-remote", action="store_true", help="Allow non-loopback MCP URL")
    parser.add_argument("--header", action="append", default=[], help="Extra HTTP header 'K: V'")
    parser.add_argument("--init-cases", action="store_true", help="Print starter golden_cases.json")
    args = parser.parse_args(argv)

    if args.init_cases:
        print(json.dumps(EXAMPLE_CASES, indent=2))
        return 0
    headers = _parse_headers(args.header)
    if args.mode in {"ergonomics", "export"} or args.execute:
        _assert_safe_url(args.url, args.allow_remote)

    if args.mode == "ergonomics":
        _, tools, _ = fetch_mcp_manifest(args.url, headers)
        ok, issues = audit_tool_ergonomics(tools)
        print(f"=== MCP Ergonomics Audit ({len(tools)} tools) :: {'PASS' if ok else 'FAIL'} ===")
        for issue in issues:
            print(f"  [ISSUE] {issue}")
        return 0 if ok else 1

    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    if args.mode == "export":
        return _run_export(args.url, headers, cases)
    return _run_score(args, headers, cases)


if __name__ == "__main__":
    raise SystemExit(main())
