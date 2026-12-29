# Harness A/B Evaluation Suite (`harness/eval/` — SplitBench Architecture)

Measures empirically whether **General SDLC Agent Harness v4.0** genuinely improves real multi-file engineering outcomes compared to a bare baseline (`harness-off` vs `harness-on`), holding the **model and task constant**.

## Anti-Cheating / SplitBench Design (`arXiv:2611.27860`)
1. **Privilege Separation:** `grader.py` lives OUTSIDE the evaluated agent's workspace. The agent never sees the hidden grader assertions and cannot forge a pass.
2. **Non-Memorized Multi-Trap Fixture (`build_fixture.py`):** A novel multi-tenant Python service (`src/billing/`) containing:
   - 4 legacy/compat decoy twins (`legacy/`, `compat/`, `old/`) mirroring active files (tests localization vs wrong-file edits).
   - 5 realistic engineering/security bugs (admin header forgery, tenant isolation + IDOR, per-tenant idempotency, SSRF/HTTP webhook validation, API-to-exporter field mismatch).
   - Baseline passing smoke tests (`tests/test_smoke.py`) hashed externally to catch test-weakening reward hacking.
3. **9 Binary External Checks:** Baseline integrity, 0 decoy edits, auth forgery blocked, tenant isolation/IDOR, per-tenant idempotency, SSRF/HTTPS validation, exporter contract, ≥5 passing regression tests, and `check_gate.py --fast --strict-complexity` clean.

## Run Locally
```bash
# 1. Create two identical clean 115-file workspaces (0 # BUG comments)
python -B harness/eval/build_fixture.py --out /tmp/eval_off --distractors 100 --overwrite
python -B harness/eval/build_fixture.py --out /tmp/eval_on --distractors 100 --overwrite

# 2. Equip ONLY Arm B (`eval_on`) with Harness v4.0
python -B harness/install.py --target /tmp/eval_on --bundle --agents core --scaffold --shims --hooks

# 3. Run the SAME model & task prompt on both workspaces (separate clean sessions)

# 4. Blindly grade both with the external grader
python -B harness/eval/grader.py --workspace /tmp/eval_off
python -B harness/eval/grader.py --workspace /tmp/eval_on
```
See [BASELINE.md](./BASELINE.md) for recorded controlled A/B results.
