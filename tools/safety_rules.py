#!/usr/bin/env python3
"""Deterministic Tier-0/Tier-3 command, credential & URL authenticity rules (Python 3.9+ stdlib)."""
from __future__ import annotations
import ipaddress
import re
from pathlib import Path
from urllib.parse import SplitResult, urlsplit
SAFE_ENV_NAMES = frozenset({".env.example", ".env.sample", ".env.template", ".env.dist", ".env.test"})
GLOB_CHARS = frozenset("*?[")
LOCAL_HOSTS = frozenset({"localhost", "host.docker.internal", "example.com", "example.org", "example.net", "lvh.me", "localtest.me", "nip.io", "sslip.io"})
LOCAL_SUFFIXES = (".localhost", ".local", ".test", ".invalid", ".example", ".example.com", ".example.org", ".example.net", ".lvh.me", ".nip.io", ".sslip.io", ".localtest.me")
SHELL_TOK_RE = re.compile(r"""(?:\$\(|[;&|\n\r()`{}])+|(?:[^\s;&|'"=`(){}]+=(?:'[^']*'|"(?:\\.|[^"\\])*"))|'(?:[^']*)'|"(?:\\.|[^"\\])*"|[^\s;&|'"`(){}]+""")
SHELL_RUNNERS = frozenset({"sh", "bash", "zsh", "dash", "pwsh", "powershell", "cmd"})
CMD_WRAPPERS = frozenset({"sudo", "env", "command", "nohup", "nice", "time"})
WRAPPER_ARG_OPTS = frozenset({"-u", "--user", "-g", "--group", "-C", "--chdir", "-S", "--split-string"})
GIT_GLOBAL_ARG_OPTS = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"})
GIT_HOOK_SUBS = frozenset({"commit", "merge", "rebase", "cherry-pick", "am"})
GIT_PUSH_ARG_OPTS = frozenset({"-o", "--push-option", "--repo", "--receive-pack", "--exec"})
GIT_SUB_ARG_OPTS = frozenset({"-m", "--message", "-F", "--file", "-c", "-C", "--reuse-message", "--reedit-message", "--fixup", "--squash", "--author", "--date", "--cleanup", "-t", "--template", "--pathspec-from-file", "-s", "--strategy", "-X", "--strategy-option", "--onto"})
MAIN_REF_RE, NUMERIC_TLD_RE = re.compile(r"(?:^|[:/+])(?:refs/heads/)?(?:main|master)$", re.I), re.compile(r"(?:\d+|0x[0-9a-f]+)", re.I)
SH_C_FLAG_RE = re.compile(r"^-[a-z]*c$", re.I)
DANGEROUS_COMMAND_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("destructive rm -rf root/home/parent", re.compile(r"\brm\b(?=[\s\S]*(?:-[a-zA-Z]*r|--recursive))(?=[\s\S]*(?:-[a-zA-Z]*f|--force))[\s\S]*\s+(/|~|\$home|\.\./|\*)", re.I)),
    ("destructive PowerShell Remove-Item root/home", re.compile(r"\b(?:Remove-Item|ri|del|rd)\b(?=[\s\S]*-recurse)(?=[\s\S]*-force)[\s\S]*(?:\s+['\"]?(?:[a-z]:\\|/|~)|\.\.)", re.I)),
    ("ssh/aws credential access", re.compile(r"(?:^|[\s\"'=/\\:<(])\.(?:ssh|aws)(?:[/\\]|[\s\"'&|;>),]|$)", re.I)),
    ("pipe remote script to shell", re.compile(r"\b(?:curl|wget|irm|iwr|Invoke-RestMethod|Invoke-WebRequest)\b[\s\S]*\|\s*(?:sudo\s+)?(?:sh|bash|zsh|dash|pwsh|powershell|iex|Invoke-Expression)\b", re.I)),
)
DOTENV_TOKEN_RE = re.compile(r"(?:^|[\s\"'/\\=:<({,])(\.env(?:rc\b\.*|(?:[-_.][\w.*?\[\].-]*|[*?\[][\w.*?\[\].-]*)?)(?::[^\s\"'&|;>),}]+)?)(?=$|[\s\"'&|;>),}])", re.I)
SAFE_DOTENV_META_RE, SHELL_CHAIN_RE, DRIVE_PREFIX_RE = re.compile(r"^\s*(?:git\s+check-ignore|test\s+-[efrs]|Test-Path)\b", re.I), re.compile(r"[;&|<>`$()\n\r]"), re.compile(r"^[a-zA-Z]:")
EVIDENCE_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
MOCK_EVIDENCE_RE = re.compile(r"(?:\blocalhost\b|\b127\.\d+\.\d+\.\d+\b|\b0\.0\.0\.0\b|(?:^|[\s\[/\"'])(?:::1|0(?::0){1,7}:1)(?:[\]:/\s\"']|$)|\.localhost\b|\bhost\.docker\.internal\b|\b(?:[\w-]+\.)?example\.(?:com|org|net)\b|\b(?:[\w-]+\.)?(?:lvh\.me|localtest\.me|nip\.io|sslip\.io)\b|\bfake[-_][a-z0-9_-]+\b|\bmock[-_]?server\b|\bmsw\b|\brespx\b)", re.I)
def _is_git_force_flag(t: str) -> bool:
    return t in {"--force", "--force-with-lease", "--force-if-includes"} or t.startswith(("--force-with-lease=", "--force-if-includes=")) or (t.startswith("-") and not t.startswith("--") and "f" in t[1:])
