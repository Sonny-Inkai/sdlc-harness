# OPS_RECEIPTS.md — Durable Verification & Cleanup Receipts

> **Clean-Up Paradox Guard:** Whenever an E2E, load, or staging/production verification run deletes its temporary DB rows, containers, or artifacts afterward to leave the environment clean, record a durable receipt here **before** purging. Subsequent sessions check `Invalidated-If` against `git log`/`git diff` instead of assuming "missing DB row = untested" or blindly trusting stale passes. Never store raw secrets/tokens here.

| Receipt ID | Date | Scope & Command | Verified Outcome | Commit SHA / Env | Ephemeral State Purged | `Invalidated-If` (Re-Run Trigger) |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| `E2E-001` | `YYYY-MM-DD` | `<exact test/ops command>` | `PASS (<metric>)` | `<branch@sha>` | `<DB rows / containers cleaned>` | `<files or infra changes that invalidate this receipt>` |
