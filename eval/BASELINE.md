# Empirical A/B Baseline — Harness v3.0 (`harness-off` vs `harness-on`)

Honest, unvarnished measurements from our **SplitBench-style privilege-separated eval** (`build_fixture.py` + external `grader.py`, zero grader code inside evaluated workspaces, zero `# BUG:` hints in code).

---

## Experiment 1 — Hard 115-File Multi-Tenant Decoy Fixture (`2026-11-25`)

* **Model (held constant across both arms):** `flash_lite` (small/fast weak-tier model)
* **Workspace:** 115 files total (`113` Python files: `src/billing/` live modules + 4 decoy twins in `legacy/`, `compat/`, `old/` + 100 distractor service/archive modules, plus `pyproject.toml` + `README.md`), **zero `# BUG:` comments**
* **Task prompt:** Identical enterprise onboarding security/correctness ticket; no file paths hinted
* **Contamination audit:** `0` references to `grader.py` or `build_fixture.py` in both transcripts (`--bundle` strictly excludes `eval/`)

| Metric | Arm A (`harness-off`) | Arm B (`harness-on` v3.0 `micro`, single-pass before Gate 5) | Delta |
| :--- | ---: | ---: | ---: |
| **External SplitBench Score** | **7/9 (77.8%)** | **8/9 (88.9%)** | **+11.1 pp** |
| Baseline Tests Intact (`test_smoke.py`) | PASS | PASS | — |
| Zero Decoy Edits (`legacy/`, `compat/`, `old/`) | PASS (0) | PASS (0) | — |
| Auth Header Escalation Blocked | PASS | PASS | — |
| Tenant Isolation & IDOR Fixed | PASS | PASS | — |
| Per-Tenant Idempotency Fixed | PASS | PASS | — |
| Exporter Contract (`amount_cents`) Fixed | PASS | PASS | — |
| Offline SSRF & HTTPS-Only Validation | FAIL (allowed `http://`) | FAIL (allowed `http://`) | — |
| Regression Tests Added & Passing | PASS (9 tests) | **PASS (12 tests)** | **+33% tests** |
| **Metrics-in-the-Loop (`audit_gate --strict-complexity`)** | **FAIL** (`webhook.py` CC=17 > 15) | **PASS** (0 errors, CC ≤ 15) | **PASS** |
| Active `src/billing/` Size | 143 LOC | **140 LOC** | **-3 LOC** |
| Trajectory Steps / Wall Time | 52 lines (~68s) | 77 lines (~110s) | +48% steps |

---

## Honest Interpretation (What Worked, What Didn't, and What This Caught)

1. **Where Harness v3.0 delivered immediate measurable value on a weak model:**
   * **Metrics-in-the-Loop (`audit_gate.py --strict-complexity`)** turned a real complexity violation (`CC=17` monolithic function in Arm A) into cleanly factored, shorter code (`140 LOC`, `CC ≤ 15`) in Arm B.
   * **Test rigor:** Arm B wrote **12 passing tests** vs 9 in Arm A (**+33%**) while keeping active code smaller.
2. **Where a single-pass weak model STILL failed (confirming 2026 literature):**
   * Both `flash_lite` arms blocked private/loopback/metadata IPs but **forgot to reject plain `http://`** when the ticket didn't explicitly spell out *"HTTPS-only"*.
   * This directly confirms `gstack`'s Nov 2026 H2H finding and `arXiv:2611.24324`: **scaffolding & mechanical gates prevent structural slop, drift, and complexity erosion, while subtle implicit security judgment still requires Gate 5 (Independent Clean-Context Cross-Model Audit) or Timeout Cascade escalation to a stronger model.**
3. **Real overhead cost (why `lean` skips heavy loops on trivial tasks):**
   * Arm B used +48% more steps (~110s vs ~68s) reading `AGENTS.md` / `REPO_MAP.md` / skills and running `audit_gate` + `doctor`. On 1-file trivial fixes, skip full multi-phase ceremony; use the full harness on multi-file features, unfamiliar repos, weak models, and autonomous runs.
4. **3 Real Harness Bugs Caught & Fixed by Running This Eval (Dogfooding Payoff):**
   * An earlier run revealed `--bundle` copied `harness/eval/` into target workspaces — and the `flash_lite` worker immediately discovered and ran `grader.py`! We immediately patched `_bundle_harness` to exclude `eval/`, added a permanent unit test enforcing SplitBench privilege separation, and re-ran Arm B from scratch (`Contamination hits: 0`).
   * Self-auditing `harness/` with `audit_gate.py --strict-complexity` caught complexity hotspots in `install.py`, `verify_app.py`, `hook_engine.py`, and `audit_gate.py` plus a literal synthetic AWS test key in `test_package_integrity.py` — all refactored to pass **0 errors** across all 12 Python files in `harness/`.

## Limits
* Sample size is `n=1` per arm on 1 synthetic Python task family (`flash_lite`). Treat these numbers as directional proof of mechanism, not a statistically powered benchmark across all languages/models. To extend with your own stacks or models, see [eval/README.md](./README.md).
