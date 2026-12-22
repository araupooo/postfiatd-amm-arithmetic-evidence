# Postfiatd AMM arithmetic evidence: pool, LP tokens, deposit, withdraw, vote, bid, swap

Pinned commit: `0085a1ff885d6a446369cf73a4430f75af22be55`
(postfiatorg/postfiatd). Every line citation below was verified with
`grep -n` / direct reads on a local checkout at that pin
(`git rev-parse HEAD` equal to the pin). Labels: **verified** =
citation plus harness case; **modelled** = arithmetic or branch order
reproduced in `harness/model.py`; **documented-only** = cited in
source, not modelled; **unproven** = not established by this pack.

Limits, stated plainly: no live node was run, no transaction was
signed or applied, and no ledger was observed. Live behaviour,
amendment state (featureAMM, fixUniversalNumber, fixAMMv1_1,
fixAMMv1_2, fixAMMv1_3, featureAMMClawback, fixInnerObjTemplate,
fixFrozenLPTokenTransfer, fixAMMOverflowOffer, fixReducedOffersV1/V2,
featureSingleAssetVault), and configured fee settings are
**unproven**. The harness is a synthetic Python-stdlib model over the
cited rules: amounts are plain numbers in one synthetic unit, exact
rationals where the formula is rational, and double-precision roots
rounded to six decimals where it is not. It does not reproduce
`Number`/`STAmount` mantissa-exponent rounding except for the
16-significant-digit adjustment, which is modelled with `Decimal`.
Trustline, freeze, authorization, pseudo-account, and order-book
mechanics are input flags or **documented-only** where cited. The
trading fee unit is load-bearing throughout: `tfee` in
`[0, 1000]` maps to a fraction `tfee / 100000`, so 1 is 0.001% and
1000 is 1% (AMMCore.h:31,98-104).

File shorthands: AMMCore.h = `include/xrpl/protocol/AMMCore.h`;
AMMCore.cpp = `src/libxrpl/protocol/AMMCore.cpp`; AMMHelpers.h =
`src/xrpld/app/misc/AMMHelpers.h`; AMMHelpers.cpp =
`src/xrpld/app/misc/detail/AMMHelpers.cpp`; AMMUtils.cpp =
`src/xrpld/app/misc/detail/AMMUtils.cpp`; AMMCreate.cpp /
AMMDeposit.cpp / AMMWithdraw.cpp / AMMVote.cpp / AMMBid.cpp /
AMMDelete.cpp = `src/xrpld/app/tx/detail/AMMCreate.cpp` etc.;
AMMOffer.cpp = `src/xrpld/app/paths/detail/AMMOffer.cpp`;
AMMLiquidity.cpp = `src/xrpld/app/paths/detail/AMMLiquidity.cpp`;
TxFlags.h = `include/xrpl/protocol/TxFlags.h`; TER.h =
`include/xrpl/protocol/TER.h`.

## 1. Constants, fee conversion, validation primitives (F1)

- Constants (AMMCore.h:31-45): trading-fee threshold 1000, auction
  slot lifetime 86,400 s split into 20 intervals of 4,320 s, at most
  4 auth accounts, fee scale factor 100,000, discounted-fee divisor
  10, minimum-fee divisor 25, at most 8 vote slots, vote-weight scale
  factor 100,000. **verified** (`constants`)
- Sub-transaction flags (TxFlags.h:244-259): tfLPToken 0x00010000,
  tfWithdrawAll 0x00020000, tfOneAssetWithdrawAll 0x00040000,
  tfSingleAsset 0x00080000, tfTwoAsset 0x00100000,
  tfOneAssetLPToken 0x00200000, tfLimitLPToken 0x00400000,
  tfTwoAssetIfEmpty 0x00800000; deposit and withdraw sub-transaction
  masks differ (withdraw adds tfWithdrawAll/tfOneAssetWithdrawAll,
  deposit adds tfTwoAssetIfEmpty). **verified** (`flag_constants`)
