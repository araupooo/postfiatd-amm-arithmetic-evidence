# Index — 2026-12-22 AMM arithmetic: pool, LP tokens, deposit, withdraw, vote, bid, swap

Pinned postfiatd `0085a1ff885d6a446369cf73a4430f75af22be55`.
Every claim in REPORT.md maps to a pinned citation or a harness case
(`harness/model.py`, output in `logs/harness.json` / `logs/harness.log`).
AMMCore.h = `include/xrpl/protocol/AMMCore.h`;
AMMCore.cpp = `src/libxrpl/protocol/AMMCore.cpp`;
AMMHelpers.h = `src/xrpld/app/misc/AMMHelpers.h`;
AMMHelpers.cpp = `src/xrpld/app/misc/detail/AMMHelpers.cpp`;
AMMUtils.cpp = `src/xrpld/app/misc/detail/AMMUtils.cpp`;
AMMCreate.cpp / AMMDeposit.cpp / AMMWithdraw.cpp / AMMVote.cpp /
AMMBid.cpp / AMMDelete.cpp = `src/xrpld/app/tx/detail/AMMCreate.cpp` etc.;
AMMOffer.cpp = `src/xrpld/app/paths/detail/AMMOffer.cpp`;
AMMLiquidity.cpp = `src/xrpld/app/paths/detail/AMMLiquidity.cpp`;
TxFlags.h = `include/xrpl/protocol/TxFlags.h`;
TER.h = `include/xrpl/protocol/TER.h`.

