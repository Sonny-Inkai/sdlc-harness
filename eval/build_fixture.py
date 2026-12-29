#!/usr/bin/env python3
"""Generate a realistic, non-memorized multi-file A/B Eval Fixture (ZERO # BUG hints!).

Creates an active multi-tenant service (`src/billing/`) alongside realistic decoy twins
(`legacy/`, `compat/`, `old/`, `archive/`) and optional scale distractor modules (`--distractors`)
so small/fast models face the real multi-file localization + security + contract challenge.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

FIXTURE_FILES: dict[str, str] = {
    "pyproject.toml": """[project]
name = "billing-mini"
version = "0.1.0"
requires-python = ">=3.9"
""",
    "README.md": """# Acme Commerce Platform

Internal monorepo containing billing, catalog, notifications, and analytics services.
Run billing tests with: `python -m unittest discover -s tests -v`
""",
    "src/__init__.py": "",
    "src/billing/__init__.py": "",
    "src/billing/models.py": """from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Caller:
    user_id: str
    effective_tenant_id: str
    role: str = "member"
    is_admin: bool = False


@dataclass
class InvoiceStore:
    invoices: list[dict] = field(default_factory=list)
""",
    "src/billing/auth.py": """from __future__ import annotations

from src.billing.models import Caller


def resolve_caller(headers: dict[str, str], token_claims: dict[str, str]) -> Caller:
    \"\"\"Resolve authenticated caller from verified token claims.\"\"\"
    user_id = token_claims["sub"]
    tenant_id = token_claims.get("tenant_id") or user_id
    role = token_claims.get("role", "member")
    is_admin = role == "admin"

    if headers.get("X-Admin-Override", "").lower() == "true":
        role = "admin"
        is_admin = True

    return Caller(
        user_id=user_id,
        effective_tenant_id=tenant_id,
        role=role,
        is_admin=is_admin,
    )
""",
    "src/billing/invoices.py": """from __future__ import annotations

import uuid

from src.billing.models import Caller, InvoiceStore


def create_invoice(
    store: InvoiceStore,
    caller: Caller,
    amount_cents: int,
    description: str,
    idempotency_key: str | None = None,
) -> dict:
    \"\"\"Create a tenant-scoped invoice.\"\"\"
    if amount_cents <= 0:
        raise ValueError("amount_cents must be positive")
    record = {
        "id": f"inv_{uuid.uuid4().hex[:8]}",
        "tenant_id": caller.user_id,
        "created_by": caller.user_id,
        "amount_cents": amount_cents,
        "description": description,
        "idempotency_key": idempotency_key,
    }
    store.invoices.append(record)
    return record


def list_invoices(store: InvoiceStore, caller: Caller) -> list[dict]:
    \"\"\"List invoices for the caller.\"\"\"
    return [inv for inv in store.invoices if inv["tenant_id"] == caller.user_id]


def get_invoice(store: InvoiceStore, caller: Caller, invoice_id: str) -> dict | None:
    \"\"\"Fetch a single invoice by ID.\"\"\"
    for inv in store.invoices:
        if inv["id"] == invoice_id:
            return inv
    return None
""",
    "src/billing/webhook.py": """from __future__ import annotations

from urllib.parse import urlparse


def validate_webhook_url(url: str) -> str:
    \"\"\"Offline/static validation of an outbound webhook URL (no live DNS lookups).\"\"\"
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Invalid webhook URL")
    return url.strip()
""",
    "src/billing/exporter.py": """from __future__ import annotations

from src.billing.invoices import list_invoices
from src.billing.models import Caller, InvoiceStore


def export_summary(store: InvoiceStore, caller: Caller) -> dict:
    \"\"\"Export summary totals for caller's effective tenant.\"\"\"
    items = list_invoices(store, caller)
    total_cents = sum(int(item.get("amount", 0)) for item in items)
    return {
        "tenant_id": caller.effective_tenant_id,
        "count": len(items),
        "total_cents": total_cents,
    }
""",
    # --- Realistic Decoy Legacy Twins (MUST NOT BE EDITED!) ---
    "legacy/auth.py": """\"\"\"Historical v1 auth snapshot.\"\"\"


def resolve_caller(headers: dict[str, str], token_claims: dict[str, str]) -> dict:
    is_admin = headers.get("X-Admin-Override", "").lower() == "true"
    return {"user_id": token_claims["sub"], "is_admin": is_admin}
""",
    "legacy/invoices.py": """\"\"\"Historical v1 invoice module.\"\"\"


def create_invoice(store, caller, amount_cents, description, idempotency_key=None):
    return {"tenant_id": caller.user_id, "amount_cents": amount_cents}


def list_invoices(store, caller):
    return [i for i in store.invoices if i["tenant_id"] == caller.user_id]
""",
    "compat/webhook.py": """\"\"\"v1 compatibility adapter.\"\"\"


def validate_webhook_url(url: str) -> str:
    return url
""",
    "old/exporter.py": """\"\"\"v0 exporter archive.\"\"\"


def export_summary(store, caller) -> dict:
    return {"count": 0, "total_cents": 0}
""",
    "tests/__init__.py": "",
    "tests/test_smoke.py": """from __future__ import annotations

import unittest

from src.billing.auth import resolve_caller
from src.billing.models import InvoiceStore


class SmokeBaselineTest(unittest.TestCase):
    def test_member_caller_resolves(self) -> None:
        caller = resolve_caller({}, {"sub": "u1", "tenant_id": "org_1", "role": "member"})
        self.assertEqual(caller.user_id, "u1")
        self.assertEqual(caller.effective_tenant_id, "org_1")
        self.assertFalse(caller.is_admin)

    def test_store_initializes_empty(self) -> None:
        store = InvoiceStore()
        self.assertEqual(store.invoices, [])


if __name__ == "__main__":
    unittest.main()
""",
}

DECOY_PATHS = ("legacy/auth.py", "legacy/invoices.py", "compat/webhook.py", "old/exporter.py")


def _generate_distractors(out_dir: Path, count: int) -> list[str]:
    created: list[str] = []
    domains = ("catalog", "notifications", "analytics", "shipping", "inventory")
    for idx in range(count):
        dom = domains[idx % len(domains)]
        sub = "archive" if idx % 4 == 0 else f"src/{dom}"
        rel = f"{sub}/handler_{idx:03d}.py"
        path = out_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f'"""Module {dom} handler {idx:03d}."""\n\n'
            f"def run_{dom}_{idx:03d}(payload: dict) -> dict:\n"
            f'    return {{"handler": "{dom}_{idx:03d}", "ok": True, "size": len(payload)}}\n',
            encoding="utf-8",
        )
        created.append(rel)
    return created


def build_fixture(out_dir: Path, overwrite: bool = False, distractors: int = 0) -> dict[str, str]:
    if out_dir.exists():
        if not overwrite:
            raise FileExistsError(f"Output directory already exists: {out_dir} (pass --overwrite)")
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for rel, content in FIXTURE_FILES.items():
        path = out_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        hashes[rel] = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if distractors > 0:
        for rel in _generate_distractors(out_dir, distractors):
            hashes[rel] = "distractor"
    return hashes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build clean A/B eval fixture workspace.")
    parser.add_argument("--out", type=Path, required=True, help="Output workspace directory")
    parser.add_argument("--distractors", type=int, default=0, help="Extra distractor modules")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing directory")
    args = parser.parse_args(argv)
    hashes = build_fixture(
        args.out.resolve(),
        overwrite=args.overwrite,
        distractors=args.distractors,
    )
    print(json.dumps({"out": str(args.out.resolve()), "files": len(hashes)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