- Fee conversion (AMMCore.h:98-122): `getFee(tfee) = tfee/100000`,
  `feeMult = 1 - getFee`, `feeMultHalf = 1 - getFee/2`. At tfee 500
  these are 1/200, 199/200, 399/400; at the 1000 maximum, 1/100,
  99/100, 199/200. Every single-asset and swap formula below is
  built from these three. **verified** (`fee_conversions`)
- AMM is enabled only when both featureAMM and fixUniversalNumber
  are enabled (AMMCore.cpp:129-134); each transaction type gates on
  it in checkExtraFeatures. **verified**
  (`amm_enabled_both_required`); live amendment state **unproven**.
- Validation primitives, branch order preserved
  (AMMCore.cpp:66-106): a bad currency is temBAD_CURRENCY, an XRP
  issue with a nonzero issuer is temBAD_ISSUER, an issue outside the
  supplied pair is temBAD_AMM_TOKENS; a pair with equal issues is
  temBAD_AMM_TOKENS before either side is checked; an amount is
  temBAD_AMOUNT when negative, or zero unless zero is explicitly
  valid, and only after its issue passes. **verified**
  (`invalid_asset_amount_matrix`)

## 2. Pool creation and initial LP tokens (F2)

- Preflight order (AMMCreate.cpp:41-72): equal issues
  temBAD_AMM_TOKENS, then each amount through invalidAMMAmount, then
  trading fee above 1000 temBAD_FEE; tfee exactly 1000 passes.
  **verified** (`create_preflight_order`)
- Preclaim order (AMMCreate.cpp:82-208): existing pool
  tecDUPLICATE; authorization for each asset; either asset frozen
  tecFROZEN; an issuer without DefaultRipple terNO_RIPPLE; liquid
  XRP at or below zero after reserving one owner slot
  tecINSUF_RESERVE_LINE; either amount unfunded tecUNFUNDED_AMM
  (the issuer of an asset is exempt from holding it); an amount
  whose issuer is itself an AMM pseudo-account
  tecAMM_INVALID_TOKENS, so LP tokens cannot seed a pool; pseudo-
  account address collision terADDRESS_COLLISION under
  featureSingleAssetVault; and, unless featureAMMClawback is
  enabled, an issuer with trustline clawback enabled
  tecNO_PERMISSION. **verified** (`create_preclaim_order`);
  authorization/freeze/ripple lookups themselves **documented-only**.
- The creation fee is one owner reserve (AMMCreate.cpp:74-79).
  **documented-only**
- Initial LP balance is the geometric mean of the two deposits,
  `sqrt(asset1 * asset2)`, with the invariant
  `sqrt(asset1 * asset2) >= LPTokenBalance`; under fixAMMv1_3 the
  root is rounded downward (AMMHelpers.cpp:25-36). Deposits
  100 x 400 mint 200, 2 x 8 mint 4, and in integer units 3 x 5
  floors to 3. **verified** (`initial_lp_sqrt`)
- The LP token currency is byte 0x03 followed by 19 bytes of the
  half-SHA-512 of the two currencies in minmax order, so argument
  order does not change the currency (AMMCore.cpp:43-63).
  **verified** for ordering/prefix/length
  (`lp_currency_order_prefix`); the hash bytes are
  **documented-only**.
- Apply (AMMCreate.cpp:212-352) creates the pseudo-account, stores
  the sorted asset pair and LP balance, initializes vote and auction
  slots (section 6), sends LP tokens to the creator and both assets
  to the pool with transfer fees waived, flags the pool trustlines
  lsfAMMNode, and registers both order books at the reciprocal
  rates. **documented-only**, except slot initialization below.
- Creator slot initialization (AMMUtils.cpp:340-392): one vote
  entry with weight 100,000 (the whole scale, as the sole LP), the
  auction slot held by the creator expiring 86,400 s after parent
  close at price zero, trading fee and discounted fee
  (`tfee / 10`, integer division) stored only when nonzero.
  **verified** (`creator_initial_state`, `discounted_fee_integer_division`)

## 3. Deposit: equal, single-asset, effective price (F3)

