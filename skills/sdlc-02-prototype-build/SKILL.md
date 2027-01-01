---
name: sdlc-02-prototype-build
description: >-
  SDLC Phase 2 (v4.0): Walking Skeleton & ~20% Live Preview, Pre-Code Visual Directions,
  Unified MIT Registries, Zero Hollow-Core Wiring, Seam-First TDD, and `<3s` Inner Gate.
---

# Phase 2: Walking Skeleton, ~20% Live Preview & Zero-Slop Vertical Build

Build in verifiable vertical slices using real community UI primitives and production seams — never silent 30-minute black-box runs or Potemkin demo shells.

## 1. Slice 1 Walking Skeleton & Checkpoint 2 Early Live Preview (~20%)
- **End-to-End Slice 1 First:** Wire one thin real path across DB/Migration → Service/Queue → API/Auth → `src/components/ui/*` App Shell → passing test before Slices 2..N.
- **Pre-Code Interactive HTML Preview / Visual Canvas Directions (Interactive Mode Only):** For new UIs or major redesigns (skip in `/goal`), present **2–3 distinct layout/density directions** on 1 core screen via a **Pre-Code Interactive HTML Preview** or free canvas (`Subframe` MCP) for `<2m` sign-off — **strictly styled in the project's `DESIGN.md` tokens** (never let tool presets hijack brand colors).
- **Checkpoint 2 (~20% Progress):** Start local preview (`IsDaemon=true`), capture Desktop (`1440×900`/`1366×768`) + Mobile (`390×844`) PNGs, run `python -B harness/tools/check_gate.py --root . --url http://127.0.0.1:<port>`, and verify pixels + `0` `impeccable` errors before scaling out.
- **Zero Hollow-Core Adapters & Container Parity (`ast-grep` enforced):** Production adapters NEVER inherit `Demo*`/`Mock*`/`Sandbox*` (`py-potemkin-demo-subclass`), NEVER discard WebSocket binary bytes (`py-ws-discarded-bytes`), and NEVER catch `Exception` to return silent fakes (`py-silent-fallback-in-adapter`). Test Day-0/Existing/Day-N auth states and bundle Unicode fonts + `/healthz` in containers.

## 2. UI Craft Floor & Domain-Matched Surfaces (`impeccable` + Single System)
- **Unified Component System:** Read `DESIGN.md` before every UI edit. Compose all routes on one Base Shell (`@base-ui/react`/`shadcn/ui` + MIT registries `cosscom/ui`, `Kibo UI`, `diceui`, `prompt-kit`/`assistant-ui`, `motion` in `<MotionConfig reducedMotion="user">`). Note `@base-ui` `<Tabs.Tab>` uses `aria-selected:`/`data-active:`, NEVER `data-[selected]:`.
- **Surfaces, Brand Accent & Chrome Discipline:** Use locked `DESIGN.md` surface tokens (never cold monochrome defaults, empty KPI card-soup, raw `<select>`/`<input type="file">`, `border-l-4` stripes, or `>=3` nested boxes). Enforce **Chrome vs. Signal Color** and `brand_accent_map` (consistent primary CTA/toggle/progress color; monochrome chrome icons; semantic color ONLY on real alerts). Keep `depth_strategy`, `4/8/16/24/32/48px` spacing, `60/30/10` budget, `whitespace-nowrap` badges, and component measurements locked across sessions.
- **Typography, Loading-vs-Empty & Zero Raw Markup:** Readable type (`impeccable` blocks `<12px`), contrast ≥4.5:1, `tabular-nums`, quieter labels vs. bold values, zero dev-jargon (`HITL`, `@thread.v2`, `.env Pluggable`). Gate empty states strictly on settled queries (NEVER flash `"No items yet"` / `"N/A"` during loading!); parse inline Markdown/XML cleanly so raw syntax never renders verbatim.
- **Visual Self-Check (`Squint & Grayscale Test` + `Krug Trunk Test`):** Verify 1st→2nd→3rd focal hierarchy reads when squinted/desaturated, `<=3` steps to value, zero clipped controls at `1366×768` & `390×844`, and all 5 UI states styled without apology prose.
- **Search, Queue & Error-Copy Fidelity:** Normalize diacritics (`NFD` + `đ→d`) and match name + `ID`/slug; show live `queue_ahead` on queued jobs; verify onboarding/error copy against backend validators.
- **Race-Free, Flicker-Free Master-Detail:** Derive `activeTab` **synchronously during render** against applicable tabs, reset stale detail state synchronously on entity switch, guard async fetches with `AbortController` or sequence IDs, key entity sub-panels by ID, use keyboard-accessible `<button>` triggers, and omit empty `...` menus.

## 3. Seam-First TDD & Fast `<3s` Inner Loop
- **Public Seams Only:** Test real HTTP routes, services, and isolated real DBs; mock ONLY external 3rd-party network boundaries (`respx`/`MSW`/loopback fake).
- **Red→Green + 1-Line Mutation Check:** Prove bugfix tests fail before fix, pass after, and fail if reverted (`--check-diff-integrity` blocks deleted assertions/`.skip`).
- **Atomic Batches + `<3s` Gate:** Edit coupled files in 1 parallel turn; run quiet test reporters + `check_gate.py --fast`; `/simplify` pass keeping files ≤600 lines, CC ≤15, slice diff ≤400 LOC.

## 4. Subagent Delegation & Overwrite-in-Place State
- Pass ONLY file paths (`openspec/changes/<slug>/`, `docs/<SPEC>.md`, `docs/HANDOFF.md`, `target_files`) to subagents; parallel writers use isolated `Workspace="share"` / `git worktree` + separate ports/DBs.
- Check off `tasks.md`, update `docs/feature_list.json` only after tests pass, keep `docs/PROGRESS.md` ≤25 lines, and overwrite 5-section `docs/HANDOFF.md` (≤35 lines) before `~60%` context.
