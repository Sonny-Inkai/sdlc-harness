# AGENTS.md — Repository Control Map (Keep ≤ 100 Lines)

> Map, not manual. Keep paths accurate (stale maps tax every run +33%, never hardcode volatile PIDs). Load skills on demand (`sdlc-00-router`).
> **Stale-Memory Guard:** Treat cached docs, `openspec/` tasks, and receipts as point-in-time snapshots — ALWAYS re-verify live `git status`, DB, and running process state before trusting notes or re-running costly E2E tests.

## 1. Operational Commands
- **Install:** `<install-cmd>`
- **Build:** `<build-cmd>`
- **Lint & Typecheck:** `<lint-cmd>`
- **Unit / Integration Tests:** `<test-cmd>`
- **Zero-NIH Quality Gate:** `python -B harness/tools/check_gate.py --root . --strict-all` (auto-runs `openspec validate` when `openspec/` exists) · `python scripts/verify_app.py doctor`

## 2. SDLC Workflow & 3-Tier Model Adaptation
- Activate `sdlc-00-router` for new apps, multi-file features, audits, or autonomous `/goal` runs.
- **Profile (`micro` / `strict` / `lean`):**
  - `micro` (small/local/weak models): Pin exact `target_files`, 1 slice per fresh context, enable lifecycle hooks, escalate after 2 identical failures.
  - `strict` (mid-tier): Typed contract/test first, 1 slice per fresh context, per-slice OSS checks + clean-context check on high-risk slices.
  - `lean` (frontier): Atomic batches, quiet test reporters, OSS checks per slice, 1 consolidated clean-context/cross-model Gate 5 audit before ship.
- **Frontier Research & Reuse-First (Zero NIH):** Pick 2–3 targeted tools from `TOOLKIT_RADAR.md` Section `0` (`Parallel`/`Exa` for web & benchmarks, `GitHub`/`DeepWiki`/`Grep.app`/`Context7` for real code & versioned docs, `last30days`/`agent-reach` for 30-day social pulse) via `sdlc-01-intake-research` — unbiased, no SEO fluff, before writing custom code.

## 3. Reuse-First & Anti-Slop Rules
- Clone/fork permissive OSS repos or install official `shadcn` / `@base-ui/react` / `coss` registries before writing custom UI or parsers.
- **Never cut:** trust-boundary validation, error handling that prevents data loss, security, or accessibility.
- **Walking Skeleton + Early Live Preview (~20%):** Slice 1 must run end-to-end as a live daemon (`IsDaemon=true`) with Desktop/Mobile screenshots before Slices 2..N.

## 4. Autonomous Decisions (98/2 Rule) & Safety Tiers
- **Auto-Decide ~98% (Two-Way Doors):** Reversible choices MUST be resolved via SOTA research, implemented immediately, and logged as `Ruling: <choice> — <why> — <cost if wrong>` in `docs/DECISIONS_NEEDED.md`. Never stall `/goal` (`HARNESS_UNATTENDED=1`).
- **Hard-Stop ONLY on 3 True One-Way Doors (~2%):** (1) irreversible prod/external side effects, real spend, or real data loss; (2) missing unmockable live-only secret; (3) core legal/pricing policy.
- **Safety:** Tier-0 hooks block reading/dumping `~/.ssh`, `~/.aws`, and live `.env*` secrets (edit `.env.example` instead). Never force-push `main`.

## 5. Circuit Breakers, 6-Gate Binary DONE & OSS Ratchets
- **Max 2 identical-error retries** before pivoting. Prove bugfixes Red→Green + 1-line mutation check; NEVER delete/skip/weaken test assertions (`check_gate.py --check-diff-integrity`).
- **6-Gate DONE:** G1 User-Story AC & OpenSpec/Spec parity · G2 `check_gate.py --strict-all` (`openspec`, `ruff`, `ast-grep`, `impeccable`, `oxlint`) + `doctor` · G3 Real user-flow tests + ratchets · G4 Live 3-viewport E2E + `impeccable detect <url>` + 0 backend/console errors · G5 Non-adjudicated clean-context/cross-model 2-axis audit · G6 `cleanup` (log receipt in `docs/OPS_RECEIPTS.md` first!) + 2-Layer Plain-Language + `visual-explainer` handoff.
- Encode recurring mistakes into `harness/rules/*.yml` (`ast-grep`), `ruff`, or tests — never `AGENTS.md` prose bloat.

## 6. System-of-Record Pointers (4-Bucket Anti-Amnesia Layout)
- Harness & Toolkit: `harness/README.md` · `harness/TOOLKIT_RADAR.md`
- Living Specs & Changes (`OpenSpec`): `openspec/specs/` · `openspec/changes/` · `openspec/changes/archive/`
- Session State & Receipts: `docs/HANDOFF.md` (`<=35` lines, overwrite-in-place) · `docs/OPS_RECEIPTS.md` · `docs/feature_list.json` · `docs/PROGRESS.md` · `docs/DECISIONS_NEEDED.md`