- Shape matrix (AMMDeposit.cpp:46-101): exactly one deposit
  sub-transaction flag (popcount), then per-mode field rules:
  tfLPToken needs LPTokenOut with amounts both-or-neither as minima;
  tfSingleAsset needs Amount only; tfTwoAsset needs both amounts;
  tfOneAssetLPToken needs Amount and LPTokenOut; tfLimitLPToken
  needs Amount and EPrice; tfTwoAssetIfEmpty needs both amounts and
  is the only mode that may carry TradingFee. Any mismatch is
  temMALFORMED. Amounts must belong to the pair, LPTokenOut must be
  positive (temBAD_AMM_TOKENS), Amount may be zero only in the
  EPrice mode, EPrice must be denominated in the Amount issue, and
  TradingFee above 1000 is temBAD_FEE (AMMDeposit.cpp:103-165).
  **verified** (`deposit_shape_matrix`); amount/issue validation
  reuses section 1.
- Preclaim (AMMDeposit.cpp:168-367): missing pool terNO_AMM;
  tfTwoAssetIfEmpty against a nonzero LP balance tecAMM_NOT_EMPTY
  (nonzero reserves with zero LP balance is tecINTERNAL); any other
  mode against a zero LP balance tecAMM_EMPTY, and nonpositive
  reserves tecINTERNAL; frozen assets tecFROZEN; unfunded amounts
  tecUNFUNDED_AMM, or tecINSUF_RESERVE_LINE when the depositor
  lacks the LP-token trustline and the reserve for it is missing;
  LPTokenOut in the wrong issue temBAD_AMM_TOKENS. **verified**
  (`deposit_preclaim_negatives`)
- Equal deposit by tokens (AMMDeposit.cpp:645-692): both amounts
  are the same fraction `t/T` of each pool balance; 100 of 1000 LP
  tokens against a 1000/2000 pool deposits exactly 100 and 200.
  **verified** (`equal_deposit_tokens_proportion`)
- Equal deposit by limits (AMMDeposit.cpp:721-795): the asset1 side
  is tried first; if the proportional asset2 need fits its limit,
  asset1 is deposited in full, otherwise the asset2 side limits and
  asset1 is scaled down. The limiting side is deposited exactly and
  the other side at or below its limit; an LPTokenOut minimum above
  the computed tokens fails tecAMM_FAILED in the shared deposit
  gate. **verified** (`equal_deposit_limit_sides`,
  `equal_deposit_lp_minimum`)
- Single-asset deposit, equation 3 (AMMHelpers.cpp:45-67;
  AMMDeposit.cpp:798-843): with `r = b/B`, `f1 = feeMult`,
  `f2 = feeMultHalf/f1`, `c = sqrt(f2^2 + r/f1) - f2`, tokens out
  are `T*(r-c)/(1+c)`. Depositing 210 into a 1000 balance with
  T = 1000 mints 100 at zero fee, 99.749402 at tfee 500, and
  99.497602 at tfee 1000: the fee is taken out of the minted
  tokens, not added to the deposit. **verified**
  (`single_deposit_lp_tokens_out`)
- Single-asset deposit by tokens, equation 4
  (AMMHelpers.cpp:80-101; AMMDeposit.cpp:845-887): the quadratic
  inverse. Minting exactly 100 of 1000 against a 1000 balance costs
  210 at zero fee, 210.552764 at tfee 500, 211.111111 at tfee 1000,
  and feeding the equation-3 output back through equation 4 returns
  the original 210, so the pair is a true inverse pair, not two
  approximations. A computed deposit above the stated maximum is
  tecAMM_FAILED. **verified** (`single_deposit_asset_in_inverse`,
  `single_deposit_roundtrip_fee`)
- Effective-price deposit (AMMDeposit.cpp:903-1006): when Amount is
  nonzero, tokens are computed by equation 3 and the full amount is
  accepted iff `amount/tokens <= EPrice`; equality accepts.
  Otherwise a quadratic in the deposit fraction solves for the
  amount whose effective price equals EPrice, and a nonpositive
  solution is tecAMM_FAILED. **verified** for the branch boundary
  (`eprice_deposit_branch`); the quadratic branch is
  **documented-only**.
