---
name: sdlc-03-whitebox-audit
description: >-
  SDLC Phase 3 (v4.0): Multi-Surface E2E (`@playwright/test`, `Maestro`, `MCPJam`),
  Live `impeccable detect <url>`, Clean-Context/Cross-Model 2-Axis Red-Team, and 2-Layer Handoff.
---

# Phase 3: Real User-Flow E2E, Live `impeccable` Scan & 2-Axis Red-Team

Never trust self-reported "all tests pass" or mock-only unit tests. Verify actual `AC-1..N` across UI, API, DB, logs, and an independent clean-context critic.

## 1. Real User-Story E2E Verification by Surface (Gate 4)
1. **Web (`@playwright/test`, `retries: 0`, fail on `0 tests`):**
   - Run real journeys with seeded data across **`1440×900` (Light + Dark)**, **`1366×768` (Laptop)**, and **`390×844` (Mobile)**.
   - **Full-Chain (`UI → API → DB → Logs`):** Drive accessible locators, verify UI + HTTP + persisted DB rows, and assert `0` backend tracebacks or browser `console.error`/`pageerror`.
   - **Live Scan + Computed-DOM Geometry + Storyboard:** Run `python -B harness/tools/check_gate.py --root . --url http://127.0.0.1:<port> --strict-all --require-all-verified --require-storyboard` (add `--changed-only` on brownfield). Assert `overflowX <= 1`, `0` `clippedInteractive` controls, `0` `wrappedPills` / `wrappedTablists` / `deepNestedBorders` (`playwright-smoke.spec.ts`), `trace: "retain-on-failure"`, and gitignored `test-results/storyboard/WALKTHROUGH.md` (never Base64 `docs/*.html`).
   - **3rd-Party APIs (`G4-Local`):** Intercept ONLY at HTTP/OAuth loopback (`MSW`/`respx`/fake server) for 0 quota burn.
   - **Post-Deploy Canary (`G4-Canary` when `target_url` is set):** Local mocks NEVER substitute for live verification. Run `check_gate.py --strict-all --require-all-verified --canary-url <https://domain>` + real browser smoke on the live domain; log durable receipts + `Invalidated-If` in `docs/OPS_RECEIPTS.md` before cleaning temp data (`diff_guard.py` + `Stop` hook block `localhost`/`fake_*` evidence on `"live"` deliverables).
2. **Mobile:** Expo/RN → **`Maestro`**; Flutter → **`Patrol`** or `Maestro` with `Semantics`.
3. **MCP / AI Agents:** `@modelcontextprotocol/conformance` (`dns-rebinding-protection` / `GHSA-w48q-cv73-mx4w`), `@mcpjam/inspector`, RBAC parity, and multi-turn trajectory evals.
4. **Property, Fuzz & Mutation (Gate 3):** `Hypothesis`/`fast-check` + `Schemathesis` (0 HTTP 500s) + `scripts/mutation_check.py` on auth/tenant/billing branches.

## 2. Non-Adjudicated Clean-Context / Cross-Model Red-Team (Gate 5 — Mandatory on `M`/`L`)
- **Isolation:** Run opposite-model CLI (`codex exec` / `claude -p`) when installed, else spawn a fresh `research` subagent with ZERO author chat history.
- **Inputs:** Verbatim user prompt, `docs/<feature>_SPEC.md`, `DESIGN.md`, `openspec/changes/<slug>/`, `docs/OPS_RECEIPTS.md`, `docs/feature_list.json`, `git diff`, live URL, and 3-viewport PNGs (`1440`, `1366`, `390`).
- **Axis A — `Product Information Design, Visual Unity & Anti-Slop UX`:** Reviewer opens every `.png` via `read_file` and **`FAIL`s** on any of:
  - **Above-the-Fold & Card-Soup:** Empty/zero-value KPI cards or tall banners pushing primary workflows/CTAs below `900px`/`768px`, or clipped controls/tabs on `1366px`/`390px`.
  - **Template Slop, Single-Fact & Jargon:** Single-Fact violations, multi-line wrapped badge/chip soup, fixed dead/empty tabs, empty `...` row popovers, raw `<select>`/`<input type="file">`, raw XML/Markdown syntax, or internal jargon (`HITL`, `@thread.v2`).
  - **Truthfulness & Async States:** Any false-positive green `✅` on unconfigured/sealed/pending items, loading-state flashes of `"No items yet"`/`"N/A"`, metric contradictions across screens, broken accentless/`ID` queries, or error copy contradicting backend validators.
  - **Visual Craft & Anti-Bias:** Fails **Squint & Grayscale Test** or **Krug Trunk Test**, split-brain primary CTA colors violating `brand_accent_map`, **rainbow chrome icon clutter**, `border-l-4` stripes, missing **`Visual Reference Receipt`** from 2–3 domain-matched apps in `DESIGN.md`, or failed live-domain `AC`/`D-001..N` proof.
- **Axis B — `Production Architecture, 3-State Auth & Real-Core`:** Tenant isolation, 3-State Auth/Cutover (`Day-0`/`Existing`/`Day-N`), RBAC parity, zero hollow-core Demo subclasses or discarded streams, DB migrations, error/retry boundaries, and non-vacuous tests.
- **Non-Adjudication Rule:** Author is FORBIDDEN from arguing away any `FAIL` in prose — fix code, re-verify tests + gates, and re-audit until both axes `PASS`.

## 3. 6-Gate Binary DONE & 2-Layer Plain-Language Handoff (Gate 6)
All 6 gates (`G1`–`G6`) MUST pass; confirm live daemon HTTP 200 before printing any local URL.
- **Layer 1 (Top of chat, user's language, ZERO CLI jargon, `<=400 words`):** (1) Summary & Live URL (`<=3` sentences), (2) Visual/Behavioral Evidence (Playwright captures / Red→Green receipt), (3) Merge Safety & Honest Limits (`Standards` & `Spec` verdicts).
- **Layer 2 (`<details>`):** Exact commands, exit codes, Playwright report/trace commands, and optional `visual-explainer` / `crit` recap on `L` runs.
