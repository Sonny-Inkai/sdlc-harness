# HANDOFF.md — Structured Session Handoff (Overwrite-in-Place ≤ 35 Lines)

> **Stale-Memory Guard:** Always re-verify live `git status`, DB rows, and running processes before trusting cached lines below. Overwrite in place before context compaction (`~60%` / 40+ tool steps) or session end — NEVER append a diary.

## 1. Active Spec & Runtime State (`YYYY-MM-DD`)
- **Living specs:** `openspec/specs/` · **Active change:** `openspec/changes/<slug>/` (`tasks.md`: `X/Y` done)
- **Live services / URLs:** `<url / port / daemon health>`

## 2. Git Working-Tree Snapshot
- `<repo-or-branch>`: `HEAD=<sha>`, `dirty=<count>`

## 3. Verified & Closed (Do NOT Re-Run Unless Invalidated — see `docs/OPS_RECEIPTS.md`)
- `<Receipt-ID>`: `<what passed + quantitative metric + exact SHA>`

## 4. Next Exact Actions (Ordered)
1. `<next concrete slice or ops step>`
2. `<follow-up verification command>`

## 5. Active Traps & Rulings
- `<non-obvious constraint, file ownership note, or link to docs/DECISIONS_NEEDED.md>`
