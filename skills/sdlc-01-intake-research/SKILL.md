---
name: sdlc-01-intake-research
description: >-
  SDLC Phase 0-1 (v4.0): Live Social Pulse + GitHub/Docs Research, Visual Reference Ladder,
  Zero-NIH Reuse, User-Story AC Blueprint, Non-Stalling Q&A (`Ruling:` log), and Spec Freeze.
---

# Phase 0–1: Research, Visual Referencing, Reuse-First & User-Story Spec

Skip on **`S` (Surgical)** tasks. On **`M`/`L`** tasks (especially 1-sentence vague prompts), finish these 5 steps BEFORE writing app code.

## 1. Frontier Live Research (Anti-Bias, Anti-SEO, 2–3 Targeted Tools)
- Check `TOOLKIT_RADAR.md` (Section `0` + `1.A2`) & workspace `package.json`/`pyproject.toml`/`AGENTS.md` FIRST. Stay **unbiased by existing code/design**; filter out SEO/PR fluff and prefer primary code, independent benchmarks, and production reports. Pick **only 2–3 matching tools** (never fire overlapping search MCPs).
- **Code & Versioned Docs:** Check `TOOLKIT_RADAR.md` Section `1.A2`, then use **Context7** / `npx -y ctx7` (version-pinned docs), **GitHub MCP** / `gh api` (stars, `MIT`/`Apache-2.0` vs `AGPL`/`ee/`, `<90d` activity), **DeepWiki** (repo architecture), and **Grep.app** (`1M+` public repo patterns).
- **Web Benchmarks & Social Pulse:** Use **Parallel** / **Exa** MCP (or Web Search) for independent benchmarks & engineering post-mortems, plus **`last30days`** (HN/GitHub/YouTube + Reddit/X) / **`agent-reach`** for 30-day practitioner feedback. Fallback HTTPS: GitHub REST, `<docs>/llms.txt`, `https://r.jina.ai/<url>`. Offline → write `UNVERIFIED (offline)`.
- **Standalone Research Mode (`Research-Only`):** If the request is pure architecture/tech/audit research (not building features), skip Steps 2–5 and return a concise cited brief: *(1) Frontier Standards & Hype vs. Production*, *(2) Trade-offs*, *(3) Concrete Recommendation*.
- **Install Policy:** Ephemeral read-only runners (`npx -y`, `uvx`) are allowed; permanent installs require a 1-line user-approved command (**NEVER `curl | bash`**).