- Empty-pool deposit (AMMDeposit.cpp:1008-1028) reuses the creation
  arithmetic: LP tokens are `sqrt(amount * amount2)` and the
  depositor receives the auction and voting slots
  (AMMDeposit.cpp:462-482). **modelled** via sections 2 and 6.
- Shared deposit gate (AMMDeposit.cpp:499-644): adjusted tokens at
  or below zero tecAMM_INVALID_TOKENS; any actual amount or token
  count below its stated minimum tecAMM_FAILED; a nonpositive
  actual amount temBAD_AMOUNT; insufficient balance
  tecUNFUNDED_AMM. Minima are checked before balances.
  **verified** (`deposit_apply_gates`)

## 4. Withdraw: equal, single-asset, all (F4)

- Shape matrix (AMMWithdraw.cpp:44-100): exactly one withdraw
  sub-transaction flag; tfLPToken needs LPTokenIn alone,
  tfWithdrawAll needs no amount fields at all,
  tfOneAssetWithdrawAll and tfSingleAsset need Amount alone,
  tfTwoAsset both amounts, tfOneAssetLPToken Amount plus LPTokenIn,
  tfLimitLPToken Amount plus EPrice. Amount may be zero in the
  one-asset-withdraw-all, one-asset-LP-token, and EPrice modes.
  **verified** (`withdraw_shape_matrix`)
- Preclaim (AMMWithdraw.cpp:169-292): missing pool terNO_AMM; zero
  LP balance tecAMM_EMPTY; nonpositive reserves tecINTERNAL; an
  amount above its pool balance tecAMM_BALANCE; frozen
  tecFROZEN; an account holding no LP tokens tecAMM_BALANCE;
  LPTokenIn or EPrice in the wrong issue temBAD_AMM_TOKENS;
  withdrawing more LP tokens than held tecAMM_INVALID_TOKENS.
  **verified** (`withdraw_preclaim_negatives`)
- Equal withdraw by tokens (AMMWithdraw.cpp:753-836): both amounts
  are the fraction `t/T` of each balance (250 of 1000 against
  1000/2000 returns 250 and 500); withdrawing the entire LP balance
  returns both full balances and bypasses adjustment; a withdrawal
  so small that either side rounds to zero is tecAMM_FAILED rather
  than a one-sided drain. **verified**
  (`equal_withdraw_tokens_proportion`); the zero-side and
  withdraw-all paths are **documented-only** in the harness.
- Equal withdraw by limits (AMMWithdraw.cpp:861-934): amounts are
  maxima; the asset1 side is tried first and the limiting side is
  withdrawn exactly, mirroring deposit. **verified**
  (`equal_withdraw_limit_sides`)
- Single-asset withdraw, equation 7 (AMMHelpers.cpp:112-132;
  AMMWithdraw.cpp:936-983): with `R = b/B` and `f = getFee`,
  `c = R*f + 2 - f`, tokens in are `T*(c - sqrt(c^2 - 4R))/2`.
  Withdrawing 190 from a 1000 balance with T = 1000 burns 100 at
  zero fee, 100.225536 at tfee 500, 100.452148 at tfee 1000: the
  fee is charged in extra burned tokens. **verified**
  (`single_withdraw_lp_tokens_in`)
- Single-asset withdraw by tokens, equation 8
  (AMMHelpers.cpp:145-164; AMMWithdraw.cpp:985-1036): the inverse.
  Burning 100 of 1000 against a 1000 balance returns 190 at zero
  fee, 189.594797 at tfee 500, 189.189189 at tfee 1000, and the
  equation-7/8 round trip returns the original 190. A return below
  the stated Amount minimum is tecAMM_FAILED. **verified**
  (`single_withdraw_asset_out_inverse`,
  `single_withdraw_roundtrip_fee`)
- Effective-price withdraw (AMMWithdraw.cpp:1039-1098) solves
  equation 8 with `E = tokens/amount` for the token count, then
  amount is tokens/EPrice; nonpositive tokens or a return below
  the Amount minimum fail. **documented-only**.
