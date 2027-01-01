---
name: sdlc-00-router
description: >-
  Zero-NIH, community-standard SDLC Harness router (v4.0). Adaptive by task size (S/M-Quick/M/L)
  and model tier (micro/strict/lean): wires real OSS tools (`impeccable`, `ast-grep`, `ruff`,
  `oxlint`, `playwright`, `Maestro`, `MCPJam`, `visual-explainer`, `crit`), verbatim `deliverables`
  & post-deploy `--canary-url` gates, unattended `/goal` anti-stall, and 2-Layer Plain Handoff.
---

# SDLC Harness Router (v4.0 · Zero-NIH Community Standard)

Turn even a 1-sentence vague prompt into a **real, production-grade, non-slop product** by reusing top-rated community OSS tools/registries instead of inventing custom scripts or UI widgets. Load **only** the phase skill needed right now.

## Step 0 — Classify Task Size FIRST (Proportional Speed & Token Discipline)
- **`Research-Only` (Architecture, Tech Stack, Audit, or Best-Practice Research — no code edit):** Run **only** `sdlc-01-intake-research` Step 1 (`Parallel`/`Exa` + `GitHub`/`DeepWiki`/`Grep.app`/`Context7` + `last30days`; 2–3 targeted tools, unbiased, no SEO fluff) and return a concise cited brief (skip Steps 2–5, Spec, and `feature_list.json`).
- **`S` (Surgical — ≤3 files, clear bug/copy/style tweak, no IA/schema change):**
  - **HARD FAST-PATH (`<60–90s`):** **DO NOT** read `sdlc-01..04`, **DO NOT** write Spec/`OpenSpec`/`HANDOFF.md`/`PROGRESS.md`/`feature_list.json`, **DO NOT** spawn subagents!
  - Edit in 1 atomic batch → run targeted test/typecheck + `python -B harness/tools/check_gate.py --root . --fast`. Done!
- **`M-Quick` (1 screen / focused endpoint, clear scope, no new stack):** Reuse existing `src/components/ui/*` primitives → atomic batch edit → single-route Playwright check + `python -B harness/tools/check_gate.py --root . --strict-ui`.
- **`M` (New Feature / Full Surface / Vague or Multi-Clause Request):** Phase 1 (Frontier research: `Parallel`/`Exa` + `GitHub`/`DeepWiki`/`Grep.app`/`Context7` + `last30days` → User-Story AC + verbatim `deliverables` + `KEEP/CUT` + `Out of Scope` → **Checkpoint 1** ≤8-line Blueprint) → Phase 2 (**Checkpoint 2** Slice-1 live preview daemon at ~20%) → Phase 3 (`check_gate.py --strict-all --url <local>`, plus `--canary-url <https://target>` when deployed + E2E + Clean-Context Gate 5).
- **`L` (Greenfield Product / Multi-Module Redesign / Prod Deploy / `/goal` Run):** Full Phase 1 (`DESIGN.md` + Production Architecture + `feature_list.json` with verbatim `deliverables` & `target_url`) → Checkpoint 1 (or unattended `Ruling:` self-interview when `HARNESS_UNATTENDED=1`) → vertical slices (`<40` steps, file-pointer subagent briefs) with Checkpoint 2 live preview at ~20% → Gates 4–6 (including live `--canary-url` verification; `hook_engine.py` `Stop` blocks unverified deliverables or mocked live evidence).

## Step 1 — Select Model-Tier Profile (`micro` / `strict` / `lean`)
- **`micro`** *(small/local/fast models)*: Pin exact `target_files` & `expected_artifacts`; **1 slice per fresh context**; pass file-pointer briefs (`Spec path + AC IDs`, never chat history); hooks ON; escalate after 2 identical failures.
- **`strict`** *(mid-tier)*: Seam-level failing test first; 1 slice per fresh context; OSS `check_gate.py` every slice + clean-context review on Slice 1 & auth/DB/payment slices.
- **`lean`** *(frontier)*: Scripted bulk inspection, atomic multi-file batches, quiet test reporters, OSS `check_gate.py` per slice, **1 consolidated Dual-Axis Gate 5** before ship.

## Step 2 — Route to the Needed Sibling Skill (`M` / `L` only — skip on `S`!)
1. **Standalone deep research / vague prompt / new app / choosing OSS stack** → `sdlc-01-intake-research`
2. **Walking Skeleton, ~20% live preview, UI craft & vertical-slice build** → `sdlc-02-prototype-build`
3. **Real user-flow E2E, `impeccable` DOM scan, clean-context/cross-model red-team** → `sdlc-03-whitebox-audit`
4. **Promoting bugs into `ast-grep`/`ruff`/hook/test ratchets, `OpenSpec` archiving & Anti-Amnesia hygiene** → `sdlc-04-ratchet-compound`

## Step 3 — Universal Zero-NIH Guardrails
- **4-Bucket Anti-Amnesia Discipline (`M`/`L` Multi-Session & Brownfield):** Re-ground from `openspec/` (`specs/` + active `changes/<slug>/tasks.md`), `docs/HANDOFF.md` (`<=35` lines), and `docs/OPS_RECEIPTS.md` first — always re-verifying live `git`/DB/process state (Stale-Memory Guard) and archiving completed deltas via `openspec archive -y <slug>`.
- **Reuse-First (Zero NIH):** Existing workspace primitive → installed dep → permissive GitHub OSS clone/fork or official `shadcn`/`@base-ui`/`coss` registry → custom code ONLY as last resort. Consult `harness/TOOLKIT_RADAR.md` (replace Golden Stack only when ≥3/5 objective criteria win).
- **Smart User Q&A & Unattended `/goal` Anti-Stall:** Auto-decide ~98% reversible technical choices via house ADRs (`Ruling: <choice> — <why> — <cost if wrong>` in `docs/DECISIONS_NEEDED.md`). Under `HARNESS_UNATTENDED=1`, `hook_engine.py` blocks `ask_question` so overnight runs never stall; hard-stop ONLY on 3 True One-Way Doors (irreversible prod/money/data side effects, unmockable live secret, core legal/pricing policy).
- **Proportional 3-Speed Handoff (Zero Review Tax, `<400 words`):** Keep preview servers running via `IsDaemon=true`. Scale end-of-session proof to task size (`S`: `<5s` 5-line plain receipt only, 0 browser/report ceremony; `M`: piggyback on the single Playwright E2E run via `test.step` + `testInfo.attach` + `trace: "retain-on-failure"` → gitignored `test-results/storyboard/WALKTHROUGH.md` + native IDE slide walkthrough artifact or `gh pr --attach`, **NEVER** raw Base64 `docs/*.html`; `L`: add `docs/LAST_HANDOFF.html` via `visual-explainer` / `crit`). Format Layer 1 in 3 concise plain-language blocks (*Summary & Live URL* · *Evidence* · *Merge Danger: Door + Blast Radius + Honest Limits*) and tuck raw CLI logs into `<details>`.
