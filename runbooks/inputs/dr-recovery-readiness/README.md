# Offline Finalize review fixture

All input values and identities here are synthetic. `expected.json` is the exact
report at `2026-11-19T02:00:00Z`, checked by `test_committed_sample_matches_expected_blocked_report`.
The CLI uses the current UTC time, so freshness and review time can differ.

`plan.json` pins the exact bytes of `manifest.json` and `finalize.json`.
Pass its separately calculated SHA256 to `scripts/dr_recovery_readiness.py` as
shown in `runbooks/operations/aws-dr-recovery-simulation.md`.
Every valid review remains BLOCKED/HOLD and preserves the replica FAIL and four
NOT_VERIFIED gates. This is neither operator approval nor evidence of provider state.