- Shared withdraw gate (AMMWithdraw.cpp:471-688): adjusted tokens
  nonpositive or above the account's holding
  tecAMM_INVALID_TOKENS; above the total LP balance under
  fixAMMv1_1 tecINTERNAL; draining exactly one side of the pool, or
  burning all LP tokens without taking both full balances, or
  taking more than either balance, tecAMM_BALANCE; a new trustline
  for a withdrawn asset without reserve (fixAMMv1_2)
  tecINSUFFICIENT_RESERVE. **verified** (`withdraw_apply_gates`)
  except the reserve branch, which is **documented-only**.
- After a withdraw that empties the pool, the AMM account is
  deleted if possible; tecINCOMPLETE leaves the balance updated
  for a later cleanup (AMMWithdraw.cpp:722-751,395-424).
  **documented-only**. AMMDelete itself requires an existing,
  empty pool: terNO_AMM / tecAMM_NOT_EMPTY (AMMDelete.cpp:43-58).
  **verified** (`delete_empty_only`)
- Sole-LP reconciliation: before apply, if the account is the only
  liquidity provider and its LP holding is within relative distance
  1e-3 of the stored LP balance, the stored balance is set to the
  holding; outside that distance the withdraw fails
  tecAMM_INVALID_TOKENS (AMMUtils.cpp:469-496;
  AMMWithdraw.cpp:310-330). **documented-only**.

## 5. Swap arithmetic and the pool invariant (F5)

- Swap in (AMMHelpers.h:464-530): `out = O - I*O/(I + i*feeMult)`.
  Against a 1000/1000 pool, swapping in 1000 returns 500 at zero
  fee and 498.746867 at tfee 500; against 1000/2000, swapping in
  500 at zero fee returns 666.666667. **verified** (`swap_asset_in`)
- Swap out (AMMHelpers.h:537-600): `in = (I*O/(O-o) - I)/feeMult`.
  Taking 500 from a 1000/1000 pool costs 1000 at zero fee and
  1005.025126 at tfee 500, the exact inverse of swap in.
  **verified** (`swap_asset_out`)
- Clipping: a swap-out at or above the whole out-balance has a
  nonpositive denominator and returns the maximum amount, so it can
  never be filled from the pool; a negative computed swap-in or
  swap-out clips to zero (AMMHelpers.h:488-530,560-600).
  **verified** (`swap_clipping_and_max`)
- Invariant check on consumption (AMMOffer.cpp:141-182): the new
  product `(I+in)*(O-out)` must be at least the old product, or
  within relative distance 1e-7 below it. Consuming 1000/500
  against 1000/1000 keeps the product equal and passes; 1000/600
  drops it by 20% and fails; a one-unit leak against a 1e9/1e9 pool
  is inside the tolerance and passes. **verified**
  (`swap_invariant_product`)
- Offer generation (AMMLiquidity.cpp:46-267; AMMOffer.cpp:64-140)
  sizes offers from a Fibonacci sequence of pool fractions, caps
  the maximum offer at 99% of the out balance under
  fixAMMOverflowOffer, and limits a consumed offer by swap-out /
  swap-in in single-path mode or by quality ceiling in multi-path
  mode. **documented-only**; the swap formulas it calls are
  verified above.

## 6. Vote and auction bid (F6)

- Vote negatives (AMMVote.cpp:37-76): invalid pair, then fee above
  1000 temBAD_FEE, missing pool terNO_AMM, empty pool
  tecAMM_EMPTY, non-LP voter tecAMM_INVALID_TOKENS. **verified**
  (`vote_negatives`)
- Vote weight is a truncating cast of `lpTokens * 100000 /
  totalLP` (AMMVote.cpp:130-134): one third of the pool weighs
  33333, not 33334, and a holding below one hundred-thousandth
  weighs 0. **verified** (`vote_weight_truncation`)
