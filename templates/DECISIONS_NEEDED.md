# DECISIONS_NEEDED.md — Autonomous Decision Ledger (98/2 Rule · v4.0)

> **98/2 Anti-Stall Policy:** Reversible Two-Way Doors (~98%) are auto-decided via SOTA research, implemented immediately, and logged below (`Ruling: <choice> — <why> — <cost if wrong>`). ONLY the **3 True One-Way Door Exceptions** (~2%) may pause their single affected slice while independent slices keep shipping.

## AUTO-DECIDED (98% Two-Way Doors — Implemented & Reversible)

| ID | Slice | Choice Made | SOTA Basis / Evidence | 1-Step Rollback Path | Where Implemented |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `AD-001` | `F-001` | Example: Default neutral provider adapter with empty `.env` stub | Zero vendor lock-in, \$0 test spend, easy runtime swap | Set `PROVIDER_API_KEY` or swap adapter class | `src/adapters/provider.py` |

## Blocked True One-Way Doors (ONLY the 3 Irreversible Exceptions)

> Allowed exception types ONLY:
> 1. **Irreversible Prod / Money / Data Loss** (live external publish, destructive prod migration, real spend)
> 2. **Unmockable Live Secret** (required live external call that cannot be isolated behind a neutral stub)
> 3. **Core Legal / Pricing / Compliance Policy**

| ID | Slice | Exception Type | Decision Needed | Recommended Default | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| *(none)* | — | — | No unresolved One-Way Door blockers | — | `CLEAR` |