def _check_git_push(args: list[str]) -> str | None:
    has_force = targets_main = end_opts = False
    i = 0
    while i < len(args):
        t = args[i].strip("\"'")
        if not end_opts and t == "--":
            end_opts = True
        elif not end_opts and t == "--no-verify":
            return "git hook bypass (--no-verify)"
        elif not end_opts and t in GIT_PUSH_ARG_OPTS:
            i += 2
            continue
        elif not end_opts and _is_git_force_flag(t):
            has_force = True
        elif end_opts or not t.startswith("-"):
            if t.startswith("+") and MAIN_REF_RE.search(t[1:]):
                return "force-push main/master"
            targets_main = targets_main or bool(MAIN_REF_RE.search(t))
        i += 1
    return "force-push main/master" if (has_force and targets_main) else None
def _check_git_hook_sub(sub: str, args: list[str]) -> str | None:
    i = 0
    while i < len(args) and args[i].strip("\"'") != "--":
        t = args[i].strip("\"'")
        if t == "--no-verify":
            return "git hook bypass (--no-verify)"
        step = 2 if t in GIT_SUB_ARG_OPTS else 1
        if step == 1 and t.startswith("-") and not t.startswith("--") and len(t) > 1:
            for idx, ch in enumerate(t[1:]):
                if sub == "commit" and ch == "n":
                    return "git hook bypass (--no-verify)"
                if ch in "mFcCtS":
                    step = 2 if idx == len(t) - 2 else 1
                    break
        i += step
    return None
def _check_git_reset(args: list[str]) -> str | None:
    cleaned = [a.strip("\"'") for a in args]
    has_origin = any(a.lower().startswith(("origin/", "refs/remotes/origin/")) for a in cleaned if not a.startswith("-"))
    return "hard reset to remote" if ("--hard" in cleaned and has_origin) else None
def _skip_cmd_wrappers(seg: list[str]) -> int:
    i = 0
    while i < len(seg):
        tok = seg[i].strip("\"'")
        if "=" in tok and not tok.startswith("-"):
            i += 1
        elif Path(tok).stem.lower() in CMD_WRAPPERS:
            i += 1
            while i < len(seg) and seg[i].strip("\"'").startswith("-"):
                wopt = seg[i].strip("\"'")
                if wopt == "--":
                    i += 1
                    break
                i += 2 if wopt in WRAPPER_ARG_OPTS else 1
        else:
            break
    return i