- The pool trading fee after a vote is the truncating integer
  quotient of `sum(fee_i * lp_i) / sum(lp_i)` over surviving
  entries, where entries whose account no longer holds LP tokens
  are dropped and the voter's entry is replaced with the new fee
  (AMMVote.cpp:98-148,201-205). Fees 500 on 300 tokens and 100 on
  100 tokens give exactly 400; 1000 on 1 token against 0 on 2 gives
  333, truncated; an all-zero vote makes the fee field absent, and
  the auction discounted fee is recomputed as fee/10 or removed.
  **verified** (`vote_weighted_fee_truncation`,
  `discounted_fee_integer_division`)
- Slot admission (AMMVote.cpp:149-197): an existing voter updates in
  place; a new voter is added below 8 slots; at 8 slots the new
  voter replaces the smallest holder only with strictly more tokens,
  or equal tokens and a strictly higher fee; otherwise the vote
  still succeeds but only refreshes the existing slots and fee.
  Ties for the minimum break by lower fee, then lower account.
  **verified** (`vote_slot_admission`); tie-breaking
  **documented-only**.
- Bid preflight (AMMBid.cpp:40-93): invalid pair, invalid BidMin /
  BidMax amounts, more than 4 auth accounts temMALFORMED, and under
  fixAMMv1_3 an auth account equal to the bidder or duplicated
  temMALFORMED. **verified** (`bid_preflight_negatives`)
- Bid preclaim (AMMBid.cpp:96-169): missing pool terNO_AMM, empty
  pool tecAMM_EMPTY, a nonexistent auth account terNO_ACCOUNT,
  non-LP bidder tecAMM_INVALID_TOKENS, BidMin/BidMax in the wrong
  issue temBAD_AMM_TOKENS, either bound above the bidder's holding
  or at-or-above the total LP balance tecAMM_INVALID_TOKENS (the
  total bound is strict: equal to the total already fails), and
  BidMin above BidMax tecAMM_INVALID_TOKENS. **verified**
  (`bid_preclaim_negatives`)
- Minimum slot price is `totalLP * getFee(tfee) / 25`
  (AMMBid.cpp:204-210): 100,000 LP at tfee 500 gives 20; at zero
  fee the minimum price is zero. The discounted fee is
  `tfee / 10` integer division. **verified** (`bid_min_slot_price`,
  `discounted_fee_integer_division`)
- Auction time slot (AMMCore.cpp:108-127): the slot start is
  expiration minus 86,400; slot index is elapsed / 4,320 in
  `[0, 19]`; at or after expiration, or before the start, there is
  no slot. **verified** (`auction_time_slot_boundaries`)
- Takeover price (AMMBid.cpp:310-369): an unowned, expired, or
  tailing (slot 19) slot sells at the minimum price. Otherwise the
  computed price is `pricePurchased * 1.05 + minPrice` in slot 0,
  and `pricePurchased * 1.05 * (1 - fractionUsed^60) + minPrice`
  later, where fractionUsed is `(slot+1)/20`; the power term is
  negligible until the last slots, so a 1000 purchase with minimum
  20 reprices to 1070 in slots 0 and 5 but 1021.626711 in slot 18.
  **verified** (`bid_computed_price_slots`)
- Refund and burn (AMMBid.cpp:341-364): the previous owner is
  refunded the remaining fraction `(1 - (slot+1)/20)` of the
  purchased price (950 of 1000 in slot 0, 500 in slot 9, 50 in
  slot 18), and the difference between the pay price and the refund
  is burned, reducing the total LP balance. **verified**
  (`bid_refund_and_burn`)
- Pay price (AMMBid.cpp:274-309): with both bounds, a computed
  price above BidMax fails tecAMM_FAILED and otherwise the bidder
  pays max(computed, BidMin); BidMin alone raises the price to at
  least BidMin; BidMax alone caps acceptance; a pay price above the
  bidder's LP holding is tecAMM_INVALID_TOKENS. **verified**
  (`bid_pay_price_matrix`)
- Discounted-fee eligibility (AMMUtils.cpp:179-208): the auction
  holder and listed auth accounts pay the discounted fee only
  while parent close is strictly before expiration; at expiration
  everyone pays the pool fee. Deposit and withdraw read the fee
  through this function, so the holder's single-asset arithmetic
  uses the discounted tfee (AMMDeposit.cpp:391-393;
  AMMWithdraw.cpp:322). **verified**
  (`trading_fee_auction_discount`)