## 2. Two-Layer UI & Reuse Architecture (Information Design ≠ Visual System)
- **Layer A — Surface Mode & `3-Thing` IA Law (`TOOLKIT_RADAR.md` Section `1.A4`):**
  - Classify Surface Mode (`Operate | Read` vs `Persuade | Experience`) AND **Domain Archetype** (*AI/DevOps*, *B2B Ops/Fintech*, *Knowledge Workspace*, *Consumer/Editorial*) — never default blindly to Linear.
  - Inspect **2–3 real domain-matched screenshots** via the Visual Reference Ladder (Paid MCP → Free galleries/MCPs `SaaSFrame`/`Kombai`/`Component Gallery`/`FasterUI`/`Awwwards-mcp`/`dembrandt` → Playwright live vision captures via `read_file`). Lock **1st → 2nd → 3rd** reading order, **`<=3` steps to core value**, and cut apology prose (*Krug's Law*).
  - **Anti-Card-Soup & `KEEP / CUT / DRAWER`:** Pick the right layout (*Flat Table*, *Split Master-Detail*, *Pipeline/Handoff*, *Stream + Command*, *Canvas Outline*, *Editorial Focal*) — ban zero-value KPI card walls pushing primary work below `<900px`. Decide `KEEP ABOVE THE FOLD`, `CUT` (empty tiles, duplicate CTAs, `+65`/hardcoded template slop), and `DRAWER` (logs, diffs, AI sidebars).
  - **Single-Fact & Anti-Crowding Layout Law:** Render each status/title/alert ONCE; keep primary tables 100% width so rows stay **1 flat line**; collapse idle panels into a 1-row ribbon; cap header controls at **`1 primary CTA + 1 grouped secondary menu`**.
  - **Context-Aware Inspection Law:** Dynamically filter drawer tabs and row `...` menus to only what applies to the selected entity's type/state (zero dead blank tabs or empty popovers).
  - **Truthful State Signifiers & Unmerged Metrics Law:** Never render green `✅` on sealed, redacted, unconfigured, or pending items; keep summary and detail math synchronized from one canonical selector; never lump distinct metric sources into one column.
- **Layer B — Decoupled Visual Identity & `DESIGN.md` Grounding:**
  - **Grayscale-First, `60/30/10` Budget & Single Depth Strategy:** Establish hierarchy via spacing (`4/8/16/24/32/48px`), weight, and quieter labels vs. bold values BEFORE color.
  - **Chrome vs. Signal Color & `brand_accent_map`:** Keep nav/sidebar/header chrome monochrome; bind **1 brand accent** consistently across primary CTAs, toggles, radios, focus, and progress bars (zero split-brain CTA colors or rainbow chrome clutter); use semantic hues ONLY on real alerts/health.
  - Lock ONE Base Shell & `DESIGN.md` from `TOOLKIT_RADAR.md` Section `1.A3` + `1.A4` (never stack style engines). Fetch `.tsx` patterns via GitHub MCP ONLY from `MIT`/`Apache-2.0` repos (`1.A` / `1.A2`; layout-only study on `AGPL`/`ee/`). Justify custom >80 LOC widgets in 1 line.

## 3. Vague Prompt → User-Story AC & Production Architecture
- Write 4–8 plain-language falsifiable **User-Story ACs (`AC-1..N`)** with zero internal function names + explicit `Out of Scope`.
- Specify real tenant-isolated auth/RBAC (`effective_data_user_id`), background jobs (timeouts/retries/idempotency), DB migrations, neutral provider adapters (zero forced vendor branding), and all 5 UI states (`Loading` skeleton, `Empty`, `Normal`, `Error`, `Success`).
- **3-State Auth/Cutover Matrix (when auth/deploy is in scope):** (1) **Day-0 Bootstrap** (CLI/env/token-gated admin; public signup NEVER auto-grants `admin`), (2) **Existing Users Cutover** (default `Sign In` + migration), (3) **Day-N Onboarding & Flag Parity** (hide signup across UI, REST, OAuth when disabled).

## 4. Smart Q&A (Zero Stalling) & Checkpoint 1
- **Interactive:** Share Checkpoint 1 (≤8 plain lines: screens, reused OSS primitives, runtime, `AC-1..N`). Ask ≤1–3 multiple-choice questions ONLY on true product-policy forks, marking `➡️ Recommended default`.
- **Unattended (`/goal`, `HARNESS_UNATTENDED=1`):** NEVER call `ask_question`. Self-interview grey areas and log `Ruling: <choice> — <why> — <cost>` in `docs/DECISIONS_NEEDED.md`.

## 5. Scoped Freeze Artifacts
1. `docs/<feature>_SPEC.md` (≤2 pages): **3-line `Research Receipt`**, **`Visual Reference Receipt`** (2–3 inspected apps: `Adopted` vs `Rejected`), `KEEP/CUT` + `Out of Scope`, `AC-1..N`, Architecture + 3-State Auth, 5 UI states.
2. `docs/feature_list.json`: Set `target_url`, map every prompt clause to `deliverables` (`D-001..N`, `env: local|live`), start `F-001` = Walking Skeleton + Live Preview.
3. **OpenSpec (`@fission-ai/openspec` v2.3+ on multi-session `M`/`L`):** `openspec init --tools "antigravity,claude,codex" --scope project --no-animation`, `openspec new change <slug>`, verify `0` errors with `openspec validate --all --strict --no-interactive`.
