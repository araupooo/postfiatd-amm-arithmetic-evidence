# Postfiatd AMM arithmetic evidence pack

Pool creation and initial LP tokens, equal and single-asset
deposit and withdraw, effective-price modes, trading-fee voting,
auction-slot bidding, swap-in/swap-out arithmetic, rounding
directions, precision adjustment, and exact negative result codes
at a pinned commit.
Evidence: `evidence/2026-12-22-amm-arithmetic/` (REPORT.md,
INDEX.md, harness/model.py, scripts/verify-upstream-pin.sh,
unedited logs, MANIFEST.sha256, clean-clone transcript). CI:
harness, upstream pin, manifest, tamper detection, clean clone;
separate tamper-abort expected-failure workflow.
