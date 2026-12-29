"""Starter Template — Property-Based (Hypothesis), OpenAPI Fuzzing (Schemathesis v4) & MCP Security.

Copy into your project's `tests/` directory, wire `APP_IMPORT` / `TARGET_FUNC`, and install:
    uv add --dev hypothesis schemathesis respx httpx pytest
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

import pytest

hypothesis = pytest.importorskip("hypothesis")
from hypothesis import HealthCheck, given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

# ---------------------------------------------------------------------------
# 1. Hypothesis Property-Based Invariant Example (replace with your core logic)
# ---------------------------------------------------------------------------


@given(
    text=st.text(
        alphabet=st.characters(exclude_categories=("Cs",)),
        max_size=120,
    )
)
@settings(max_examples=50, deadline=None)
def test_prop_nfc_normalization_is_idempotent(text: str) -> None:
    """Replace this starter with real domain invariants (parsers, RBAC, quota, SSRF guards)."""
    once = unicodedata.normalize("NFC", text)
    twice = unicodedata.normalize("NFC", once)
    assert once == twice


# ---------------------------------------------------------------------------
# 2. Schemathesis v4 In-Process OpenAPI Fuzzer (0 Unhandled HTTP 500s)
# ---------------------------------------------------------------------------


@pytest.mark.skip(reason="Template: wire your FastAPI create_app() and remove this skip marker")
def test_schemathesis_openapi_fuzz_zero_500s(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fuzz all OpenAPI routes against an isolated temp DB with outbound network blocked."""
    httpx = pytest.importorskip("httpx")
    respx = pytest.importorskip("respx")
    schemathesis = pytest.importorskip("schemathesis")

    # 1. Point DB to isolated temp SQLite so fuzzing NEVER touches dev/prod state
    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'fuzz.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    # 2. Replace with your app factory: `app = create_app()`
    app = None
    assert app is not None

    schema = schemathesis.openapi.from_asgi("/openapi.json", app)
    unhandled_500s: list[tuple[str, str]] = []
    fuzzed_ops = 0

    with respx.mock(assert_all_called=False) as mock:
        mock.route(host__regex=r".*").mock(
            return_value=httpx.Response(503, json={"detail": "outbound-blocked-in-fuzz"})
        )
        for res in schema.get_all_operations():
            op = res.ok()
            label = f"{op.method.upper()} {op.path}"
            strat = op.as_strategy()

            def _run_op(op_label: str = label, strategy=strat) -> None:
                @given(case=strategy)
                @settings(
                    max_examples=3,
                    deadline=None,
                    suppress_health_check=list(HealthCheck),
                )
                def _exec(case) -> None:
                    resp = case.call()
                    if resp.status_code == 500:
                        unhandled_500s.append((op_label, resp.text[:160]))

                _exec()

            _run_op()
            fuzzed_ops += 1

    assert fuzzed_ops >= 1
    assert unhandled_500s == [], f"Unhandled HTTP 500 crashes: {unhandled_500s[:5]}"


# ---------------------------------------------------------------------------
# 3. MCP 2025-11-25 DNS Rebinding Adversarial Matrix (GHSA-w48q-cv73-mx4w)
# ---------------------------------------------------------------------------

DNS_REBINDING_BAD_HOSTS: tuple[str, ...] = (
    "evil.com",
    ":evil.com",
    "::evil.com",
    "[::1]evil.com",
    ".trycloudflare.com",
    "127.0.0.1.evil.com",
    "localhost@evil.com",
)

DNS_REBINDING_BAD_ORIGINS: tuple[str, ...] = (
    "https://evil.com",
    "null",
    "NULL",
    "file:///C:/evil.html",
    "https://",
    ":evil.com",
    "https://[::1",
    "https://.chatgpt.com",
    "http://chatgpt.com",
    "http://localhost@evil.com",
    "https://attacker-evil.trycloudflare.com",
    "https://attacker-evil.ngrok-free.app",
)


@pytest.mark.skip(reason="Template: wire your MCP FastAPI/ASGI app and remove this skip marker")
@pytest.mark.asyncio
async def test_mcp_dns_rebinding_matrix_fails_closed() -> None:
    """Assert every malformed/untrusted Host & Origin returns HTTP 403 (never 200 or 500)."""
    httpx = pytest.importorskip("httpx")
    app = None  # Replace with your MCP app
    assert app is not None

    rpc_ping = '{"jsonrpc":"2.0","id":1,"method":"ping"}'
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8090",
    ) as client:
        for bad_host in DNS_REBINDING_BAD_HOSTS:
            r = await client.post("/mcp", content=rpc_ping, headers={"Host": bad_host})
            assert r.status_code == 403, f"Unblocked Host {bad_host!r}: {r.status_code}"
        for bad_origin in DNS_REBINDING_BAD_ORIGINS:
            r = await client.post(
                "/mcp",
                content=rpc_ping,
                headers={
                    "Host": "127.0.0.1:8090",
                    "Origin": bad_origin,
                    "Content-Type": "text/plain",
                },
            )
            assert r.status_code == 403, f"Unblocked Origin {bad_origin!r}: {r.status_code}"
