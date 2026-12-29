---
name: sdlc-02-prototype-build
description: >-
  SDLC Phase 2 (v4.0): Slice-1 Walking Skeleton & ~20% Live Preview (`IsDaemon=true` + screenshot),
  Zero-NIH Registry Components (`shadcn`/`@base-ui`), Zero Hollow-Core Wiring, Seam-First TDD,
  `<3s` OSS Inner Gate (`check_gate.py --fast`), and Compact Context Hygiene.
---

# Phase 2: Walking Skeleton, ~20% Live Preview & Zero-Slop Vertical Build (v4.0)

Build in verifiable vertical slices using real community UI primitives and production-grade backend seams — never silent 30-minute black-box runs or Potemkin demo shells.

## 1. Slice 1 Walking Skeleton & Checkpoint 2 Early Live Preview (~20% Progress!)
- **End-to-End Slice 1 First:** Wire one thin real path across DB/Migration → Real Service/Queue/Stream → API/Auth → Real `src/components/ui/*` App Shell → Passing user-flow test before building Slices 2..N.
- **Pre-Code Interactive HTML Preview (Major UI Redesigns · Interactive Mode Only):** When simplifying or redesigning a cluttered existing UI (or when the user asks for a preview first; **skip** in unattended `/goal` mode), generate a single **self-contained interactive HTML preview artifact** (realistic representative data, clickable drawers/tabs, and an idle vs. active state toggle) for `<60s` layout sign-off **before editing production source files**.
- **Checkpoint 2 (~20% Progress — Mandatory on Web/UI Builds):** As soon as Slice 1 runs:
  1. Start the local server in the background (`IsDaemon=true`) so the URL is live immediately.
  2. Capture **1 Desktop (`1440×900` / `1366×768`) + 1 Mobile (`390×844`) screenshot** and run `python -B harness/tools/check_gate.py --root . --url http://127.0.0.1:<port>`.
  3. Show the user the live link + early preview (or keep rolling in unattended `/goal` mode after verifying pixels + 0 `impeccable` errors) so bad layout/IA is caught at minute 5, never minute 35!
- **Zero Hollow-Core Adapters & Container/Auth Parity (Enforced by `ast-grep` + Tests):**
  - Production adapters MUST talk to real transports/protocols — NEVER inherit from `Demo*`/`Mock*`/`Sandbox*` (`py-potemkin-demo-subclass`), NEVER `continue`-discard WebSocket binary bytes (`py-ws-discarded-bytes`), and NEVER catch `Exception` inside an adapter to return a silent fake fallback (`py-silent-fallback-in-adapter`).
  - When auth or Docker/server deploy is in scope, test Day-0 empty DB (0 public-admin escalation), existing-user `Sign In`, disabled-signup UI/API parity, and bundle required Unicode/Vietnamese/CJK fonts (`DejaVu`/`Noto`) + `/healthz` in container images.