| Claim | Source / case | Label |
|---|---|---|
| constants: fee threshold, slot, vote scales (F1) | AMMCore.h:31-45; constants | verified |
| sub-transaction flag values and masks (F1) | TxFlags.h:244-259; flag_constants | verified |
| getFee / feeMult / feeMultHalf (F1) | AMMCore.h:98-122; fee_conversions | verified |
| AMM enabled needs both amendments (F1) | AMMCore.cpp:129-134; amm_enabled_both_required | verified |
| invalid asset / pair / amount order (F1) | AMMCore.cpp:66-106; invalid_asset_amount_matrix | verified |
| create preflight order, fee cap equality (F2) | AMMCreate.cpp:41-72; create_preflight_order | verified |
| create preclaim negatives order (F2) | AMMCreate.cpp:82-208; create_preclaim_order | verified |
| creation fee is one owner reserve (F2) | AMMCreate.cpp:74-79 | documented-only |
| initial LP = sqrt(a*b), downward under fixAMMv1_3 (F2) | AMMHelpers.cpp:25-36; initial_lp_sqrt | verified |
| LP currency 0x03 + 19 hash bytes, minmax order (F2) | AMMCore.cpp:43-63; lp_currency_order_prefix | verified |
| creator vote/auction slot initialization (F2/F6) | AMMUtils.cpp:340-392; creator_initial_state | verified |
| deposit shape matrix (F3) | AMMDeposit.cpp:46-165; deposit_shape_matrix | verified |
| deposit preclaim empty/not-empty/frozen/unfunded (F3) | AMMDeposit.cpp:168-367; deposit_preclaim_negatives | verified |
| equal deposit by tokens proportion (F3) | AMMDeposit.cpp:645-692; equal_deposit_tokens_proportion | verified |
| equal deposit limiting side (F3) | AMMDeposit.cpp:721-795; equal_deposit_limit_sides | verified |
| deposit LP minimum tecAMM_FAILED (F3) | AMMDeposit.cpp:499-644; equal_deposit_lp_minimum | verified |
| single deposit equation 3 lpTokensOut (F3) | AMMHelpers.cpp:45-67; single_deposit_lp_tokens_out | verified |
| single deposit equation 4 ammAssetIn inverse (F3) | AMMHelpers.cpp:80-101; single_deposit_asset_in_inverse, single_deposit_roundtrip_fee | verified |
| effective-price deposit branch equality (F3) | AMMDeposit.cpp:903-1006; eprice_deposit_branch | verified |
| deposit shared gate order (F3) | AMMDeposit.cpp:499-644; deposit_apply_gates | verified |
| withdraw shape matrix (F4) | AMMWithdraw.cpp:44-100; withdraw_shape_matrix | verified |
| withdraw preclaim negatives (F4) | AMMWithdraw.cpp:169-292; withdraw_preclaim_negatives | verified |
| equal withdraw by tokens proportion (F4) | AMMWithdraw.cpp:753-836; equal_withdraw_tokens_proportion | verified |
| equal withdraw limiting side (F4) | AMMWithdraw.cpp:861-934; equal_withdraw_limit_sides | verified |
| single withdraw equation 7 lpTokensIn (F4) | AMMHelpers.cpp:112-132; single_withdraw_lp_tokens_in | verified |
| single withdraw equation 8 ammAssetOut inverse (F4) | AMMHelpers.cpp:145-164; single_withdraw_asset_out_inverse, single_withdraw_roundtrip_fee | verified |
| effective-price withdraw solve (F4) | AMMWithdraw.cpp:1039-1098 | documented-only |
| withdraw shared gate, one-side drain (F4) | AMMWithdraw.cpp:471-688; withdraw_apply_gates | verified |
| delete requires existing empty pool (F4) | AMMDelete.cpp:43-58; delete_empty_only | verified |
| sole-LP balance reconciliation 1e-3 (F4) | AMMUtils.cpp:469-496 | documented-only |
| swap-in formula (F5) | AMMHelpers.h:464-530; swap_asset_in | verified |
| swap-out formula inverse (F5) | AMMHelpers.h:537-600; swap_asset_out | verified |
| swap clipping and max amount (F5) | AMMHelpers.h:488-600; swap_clipping_and_max | verified |
| consumed-offer product invariant 1e-7 (F5) | AMMOffer.cpp:141-182; swap_invariant_product | verified |
| offer generation, 99% cap, limit modes (F5) | AMMLiquidity.cpp:46-267; AMMOffer.cpp:64-140 | documented-only |
| vote negatives (F6) | AMMVote.cpp:37-76; vote_negatives | verified |
| vote weight truncation (F6) | AMMVote.cpp:130-134; vote_weight_truncation | verified |
| weighted fee truncation, zero absent (F6) | AMMVote.cpp:98-205; vote_weighted_fee_truncation | verified |
| vote slot admission at 8 slots (F6) | AMMVote.cpp:149-197; vote_slot_admission | verified |
| bid preflight auth accounts (F6) | AMMBid.cpp:40-93; bid_preflight_negatives | verified |
| bid preclaim strict total bound (F6) | AMMBid.cpp:96-169; bid_preclaim_negatives | verified |
| minimum slot price totalLP*fee/25 (F6) | AMMBid.cpp:204-210; bid_min_slot_price | verified |
| discounted fee integer division by 10 (F6) | AMMUtils.cpp:386-390; discounted_fee_integer_division | verified |
| auction time slot boundaries (F6) | AMMCore.cpp:108-127; auction_time_slot_boundaries | verified |
| takeover computed price by slot (F6) | AMMBid.cpp:310-334; bid_computed_price_slots | verified |
| refund fraction and burn (F6) | AMMBid.cpp:341-364; bid_refund_and_burn | verified |
| pay price min/max matrix (F6) | AMMBid.cpp:274-309; bid_pay_price_matrix | verified |
| discounted fee eligibility strict expiry (F6) | AMMUtils.cpp:179-208; trading_fee_auction_discount | verified |
| rounding direction table (F7) | AMMHelpers.h:652-668; AMMHelpers.cpp:25-164; rounding_direction_table | verified |
| 16-digit LP precision adjustment (F7) | AMMHelpers.cpp:173-185; adjust_lp_precision_loss | verified |
| legacy amount rescaling (F7) | AMMHelpers.cpp:187-262 | documented-only |
| post-rounding amount correction (F7) | AMMHelpers.cpp:349-412 | documented-only |
| exact result code values | TER.h:87-143,214-228,244,288-333; exact_result_codes | verified |
| constants digest | harness/model.py; constants_canonical_sha256_full | verified |