## 7. Rounding directions and precision adjustment (F7)

- Under fixAMMv1_3 every rounding favours the pool invariant
  `sqrt(A*B) >= LPTokenBalance` (AMMHelpers.h:652-668;
  AMMHelpers.cpp:25-164): LP tokens minted on deposit round
  downward, LP tokens burned on withdraw upward, assets deposited
  upward, assets withdrawn downward; initial LP downward;
  lpTokensOut downward, ammAssetIn upward, lpTokensIn upward,
  ammAssetOut downward. Swap-out rounds downward and swap-in
  upward, with per-step rounding modes under fixAMMv1_1 that
  minimize the amount leaving the pool and maximize the amount
  entering it (AMMHelpers.h:464-600). **verified**
  (`rounding_direction_table`); the per-step Number modes are
  **documented-only**.
- Precision adjustment (AMMHelpers.cpp:173-185): amounts keep 16
  significant digits, so adding a small token count to a large LP
  balance can lose it entirely. The adjusted count is
  `(T + t) - T` on deposit and `(t - T) + T` on withdraw, computed
  downward. Against T = 10^16, depositing 1 adjusts to exactly 0,
  while 10^15 adjusts to itself. Adjusted-to-zero tokens then fail
  tecAMM_INVALID_TOKENS under fixAMMv1_3 in every deposit and
  withdraw sub-mode, and tecAMM_FAILED in the legacy branches.
  **verified** (`adjust_lp_precision_loss`); the per-mode zero
  handling is cited at AMMDeposit.cpp:645-1006 and
  AMMWithdraw.cpp:753-1098.
- Legacy adjustment (AMMHelpers.cpp:187-262): without fixAMMv1_3,
  amounts are rescaled by the ratio of adjusted to requested
  tokens, with fixAMMv1_1 controlling whether the rescaled amount
  may exceed the original. **documented-only**.
- Post-rounding correction (AMMHelpers.cpp:349-412): if rounding
  makes a single-asset deposit or withdraw exceed the stated
  amount, the amount is reduced by the excess, tokens are
  recomputed and readjusted, and the final amount is the minimum of
  the stated and recomputed values. **documented-only**.

## 8. Exact result codes

Values are from TER.h:87-143 (tem), 214-228 (ter), 244 (tes), and
288-333 (tec), counting implicit enumerators from the anchored
values temMALFORMED -299, terRETRY -99, tesSUCCESS 0, and the
explicit tec values. **verified** (`exact_result_codes`):
temMALFORMED -299, temBAD_AMOUNT -298, temBAD_CURRENCY -297,
temBAD_FEE -295, temBAD_ISSUER -294, temINVALID_FLAG -276,
temBAD_AMM_TOKENS -261, terNO_ACCOUNT -96, terNO_RIPPLE -90,
terNO_AMM -87, terADDRESS_COLLISION -86, tesSUCCESS 0,
tecINSUF_RESERVE_LINE 122, tecFROZEN 137, tecNO_PERMISSION 139,
tecINSUFFICIENT_RESERVE 141, tecINTERNAL 144, tecDUPLICATE 149,
tecUNFUNDED_AMM 162, tecAMM_BALANCE 163, tecAMM_FAILED 164,
tecAMM_INVALID_TOKENS 165, tecAMM_EMPTY 166, tecAMM_NOT_EMPTY 167,
tecINCOMPLETE 169.

## 9. What remains unproven

Live pool balances, amendment activation, order-book interaction
with the constant-product offer, pathfinding through the pool,
transfer-fee and freeze behaviour of real trustlines, clawback
arithmetic (AMMClawback), and `Number`/`STAmount` rounding at
mantissa boundaries beyond the 16-digit adjustment are
**unproven** by this pack. The harness establishes the formulas,
branch orders, boundary equalities, and code values above at the
pinned commit, and nothing about a running ledger.