## 2. UI Craft Floor, Anti-Cargo-Cult Layout & Local-First Gate (`impeccable` + Single OSS System)
- **Compose From 1 Unified Component System & Lock Tonal Surfaces Across Sessions:** Read `DESIGN.md` before every UI edit and build all routes on the same Base Shell primitives (`shadcn/ui` / `shadcn-admin` / `cosscom/ui` / `diceui`; note `@base-ui` `<Tabs.Tab>` uses `aria-selected:` / `data-active:`, NEVER `data-[selected]:`!). Separate subtle Light-mode canvas (`#F8FAFC`) from crisp `#FFFFFF` cards (never white-on-white wireframe soup or `>=3` nested `1px` boxes), use connected steppers & underline tabs over floating pill-button piles, keep badges `whitespace-nowrap` so rows stay 1 flat line, and hold strictly to `depth_strategy`, `4/8/16/24/32/48px` spacing scale, `60/30/10` semantic tokens, and component measurements!
- **Typography, Contrast & Domain-True Copy (Enforced by `impeccable detect` + `ast-grep`):**
  - Body/controls readable (`impeccable` blocks `<12px` `tiny-text`), WCAG AA contrast **≥4.5:1**, `tabular-nums` on all metrics, quieter labels vs. bold values, dynamic denominators from live counts (0 hardcoded demo limits), 1 canonical verb+noun CTA/search per action, zero hover-only controls, and zero dev-jargon tabs/badges (`.env Pluggable`, `Simulate Live Turn`, raw transport acronyms).
  - **Pre-Present Visual Checks (`Squint & Grayscale Test` + `Krug Trunk Test`):** Before finishing a screen, verify hierarchy (1st → 2nd → 3rd focal point) reads clearly when squinted/desaturated, orientation/search/back/undo are immediate in `<=3` steps to value, and all 5 user-visible states (`Loading`, `Empty`, `Normal`, `Error`, `Partial/Success`) are styled without instructional apology paragraphs.
  - **Search, Queue & Error-Copy Fidelity:** Normalize diacritics (`NFD` + `đ→d`) and match both display name and canonical `ID`/slug in search inputs; surface live `queue_ahead` counts on queued background jobs instead of static `"Waiting"` labels; verify every file path, CLI flag, and rule in UI onboarding/error messages against real backend validators.
- **Race-Free, Flicker-Free Master-Detail & Row Accessibility:** Derive `activeTab` **synchronously during render** against the selected entity's applicable tabs (never post-paint `useEffect` that flashes an empty tab), synchronously reset stale detail state on entity switch, guard async detail fetches with `AbortController` or a request-sequence ID, key entity-scoped sub-panels by entity ID, expose a keyboard-accessible `<button>` in the primary row cell (never mouse-only `<tr onClick>`), and omit row `...` menus when zero actions apply.

## 3. Seam-First TDD & Fast `<3s` Inner Loop (`mattpocock` + `Rust in the Loop`)
1. **Test Public Seams, Not Internal Mocks:** Write tests against real HTTP routes (`httpx`/`TestClient`), service interfaces, and isolated real SQLite WAL / Postgres test DBs. Mock ONLY external 3rd-party network boundaries (`respx` / `MSW` / loopback fake server).
2. **Red→Green + 1-Line Mutation Check on Bugfixes:** Prove the new test FAILS before your fix, PASSES after, and FAILS again if you revert the key line (`check_gate.py --check-diff-integrity` blocks net deleted test assertions or `.skip`).
3. **Atomic Batches + Quiet Reporters + `<3s` Warm Gate:** Edit coupled schema + backend + UI + test files in 1 parallel turn; run `pytest -q --tb=short` / `vitest run --reporter=dot` + `python -B harness/tools/check_gate.py --root . --fast`. Before finishing a slice, do a quick `/simplify` pass (keep files ≤600 lines, Python functions ≤15 CC, slice diff ≤400 LOC).

## 4. Token-Lean Subagent Delegation & Overwrite-in-Place Anti-Amnesia State (`obra/superpowers` + `OpenSpec`)
- **File-Pointer Subagent Briefs:** When delegating a slice to a subagent, pass ONLY file paths (`openspec/changes/<slug>/` or `docs/<SPEC>.md`, `docs/HANDOFF.md`, `AC-2..AC-3`, `target_files`) — NEVER paste conversation history. Parallel implementation subagents MUST use isolated `Workspace="share"` / `git worktree` + separate ports/DBs.
- **Compact Overwrite-in-Place Ledgers:** Check off `[x]` items in `openspec/changes/<slug>/tasks.md`, update `docs/feature_list.json` (`verified` only after tests pass), keep `docs/PROGRESS.md` **≤25 lines**, and overwrite 5-section `docs/HANDOFF.md` (**≤35 lines**, `harness/templates/HANDOFF.md`) before `~60%` context (40+ tool steps) or session end — never append narrative diaries.
