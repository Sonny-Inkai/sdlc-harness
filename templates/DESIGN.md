---
name: "<Project Visual Identity>"
mode: "<operate | read | persuade | experience>"
archetype: "<ai-devops | b2b-ops-fintech | knowledge-workspace | consumer-editorial>"
canvas_temperature: "<warm-stone | cool-slate | neutral-paper | deep-graphite>"
depth_strategy: "<crisp-1px-border | tonal-surface | subtle-elevation>" # pick ONE; shadow-lg ONLY on floating overlays
layout_pattern: "<flat-table | split-master-detail | pipeline-handoff | stream-plus-command | canvas-outline | editorial-focal>"
visual_references:
  # Populate from 2-3 REAL inspected screenshots matching `archetype` (TOOLKIT_RADAR.md 1.A4) — NEVER default blindly to Linear!
  - product: "<Reference Product 1>"
    source: "<Mobbin | Refero | SaaSFrame | Kombai | Playwright live capture>"
    adopted: "<Exact UX/layout/density pattern borrowed>"
    rejected: "<Aesthetic/clutter trait explicitly rejected>"
  - product: "<Reference Product 2>"
    source: "<Component Gallery | FasterUI | Awwwards-mcp | dembrandt | Playwright live capture>"
    adopted: "<Exact interaction/hierarchy pattern borrowed>"
    rejected: "<Anti-pattern explicitly rejected>"
spacing_scale_px: [4, 8, 12, 16, 24, 32, 48]
color_budget: "60% neutral canvas / 30% secondary structure & borders / <=10% 1 brand accent + real semantic status"
chrome_color_policy: "Monochrome chrome icons (nav, sidebar, headers, ribbons) + 1 brand accent for primary CTA/active state + semantic color ONLY on live health/alerts (3rd-party logos in neutral frames)"
brand_accent_map:
  # Lock ONE primary interactive accent across ALL control families — zero split-brain Cobalt-vs-Black UIs!
  primary_cta: "brand_accent"
  toggles_radios_progress: "brand_accent"
  active_selection_focus: "brand_accent + brand_soft"
  neutral_secondary_controls: "fg_light / border_light"
colors:
  bg_light: "<domain-matched canvas hex/oklch>"
  surface_light: "<elevated card/panel hex/oklch>"
  sidebar_light: "<harmonized nav rail hex/oklch>"
  fg_light: "<primary ink hex/oklch (>=7:1 contrast)>"
  muted_light: "<secondary metadata hex/oklch (>=4.5:1 contrast)>"
  border_light: "<hairline structural border>"
  bg_dark: "<dark canvas hex/oklch>"
  surface_dark: "<dark elevated surface hex/oklch>"
  fg_dark: "<dark primary ink>"
  muted_dark: "<dark muted metadata>"
  border_dark: "<dark hairline border>"
  brand_accent: "<1 real chromatic brand accent derived from product/domain>"
  brand_soft: "<soft tint of brand_accent for active states/focus>"
  semantic:
    success: "<live healthy/verified status only>"
    warning: "<real attention/pending alert only>"
    danger: "<blocking error/destructive only>"
    info: "<informational/in-progress only>"
typography:
  display_font: "<Domain-matched heading font — e.g. Plus Jakarta Sans / Geist / Instrument Sans / Newsreader>"
  body_font: "<Domain-matched body font — e.g. Inter / Geist / IBM Plex Sans / DM Sans>"
  mono_font: "<JetBrains Mono | Geist Mono | IBM Plex Mono>"
  scale: "<Mode-matched scale — operate: 12/14/16/20-24px fixed rem | persuade: 14/16-18/28-56px display | read: 16-18px serif/sans prose>"
  tabular_nums: true
component_measurements:
  control_height: "<operate: 36px | persuade: 44px>"
  table_row_height: "<operate: 40px | compact: 36px>"
  card_padding: "<operate: 16px | persuade: 24px>"
  radius_card: "<mode-matched, e.g. 10px-12px>"
  radius_control: "<mode-matched, e.g. 8px>"
  radius_badge: "<mode-matched, e.g. 6px>"
layout:
  primary_nav_max_items: "<operate: 5-7 grouped | persuade: 4-5>"
  header_actions_max: "1 primary verb+noun CTA + 1 grouped secondary menu"
  steps_to_core_value_max: 3
  laptop_viewport_floor: "1366x768"
---

# DESIGN.md — Canonical Visual, Token, Depth & IA Contract

> Grounded in **real inspected product visuals** (`TOOLKIT_RADAR.md` Section `1.A4`) plus `google-labs-code/design.md`, `VoltAgent/official-design-md`, `pbakaus/impeccable`, `garrytan/gstack`, `wondelai/skills`, and `Dammyjay93/interface-design`.

## 1. Surface Mode, Archetype & 3-Thing Reading Order (`<=3` Steps-to-Value)
- **Mode & Archetype:** Route layout, typography scale, and materiality by actual domain archetype — never apply a generic cold-monochrome clone to every product.
- **3-Thing Above-the-Fold Hierarchy (`1366×768` & `1440×900`):** (1) `<Primary workspace/table/canvas>`, (2) `<Critical live health/alert>`, (3) `<Single primary verb+noun CTA>`.

## 2. Domain Information Blueprint (`KEEP / CUT / DRAWER`)
| Surface | KEEP Above-the-Fold (`<900px` 0-scroll) | CUT (Card-Soup, Template Slop & Apology Prose) | DRAWER / MODAL (Contextual On-Demand) |
| :--- | :--- | :--- | :--- |
| `<Primary Screen>` | `<100%-width primary workflow + compact 1-line status ribbon>` | `<Empty zero-value KPI card walls, decorative charts, duplicate CTAs, tutorial paragraphs>` | `<Deep logs, diffs, AI sidebars, settings filtered by entity type>` |

## 3. Interaction State Matrix (User-Visible Outcome, Zero Backend Jargon)
- **Loading:** Geometry-matched skeleton (NEVER flash `"No items yet"` / `"N/A"` before async queries resolve!) · **Empty:** Teaches purpose + 1 primary CTA · **Normal:** 1-flat-line rows · **Error:** Plain cause + specific fix · **Partial/Sealed:** Neutral lock/recorded badge (never fake `✅`).

## 4. Explicit Do's & Anti-Slop Bans
- **Grayscale-First & Squint Test + Chrome vs. Signal Color:** Hierarchy must read cleanly via spacing, weight, and quieter labels vs. bold values before color is added. Keep nav/sidebar/section chrome monochrome; bind `brand_accent` consistently via `brand_accent_map`; reserve semantic hues ONLY for live alerts/states (zero rainbow chrome icon clutter).
- **Anti-Card-Soup & Cross-Session Token Lock:** Never stack empty bordered cards that push work below the fold. Never expose unstyled native `<select>` / `<input type="file">`, raw XML/Markdown syntax, nested 4-sided boxes, `border-l-4` stripes, arbitrary `p-[19px]` spacing, or `overflow-x-auto` without `overflow-y-hidden`.
