---
name: sdlc-04-ratchet-compound
description: >-
  SDLC Phase 4 (v4.0): OSS Structural Ratchet Ladder (`ast-grep` YAML, `ruff`, `impeccable`,
  `hook_engine.py`, E2E tests — never prompt bloat), Compact Knowledge Hygiene (`AGENTS.md` <=100,
  `PROGRESS.md` <=25), Compound Offer, and Periodic Harness Ablation.
---

# Phase 4: OSS Structural Ratchets, Knowledge Hygiene & Periodic Ablation (v4.0)

> "Never write 'don't make that mistake again' in a prompt when a 10-line `ast-grep` YAML rule, `ruff` code, hook, or test makes the mistake mechanically impossible."

## 1. Zero-NIH Structural Ratchet Ladder (Encode Every Real Mistake Here!)
Whenever an agent drifts, ships UI slop, wires a hollow adapter, or hits a subtle bug, lock it at the **highest deterministic OSS layer** (never custom Python AST parsers when OSS tools exist!):
1. **Type System / DB Constraint / Schema:** Make invalid states unrepresentable (`TypeScript strict`, `Pydantic v2`, `Zod`, `SQLAlchemy`/`Drizzle` FK + unique constraints).
2. **Declarative `ast-grep` YAML Rule (`harness/rules/<rule>.yml` via `harness/sgconfig.yml`):** Fast Rust Tree-sitter AST rule across `.py`/`.ts`/`.tsx`/`.js`/`.jsx` with an actionable 1-turn fix message (auto-enforced by `check_gate.py`).
3. **OSS Linter / UI Scanner Config (`ruff`, `oxlint`/`biome`, `pbakaus/impeccable`):** Enable the exact upstream rule code instead of writing regex scripts.
4. **Stateful Lifecycle Hook (`harness/hooks/hook_engine.py` + `harness/tools/safety_rules.py`):** Reserve hooks strictly for runtime session state (Tier-0 `.env` & `git --no-verify` blocks, `HARNESS_UNATTENDED=1` anti-stall, 2-strike repeat-failure circuit breaker, `edits_since_test` drift counter, and `Stop` gate blocking unverified code edits, pending/mocked `deliverables`, or unverified live `target_url`).
5. **Executable Regression / E2E Ratchet Test (`tests/`, `e2e/`, or `.maestro/`):** Lock domain/RBAC/tenant/UI-geometry/mobile-kill-recovery invariants in pytest/Vitest/Playwright/Maestro with a 1-line mutation check proving the test fails when broken.
6. **Last Resort Only — 1 Terse Skill/Map Bullet:** Only if impossible to express mechanically.

## 2. 4-Bucket Anti-Amnesia Knowledge Hygiene (Zero Daemon, Zero Context Rot)
Empirical 2026 benchmarks (`ETH Zurich arXiv:2602.11988`, `ayhanblt/context-rules-memory-eval` 272 runs, `OpenSpec` v2.3+) prove append-only diaries waste `+33%` tokens while background SQLite/vector memory daemons suffer Windows port/lock bugs and stale-fact poisoning. Persist state strictly in **4 zero-daemon Git-native buckets**:
1. **Bucket 1 — Lean `AGENTS.md` (≤100 lines, hard cap 120, 0 volatile PIDs) + 1-Line Stale-Memory Guard:** Exact commands, invariants, doc pointers, and the explicit guard (*"Treat cached specs/notes/receipts as point-in-time snapshots — always re-verify live git/DB/process state before trusting notes"*, cutting stale-memory traps `40% -> 15%`). Verify paths via `check_gate.py --strict-stale-paths`.
2. **Bucket 2 — `OpenSpec` Living Specs (`openspec/specs/` + `openspec/changes/`):** Archive completed changes via `openspec archive -y <slug>` (replacing placeholder `TBD` `## Purpose` sections in new capabilities so `openspec validate --all --strict` & `--archived` pass in `check_gate.py`). Add a top `> [!WARNING] FROZEN SNAPSHOT` banner to superseded historical docs instead of leaving ambiguous old plans.
3. **Bucket 3 — Overwrite-in-Place `docs/HANDOFF.md` (≤35 lines) & `docs/PROGRESS.md` (≤25 lines):** Structured 5-section handoff (`Active Spec & Runtime`, `Git Snapshot`, `Verified & Closed`, `Next Actions`, `Active Traps`, `harness/templates/HANDOFF.md`) overwritten before `~60%` context compaction — NEVER a chronological journal.
4. **Bucket 4 — `docs/OPS_RECEIPTS.md` (Clean-Up Paradox Ledger) & `docs/DECISIONS_NEEDED.md` (`Ruling:` Log):** Before deleting temporary E2E/load-test DB rows or containers, record a durable receipt (`Receipt ID`, quantitative metric, git SHA, `Invalidated-If`, `harness/templates/OPS_RECEIPTS.md`) so future agents neither re-run costly suites unnecessarily nor trust invalidated runs. `hook_engine.py` mechanically blocks (`Proof-Before-Promote`) writing to `openspec/specs/`, `OPS_RECEIPTS.md`, `HANDOFF.md`, or `AGENTS.md` (and `openspec sync/archive`) while unverified code edits or failed test runs exist, and `check_gate.py` auto-flags receipts whose `Invalidated-If` paths changed since the recorded git SHA. Update `harness/TOOLKIT_RADAR.md` only when ≥3/5 objective criteria win.

## 3. Periodic Harness Ablation & End-of-Task Compound Offer
- **Boris Cherny Ablation Rule:** Every major model upgrade (or every 3–5 shipped features), delete redundant prompt rules, dead decoy files, orphaned prototype routes, and unused helpers (`check_gate.py` + `tests/test_harness_v4.py` enforce `<700` LOC in `harness/tools/`).
- **Dan Shipper 1-Line Compound Offer:** After solving a non-trivial bug or receiving a user workflow correction on `M`/`L`, end with 1 plain line asking if the user wants that lesson locked into an `ast-grep` rule, test ratchet, or `TOOLKIT_RADAR.md` entry.