def _check_git_segment(seg: list[str], depth: int) -> str | None:
    i = _skip_cmd_wrappers(seg)
    if i >= len(seg):
        return None
    head = Path(seg[i].strip("\"'")).stem.lower()
    if depth < 4 and head in SHELL_RUNNERS:
        for idx in range(i + 1, len(seg) - 1):
            fl = seg[idx].strip("\"'").lower()
            if fl in {"-c", "/c", "-command"} or (head in {"sh", "bash", "zsh", "dash"} and SH_C_FLAG_RE.match(fl)):
                rest_s = seg[idx + 1 :]
                raw = rest_s[0]
                inner = raw[1:-1] if (len(rest_s) == 1 and len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'") else " ".join(rest_s)
                return _match_git_unsafe(inner, depth + 1)
    if head != "git":
        return None
    i += 1
    while i < len(seg) and seg[i].strip("\"'").startswith("-"):
        gopt = seg[i].strip("\"'")
        if gopt == "--":
            i += 1
            break
        i += 2 if gopt in GIT_GLOBAL_ARG_OPTS else 1
    if i >= len(seg):
        return None
    sub, rest = seg[i].strip("\"'").lower(), seg[i + 1 :]
    return _check_git_push(rest) if sub == "push" else (_check_git_reset(rest) if sub == "reset" else (_check_git_hook_sub(sub, rest) if sub in GIT_HOOK_SUBS else None))
def _match_git_unsafe(cmd: str, depth: int = 0) -> str | None:
    seg: list[str] = []
    for tok in SHELL_TOK_RE.findall(cmd):
        if tok.startswith("$(") or tok[0] in ";&|\n\r()`{}":
            if hit := _check_git_segment(seg, depth):
                return hit
            seg = []
        else:
            seg.append(tok)
    return _check_git_segment(seg, depth)
def is_sensitive_env_name(name: str) -> bool:
    base = name.strip().strip("\"'").lower().split(":", 1)[0].rstrip(". ")
    if base in {".env", ".envrc"}:
        return True
    if not base.startswith(".env"):
        return False
    return True if any(ch in base for ch in GLOB_CHARS) else (base[4:5] in {".", "-", "_"} and base not in SAFE_ENV_NAMES)
def is_sensitive_path(fpath: str) -> bool:
    cleaned = fpath.strip().strip("\"'")
    parts = [p for p in DRIVE_PREFIX_RE.sub("", cleaned.replace("\\", "/")).split("/") if p and p != "."] if cleaned else []
    return False if not parts else (True if any(p.lower() in {".ssh", ".aws"} for p in parts) else is_sensitive_env_name(parts[-1]))
def match_dangerous_command(cmd: str) -> str | None:
    for label, pat in DANGEROUS_COMMAND_PATTERNS:
        if pat.search(cmd):
            return label
    if git_hit := _match_git_unsafe(cmd):
        return git_hit
    if any(is_sensitive_env_name(m.group(1)) for m in DOTENV_TOKEN_RE.finditer(cmd)):
        return None if (SAFE_DOTENV_META_RE.match(cmd) and not SHELL_CHAIN_RE.search(cmd)) else "dotenv secret access"
    return None
def _safe_urlsplit(url: str) -> SplitResult | None:
    try:
        p = urlsplit((url or "").strip())
        _ = p.port
        return p if p.scheme.lower() in {"http", "https"} and (p.hostname or "").lower().rstrip(".") else None
    except ValueError:
        return None
def normalize_url_origin(url: str) -> str:
    p = _safe_urlsplit(url)
    if not p or not p.hostname:
        return ""
    scheme, raw_h, port = p.scheme.lower(), p.hostname.lower().rstrip("."), p.port
    host = f"[{raw_h}]" if ":" in raw_h else raw_h
    return f"{scheme}://{host}" if (port is None or (scheme == "http" and port == 80) or (scheme == "https" and port == 443)) else f"{scheme}://{host}:{port}"
def normalize_target_url(url: str) -> str:
    p, origin = _safe_urlsplit(url), normalize_url_origin(url)
    return f"{origin}{p.path.rstrip('/')}" if (p and origin) else ""
def is_local_or_mock_url(url: str) -> bool:
    p = _safe_urlsplit(url)
    if not p or not p.hostname:
        return True
    host = p.hostname.lower().rstrip(".")
    try:
        ip = ipaddress.ip_address(host)
        v4c = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF) if (isinstance(ip, ipaddress.IPv6Address) and (int(ip) >> 32) == 0) else None
        return bool(ip.is_loopback or ip.is_unspecified or ip.is_link_local or any(x and (x.is_loopback or x.is_unspecified) for x in (getattr(ip, "ipv4_mapped", None), v4c)))
    except ValueError:
        return True if ("." not in host or ":" in host or NUMERIC_TLD_RE.fullmatch(host.rsplit(".", 1)[-1])) else (host in LOCAL_HOSTS or host.endswith(LOCAL_SUFFIXES))
def has_local_or_mock_evidence(text: str) -> bool:
    return bool(MOCK_EVIDENCE_RE.search(text or "")) or any(is_local_or_mock_url(u.rstrip(".,;:)]}")) for u in EVIDENCE_URL_RE.findall(text or ""))
