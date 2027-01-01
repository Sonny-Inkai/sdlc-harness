---
name: "<Project Visual Identity>"
mode: "operate" # operate | read | persuade | experience
single_reference: "<ONE real reference system from VoltAgent/official-design-md or awesome-design-md, e.g. Vercel Geist / Linear / Stripe>"
depth_strategy: "crisp-1px-border" # crisp-1px-border | tonal-surface | subtle-elevation (pick ONE; shadow-lg ONLY on floating overlays)
spacing_scale_px: [4, 8, 12, 16, 24, 32, 48]
color_budget: "60% neutral canvas / 30% secondary structure & borders / <=10% semantic status & primary CTA"
colors:
  bg_light: "#FFFFFF"
  surface_light: "#F8FAFC"
  fg_light: "#0F172A"
  muted_light: "#64748B"
  border_light: "#E2E8F0"
  bg_dark: "#09090B"
  surface_dark: "#18181B"
  fg_dark: "#FAFAFA"
  muted_dark: "#A1A1AA"
  border_dark: "rgba(255, 255, 255, 0.10)"
  accent: "#0F172A"
  semantic:
    success: "#10B981"
    warning: "#F59E0B"
    danger: "#EF4444"
    info: "#2563EB"
typography:
  body_font: "'Inter Variable', 'Inter', system-ui, sans-serif"
  mono_font: "'JetBrains Mono', ui-monospace, monospace"
  scale: "12px metadata/badges · 14px dense body/tables · 16px section titles · 20px-24px page/KPI titles (fixed rem in Operate mode)"
  tabular_nums: true
component_measurements:
  control_height: "36px"
  table_row_height: "40px"
  card_padding: "16px"
  radius_card: "10px"
  radius_control: "8px"
  radius_badge: "6px"
  mobile_touch_target_min: "44pt iOS / 48dp Android"
layout:
  primary_nav_max_items: 5
  header_actions_max: "1 primary verb+noun CTA + 1 grouped secondary menu"
  steps_to_core_value_max: 3
  laptop_viewport_floor: "1366x768"
---

# DESIGN.md — Canonical Visual, Token, Depth & IA Contract

> Distilled from `google-labs-code/design.md`, `VoltAgent/official-design-md`, `pbakaus/impeccable`, `garrytan/gstack`, `wondelai/skills` (`refactoring-ui` + `ux-heuristics`), and `Dammyjay93/interface-design`.

## 1. Surface Mode, 3-Thing Reading Order & `<=3` Steps-to-Value
- **Mode (`operate` | `read` | `persuade` | `experience`):** On `operate`/`read`, optimize scanability, fixed `rem` type, and grayscale-first restraint; on `persuade`/`experience`, lead with 1 focal claim + adjacent proof + risk-reversal.
- **3-Thing Above-the-Fold Hierarchy (`1366×768` & `1440×900`):** (1) `<Primary table/canvas>`, (2) `<Critical live health/alert>`, (3) `<Single primary verb+noun CTA>`.

## 2. Domain Information Blueprint (`KEEP / CUT / DRAWER`)
| Surface | KEEP Above-the-Fold (`<900px` 0-scroll) | CUT (Template Slop & Apology Prose) | DRAWER / MODAL (Contextual On-Demand) |
| :--- | :--- | :--- | :--- |
| `<Primary Screen>` | `<100%-width flat table/canvas + 1-line status>` | `<Decorative charts, +sales prefixes, duplicate CTAs, tutorial paragraphs>` | `<Deep logs, diffs, settings, filtered dynamically by entity type>` |

## 3. Interaction State Matrix (User-Visible Outcome, Zero Backend Jargon)
- **Loading:** Skeleton matching layout geometry · **Empty:** Teaches purpose + 1 primary CTA · **Normal:** 1-flat-line rows · **Error:** Plain cause + specific fix · **Partial/Sealed:** Neutral lock/recorded badge (never fake `✅`).

## 4. Explicit Do's & Anti-Slop Bans
- **Grayscale-First & Squint Test:** Hierarchy must work via spacing, font weight, and quieter labels vs. bold values before color is applied; harmonize sidebar background with canvas.
- **Cross-Session Token Lock:** Reuse `component_measurements` and semantic tokens above — NEVER invent `p-[19px]` spacing, raw Tailwind `*-500` hexes, nested cards, `border-l-4` stripes, purple-blue gradients, `color-mix(in srgb, oklch(... none))`, or `overflow-x-auto` without `overflow-y-hidden`.
- **Mobile Native Ergonomics (iOS / Android 16 Edge-to-Edge):** Use `react-native-safe-area-context` (`useSafeAreaInsets`), native `formSheet` sheets over fake web `<Modal>` `"X"` boxes, 1 vertical scroll owner (`ScrollView` OR `FlashList` v2, never nested), sticky primary CTAs kept visible above open software keyboards (`KeyboardStickyView` or hide-on-keyboard), `>=44pt`/`48dp` `Pressable` hit targets, and `flex: 1, minWidth: 0` rows that wrap cleanly at `200%` OS font scale without fixed-height clipping.
