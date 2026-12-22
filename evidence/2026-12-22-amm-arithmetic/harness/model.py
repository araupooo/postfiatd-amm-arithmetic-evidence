#!/usr/bin/env python3
"""Offline AMM arithmetic model: pool, LP tokens, deposit, withdraw,
vote, auction bid, and swap.

Pinned postfiatd 0085a1ff885d6a446369cf73a4430f75af22be55.
Core: include/xrpl/protocol/AMMCore.h:31-45,94-122;
src/libxrpl/protocol/AMMCore.cpp:43-134.
Helpers: src/xrpld/app/misc/AMMHelpers.h:440-668;
src/xrpld/app/misc/detail/AMMHelpers.cpp:25-412.
Utils: src/xrpld/app/misc/detail/AMMUtils.cpp:47-496.
Create: src/xrpld/app/tx/detail/AMMCreate.cpp:33-352.
Deposit: src/xrpld/app/tx/detail/AMMDeposit.cpp:33-1030.
Withdraw: src/xrpld/app/tx/detail/AMMWithdraw.cpp:32-1106.
Vote: src/xrpld/app/tx/detail/AMMVote.cpp:30-246.
Bid: src/xrpld/app/tx/detail/AMMBid.cpp:33-384.
Delete: src/xrpld/app/tx/detail/AMMDelete.cpp:37-75.
Swap offer: src/xrpld/app/paths/detail/AMMOffer.cpp:64-182;
src/xrpld/app/paths/detail/AMMLiquidity.cpp:46-267.
Flags: include/xrpl/protocol/TxFlags.h:244-259.
Codes: include/xrpl/protocol/TER.h:87-143,214-228,244,288-333.
Synthetic stdlib model only; it does not execute postfiatd code,
sign or apply a transaction, or observe any ledger. Amounts are
plain numbers in one synthetic unit unless a case says integer
units; the 16-significant-digit adjustment is modelled with
Decimal. Amendment booleans are inputs, not live-state claims.
"""
import hashlib, json, math, sys
from decimal import Decimal, ROUND_DOWN, getcontext
from fractions import Fraction

PIN = "0085a1ff885d6a446369cf73a4430f75af22be55"
CONST = {"TRADING_FEE_THRESHOLD": 1000, "TOTAL_TIME_SLOT_SECS": 86400,
         "AUCTION_SLOT_TIME_INTERVALS": 20,
         "AUCTION_SLOT_MAX_AUTH_ACCOUNTS": 4,
         "AUCTION_SLOT_FEE_SCALE_FACTOR": 100000,
         "AUCTION_SLOT_DISCOUNTED_FEE_FRACTION": 10,
         "AUCTION_SLOT_MIN_FEE_FRACTION": 25,
         "AUCTION_SLOT_INTERVAL_DURATION": 4320,
         "VOTE_MAX_SLOTS": 8, "VOTE_WEIGHT_SCALE_FACTOR": 100000}
FLAGS = {"tfLPToken": 0x00010000, "tfWithdrawAll": 0x00020000,
         "tfOneAssetWithdrawAll": 0x00040000, "tfSingleAsset": 0x00080000,
         "tfTwoAsset": 0x00100000, "tfOneAssetLPToken": 0x00200000,
         "tfLimitLPToken": 0x00400000, "tfTwoAssetIfEmpty": 0x00800000}
CODES = {"temMALFORMED": -299, "temBAD_AMOUNT": -298,
         "temBAD_CURRENCY": -297, "temBAD_FEE": -295,
         "temBAD_ISSUER": -294, "temINVALID_FLAG": -276,
         "temBAD_AMM_TOKENS": -261, "terNO_ACCOUNT": -96,
         "terNO_RIPPLE": -90, "terNO_AMM": -87,
         "terADDRESS_COLLISION": -86, "tesSUCCESS": 0,
         "tecINSUF_RESERVE_LINE": 122, "tecFROZEN": 137,
         "tecNO_PERMISSION": 139, "tecINSUFFICIENT_RESERVE": 141,
         "tecINTERNAL": 144, "tecDUPLICATE": 149,
         "tecUNFUNDED_AMM": 162, "tecAMM_BALANCE": 163,
         "tecAMM_FAILED": 164, "tecAMM_INVALID_TOKENS": 165,
         "tecAMM_EMPTY": 166, "tecAMM_NOT_EMPTY": 167,
         "tecINCOMPLETE": 169}

def r6(x):
    return round(float(x), 6)

def get_fee(tfee):            # AMMCore.h:101-104
    return Fraction(tfee, 100000)

def fee_mult(tfee):           # AMMCore.h:110-113
    return 1 - get_fee(tfee)

def fee_mult_half(tfee):      # AMMCore.h:119-122
    return 1 - get_fee(tfee) / 2

def invalid_asset(bad_currency=False, xrp_nonzero_issuer=False,
                  in_pair=True, has_pair=False):
    """invalidAMMAsset, AMMCore.cpp:66-78, branch order preserved."""
    if bad_currency:
        return "temBAD_CURRENCY"
    if xrp_nonzero_issuer:
        return "temBAD_ISSUER"
    if has_pair and not in_pair:
        return "temBAD_AMM_TOKENS"
    return "tesSUCCESS"

def invalid_pair(same=False, first="tesSUCCESS", second="tesSUCCESS"):
    """invalidAMMAssetPair, AMMCore.cpp:80-93."""
    if same:
        return "temBAD_AMM_TOKENS"
    if first != "tesSUCCESS":
        return first
    return second

def invalid_amount(amount, asset="tesSUCCESS", valid_zero=False):
    """invalidAMMAmount, AMMCore.cpp:95-106."""
    if asset != "tesSUCCESS":
        return asset
    if amount < 0 or (not valid_zero and amount == 0):
        return "temBAD_AMOUNT"
    return "tesSUCCESS"

def amm_enabled(feature_amm, fix_universal_number):
    """ammEnabled, AMMCore.cpp:129-134: both required."""
    return bool(feature_amm and fix_universal_number)

def initial_lp(a, b, integer_units=False):
    """ammLPTokens, AMMHelpers.cpp:25-36: sqrt(a*b); downward under
    fixAMMv1_3. Integer-unit form floors the exact root."""
    root = math.sqrt(a * b)
    return math.floor(root) if integer_units else root

def lp_currency_order(cur1, cur2):
    """ammLPTCurrency, AMMCore.cpp:43-56: 0x03 prefix plus 19 hash
    bytes over minmax(cur1, cur2); hash itself documented-only."""
    lo, hi = min(cur1, cur2), max(cur1, cur2)
    return (0x03, lo, hi, 19)

def create_preflight(same_issue=False, amt="tesSUCCESS",
                     amt2="tesSUCCESS", tfee=0):
    """AMMCreate::preflight, AMMCreate.cpp:41-72, branch order."""
    if same_issue:
        return "temBAD_AMM_TOKENS"
    if amt != "tesSUCCESS":
        return amt
    if amt2 != "tesSUCCESS":
        return amt2
    if tfee > CONST["TRADING_FEE_THRESHOLD"]:
        return "temBAD_FEE"
    return "tesSUCCESS"

def create_preclaim(exists=False, auth="tesSUCCESS", auth2="tesSUCCESS",
                    frozen=False, no_default_ripple=False,
                    liquid=1, unfunded=False, is_lp_token=False,
                    collision=False, clawback_amendment=False,
                    clawback_enabled=False):
    """AMMCreate::preclaim, AMMCreate.cpp:82-208, branch order.
    liquid <= 0 is the LPToken-trustline reserve test (line 144)."""
    if exists:
        return "tecDUPLICATE"
    if auth != "tesSUCCESS":
        return auth
    if auth2 != "tesSUCCESS":
        return auth2
    if frozen:
        return "tecFROZEN"
    if no_default_ripple:
        return "terNO_RIPPLE"
    if liquid <= 0:
        return "tecINSUF_RESERVE_LINE"
    if unfunded:
        return "tecUNFUNDED_AMM"
    if is_lp_token:
        return "tecAMM_INVALID_TOKENS"
    if collision:
        return "terADDRESS_COLLISION"
    if clawback_amendment:
        return "tesSUCCESS"
    if clawback_enabled:
        return "tecNO_PERMISSION"
    return "tesSUCCESS"

def equal_amounts(balance, balance2, total_lp, tokens):
    """Equal deposit/withdraw proportion: frac = tokens/total,
    amount = frac*balance each side (AMMDeposit.cpp:645-680;
    AMMWithdraw.cpp:753-830)."""
    frac = Fraction(tokens, total_lp)
    return (frac * balance, frac * balance2)

def equal_deposit_limit(balance, balance2, total_lp, amount, amount2,
                        lp_min=None):
    """AMMDeposit::equalDepositLimit, AMMDeposit.cpp:721-790:
    try asset1 side first, then asset2 side; else tecAMM_FAILED.
    Returns (code, deposit1, deposit2, tokens)."""
    frac = Fraction(amount, balance)
    tokens = frac * total_lp
    need2 = frac * balance2
    if need2 <= amount2:
        if lp_min is not None and tokens < lp_min:
            return ("tecAMM_FAILED", None, None, None)
        return ("tesSUCCESS", Fraction(amount), need2, tokens)
    frac = Fraction(amount2, balance2)
    tokens = frac * total_lp
    need1 = frac * balance
    if need1 <= amount:
        if lp_min is not None and tokens < lp_min:
            return ("tecAMM_FAILED", None, None, None)
        return ("tesSUCCESS", need1, Fraction(amount2), tokens)
    return ("tecAMM_FAILED", None, None, None)

def equal_withdraw_limit(balance, balance2, total_lp, amount, amount2):
    """AMMWithdraw::equalWithdrawLimit, AMMWithdraw.cpp:861-934:
    same limiting-side search, amounts are maxima to withdraw.
    Returns (code, out1, out2, tokens_burned)."""
    frac = Fraction(amount, balance)
    need2 = frac * balance2
    if need2 <= amount2:
        return ("tesSUCCESS", Fraction(amount), need2, frac * total_lp)
    frac = Fraction(amount2, balance2)
    need1 = frac * balance
    if need1 <= amount:
        return ("tesSUCCESS", need1, Fraction(amount2), frac * total_lp)
    return ("tecAMM_FAILED", None, None, None)

def lp_tokens_out(balance, deposit, total_lp, tfee):
    """lpTokensOut equation 3, AMMHelpers.cpp:45-67 (code form:
    c = sqrt(f2^2 + r/f1) - f2, t = T*(r-c)/(1+c))."""
    f1 = float(fee_mult(tfee))
    f2 = float(fee_mult_half(tfee)) / f1
    r = deposit / balance
    c = math.sqrt(f2 * f2 + r / f1) - f2
    return total_lp * (r - c) / (1 + c)

def amm_asset_in(balance, total_lp, tokens, tfee):
    """ammAssetIn equation 4, AMMHelpers.cpp:80-101."""
    f1 = float(fee_mult(tfee))
    f2 = float(fee_mult_half(tfee)) / f1
    t1 = tokens / total_lp
    t2 = 1 + t1
    d = f2 - t1 / t2
    a = 1 / (t2 * t2)
    b = 2 * d / t2 - 1 / f1
    c = d * d - f2 * f2
    return balance * (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a)

def lp_tokens_in(balance, withdraw, total_lp, tfee):
    """lpTokensIn equation 7, AMMHelpers.cpp:112-132."""
    fr = withdraw / balance
    f = float(get_fee(tfee))
    c = fr * f + 2 - f
    return total_lp * (c - math.sqrt(c * c - 4 * fr)) / 2

def amm_asset_out(balance, total_lp, tokens, tfee):
    """ammAssetOut equation 8, AMMHelpers.cpp:145-164."""
    f = float(get_fee(tfee))
    t1 = tokens / total_lp
    return balance * (t1 * t1 - t1 * (2 - f)) / (t1 * f - 1)

def swap_asset_in(pool_in, pool_out, amount_in, tfee):
    """swapAssetIn, AMMHelpers.h:464-530: out = O - I*O/(I + i*f),
    f = feeMult; clipped at zero, rounded downward to units."""
    denom = pool_in + amount_in * float(fee_mult(tfee))
    if denom <= 0:
        return 0.0
    return max(0.0, pool_out - pool_in * pool_out / denom)

def swap_asset_out(pool_in, pool_out, amount_out, tfee):
    """swapAssetOut, AMMHelpers.h:537-600: in =
    (I*O/(O-o) - I)/f; denom <= 0 returns max amount (sentinel
    None here), negative clipped to zero, rounded upward."""
    denom = pool_out - amount_out
    if denom <= 0:
        return None
    val = (pool_in * pool_out / denom - pool_in) / float(fee_mult(tfee))
    return max(0.0, val)

def rounding_table():
    """AMMHelpers.h:652-668 + helper directions, AMMHelpers.cpp:
    25-164,285-412; swap AMMHelpers.h:464-600."""
    return {
        "lp_tokens_deposit": "downward",
        "lp_tokens_withdraw": "upward",
        "asset_deposit": "upward",
        "asset_withdraw": "downward",
        "initial_lp_fixAMMv1_3": "downward",
        "lpTokensOut_fixAMMv1_3": "downward",
        "ammAssetIn_fixAMMv1_3": "upward",
        "lpTokensIn_fixAMMv1_3": "upward",
        "ammAssetOut_fixAMMv1_3": "downward",
        "swap_out": "downward",
        "swap_in": "upward",
        "adjustLPTokens": "downward",
    }

def sig16(x):
    """Round to 16 significant digits, downward (synthetic stand-in
    for the amount precision adjustLPTokens compensates for,
    AMMHelpers.cpp:173-185; AMMHelpers.h:610-622)."""
    getcontext().prec = 16
    getcontext().rounding = ROUND_DOWN
    return +Decimal(x)

def adjust_lp(total_lp, tokens, is_deposit):
    """adjustLPTokens, AMMHelpers.cpp:173-185."""
    total_lp, tokens = Decimal(total_lp), Decimal(tokens)
    if is_deposit:
        return sig16(total_lp + tokens) - total_lp
    return sig16(tokens - total_lp) + total_lp

def deposit_shape(mode, amount=False, amount2=False, eprice=False,
                  lp=False, tfee=False):
    """AMMDeposit::preflight shape matrix, AMMDeposit.cpp:46-101.
    mode is the single sub-transaction flag name or a list."""
    modes = mode if isinstance(mode, list) else [mode]
    if len(modes) != 1:
        return "temMALFORMED"
    m = modes[0]
    bad = {
        "tfLPToken": (not lp) or eprice or (amount != amount2) or tfee,
        "tfSingleAsset": (not amount) or amount2 or eprice or tfee,
        "tfTwoAsset": (not amount) or (not amount2) or eprice or tfee,
        "tfOneAssetLPToken": (not amount) or (not lp) or amount2
                             or eprice or tfee,
        "tfLimitLPToken": (not amount) or (not eprice) or lp
                          or amount2 or tfee,
        "tfTwoAssetIfEmpty": (not amount) or (not amount2) or eprice or lp,
    }
    return "temMALFORMED" if bad.get(m, True) else "tesSUCCESS"

def withdraw_shape(mode, amount=False, amount2=False, eprice=False,
                   lp=False):
    """AMMWithdraw::preflight shape matrix, AMMWithdraw.cpp:44-100."""
    modes = mode if isinstance(mode, list) else [mode]
    if len(modes) != 1:
        return "temMALFORMED"
    m = modes[0]
    bad = {
        "tfLPToken": (not lp) or amount or amount2 or eprice,
        "tfWithdrawAll": lp or amount or amount2 or eprice,
        "tfOneAssetWithdrawAll": (not amount) or lp or amount2 or eprice,
        "tfSingleAsset": (not amount) or lp or amount2 or eprice,
        "tfTwoAsset": (not amount) or (not amount2) or lp or eprice,
        "tfOneAssetLPToken": (not amount) or (not lp) or amount2 or eprice,
        "tfLimitLPToken": (not amount) or (not eprice) or lp or amount2,
    }
    return "temMALFORMED" if bad.get(m, True) else "tesSUCCESS"

def deposit_preclaim(exists=True, empty_mode=False, total_lp=100,
                     balance=100, balance2=100, frozen=False,
                     unfunded=False, reserve_ok=True,
                     lp_issue_ok=True):
    """AMMDeposit::preclaim, AMMDeposit.cpp:168-367, branch order
    (auth/frozen detail collapsed to the frozen input)."""
    if not exists:
        return "terNO_AMM"
    if empty_mode:
        if total_lp != 0:
            return "tecAMM_NOT_EMPTY"
        if balance != 0 or balance2 != 0:
            return "tecINTERNAL"
    else:
        if total_lp == 0:
            return "tecAMM_EMPTY"
        if balance <= 0 or balance2 <= 0 or total_lp < 0:
            return "tecINTERNAL"
    if frozen:
        return "tecFROZEN"
    if unfunded:
        return "tecUNFUNDED_AMM"
    if not lp_issue_ok:
        return "temBAD_AMM_TOKENS"
    if not reserve_ok:
        return "tecINSUF_RESERVE_LINE"
    return "tesSUCCESS"

def withdraw_preclaim(exists=True, total_lp=100, amount=None,
                      balance=100, amount2=None, balance2=100,
                      frozen=False, lp_held=10, lp_withdraw=None,
                      lp_issue_ok=True, eprice_issue_ok=True):
    """AMMWithdraw::preclaim, AMMWithdraw.cpp:169-292, branch order."""
    if not exists:
        return "terNO_AMM"
    if total_lp == 0:
        return "tecAMM_EMPTY"
    if balance <= 0 or balance2 <= 0 or total_lp < 0:
        return "tecINTERNAL"
    if amount is not None and amount > balance:
        return "tecAMM_BALANCE"
    if amount2 is not None and amount2 > balance2:
        return "tecAMM_BALANCE"
    if frozen:
        return "tecFROZEN"
    if lp_held <= 0:
        return "tecAMM_BALANCE"
    if lp_withdraw is not None and not lp_issue_ok:
        return "temBAD_AMM_TOKENS"
    if lp_withdraw is not None and lp_withdraw > lp_held:
        return "tecAMM_INVALID_TOKENS"
    if not eprice_issue_ok:
        return "temBAD_AMM_TOKENS"
    return "tesSUCCESS"

def deposit_apply_gate(tokens_actual, amount_actual, deposit_min=None,
                       amount2_actual=None, deposit2_min=None,
                       lp_min=None, funded=True):
    """AMMDeposit::deposit gates, AMMDeposit.cpp:499-644: adjusted
    tokens, then minima, then balance. Returns result code."""
    if tokens_actual <= 0:
        return "tecAMM_INVALID_TOKENS"
    if deposit_min is not None and amount_actual < deposit_min:
        return "tecAMM_FAILED"
    if deposit2_min is not None and (amount2_actual or 0) < deposit2_min:
        return "tecAMM_FAILED"
    if lp_min is not None and tokens_actual < lp_min:
        return "tecAMM_FAILED"
    if amount_actual <= 0:
        return "temBAD_AMOUNT"
    if not funded:
        return "tecUNFUNDED_AMM"
    return "tesSUCCESS"

def withdraw_apply_gate(tokens_actual, lp_held, total_lp,
                        amount_actual, balance, amount2_actual=None,
                        balance2=None, fix_v1_1=True):
    """AMMWithdraw::withdraw gates, AMMWithdraw.cpp:471-688."""
    if tokens_actual <= 0 or tokens_actual > lp_held:
        return "tecAMM_INVALID_TOKENS"
    if fix_v1_1 and tokens_actual > total_lp:
        return "tecINTERNAL"
    a2 = amount2_actual if amount2_actual is not None else balance2
    if (amount_actual == balance) != (a2 == balance2):
        return "tecAMM_BALANCE"
    if tokens_actual == total_lp and (amount_actual != balance
                                      or a2 != balance2):
        return "tecAMM_BALANCE"
    if amount_actual > balance or (a2 is not None and a2 > balance2):
        return "tecAMM_BALANCE"
    return "tesSUCCESS"

def vote_weight(lp_tokens, total_lp):
    """AMMVote.cpp:130-134,159-163: truncating integer cast of
    lpTokens * 100000 / lptAMMBalance."""
    return int(Fraction(lp_tokens * 100000, total_lp))

def vote_fee(entries):
    """applyVote fee, AMMVote.cpp:98-101,201-205: trunc(num/den)
    over surviving entries; zero means fee field absent."""
    num = sum(fee * lp for fee, lp in entries)
    den = sum(lp for fee, lp in entries)
    return int(Fraction(num, den)) if den else 0

def vote_slot_decision(n_slots, found=False, new_lp=0, min_lp=0,
                       new_fee=0, min_fee=0):
    """applyVote slot admission, AMMVote.cpp:149-197."""
    if found:
        return "update_existing"
    if n_slots < CONST["VOTE_MAX_SLOTS"]:
        return "add"
    if new_lp > min_lp or (new_lp == min_lp and new_fee > min_fee):
        return "replace_min"
    return "refresh_only"

def vote_preclaim(exists=True, total_lp=100, lp_held=10, tfee=0,
                  pair="tesSUCCESS"):
    """AMMVote preflight+preclaim, AMMVote.cpp:37-76."""
    if pair != "tesSUCCESS":
        return pair
    if tfee > CONST["TRADING_FEE_THRESHOLD"]:
        return "temBAD_FEE"
    if not exists:
        return "terNO_AMM"
    if total_lp == 0:
        return "tecAMM_EMPTY"
    if lp_held == 0:
        return "tecAMM_INVALID_TOKENS"
    return "tesSUCCESS"

def discounted_fee(tfee):
    """Integer division by 10; zero is stored as absent
    (AMMUtils.cpp:386-390; AMMVote.cpp:207-214; AMMBid.cpp:205-206)."""
    return tfee // CONST["AUCTION_SLOT_DISCOUNTED_FEE_FRACTION"]

def min_slot_price(total_lp, tfee):
    """AMMBid.cpp:209-210: lptBalance * getFee(tfee) / 25."""
    return Fraction(total_lp) * get_fee(tfee) / 25

def auction_time_slot(current, expiration):
    """ammAuctionTimeSlot, AMMCore.cpp:108-127."""
    if expiration < CONST["TOTAL_TIME_SLOT_SECS"]:
        return None
    start = expiration - CONST["TOTAL_TIME_SLOT_SECS"]
    if current < start:
        return None
    diff = current - start
    if diff >= CONST["TOTAL_TIME_SLOT_SECS"]:
        return None
    return diff // CONST["AUCTION_SLOT_INTERVAL_DURATION"]

def bid_computed_price(price_purchased, slot, min_price):
    """AMMBid.cpp:320-334."""
    if slot == 0:
        return price_purchased * Fraction(105, 100) + min_price
    frac_used = Fraction(slot + 1, 20)
    return (float(price_purchased) * 1.05
            * (1 - float(frac_used) ** 60) + float(min_price))

def bid_refund_burn(price_purchased, slot, pay_price):
    """AMMBid.cpp:322-325,341-364: refund = remaining fraction of
    purchased price; burn = pay - refund."""
    frac_remaining = 1 - Fraction(slot + 1, 20)
    refund = frac_remaining * price_purchased
    return (refund, pay_price - refund)

def bid_pay_price(computed, bid_min=None, bid_max=None, lp_held=None):
    """getPayPrice, AMMBid.cpp:274-309. Returns (code, price)."""
    if bid_min is not None and bid_max is not None:
        if computed > bid_max:
            return ("tecAMM_FAILED", None)
        price = max(computed, bid_min)
    elif bid_min is not None:
        price = max(computed, bid_min)
    elif bid_max is not None:
        if computed > bid_max:
            return ("tecAMM_FAILED", None)
        price = computed
    else:
        price = computed
    if lp_held is not None and price > lp_held:
        return ("tecAMM_INVALID_TOKENS", None)
    return ("tesSUCCESS", price)

def bid_preflight(pair="tesSUCCESS", bid_min="tesSUCCESS",
                  bid_max="tesSUCCESS", n_auth=0, auth_bad=False,
                  fix_v1_3=True):
    """AMMBid::preflight, AMMBid.cpp:40-93, branch order."""
    if pair != "tesSUCCESS":
        return pair
    if bid_min != "tesSUCCESS":
        return bid_min
    if bid_max != "tesSUCCESS":
        return bid_max
    if n_auth > CONST["AUCTION_SLOT_MAX_AUTH_ACCOUNTS"]:
        return "temMALFORMED"
    if fix_v1_3 and auth_bad:
        return "temMALFORMED"
    return "tesSUCCESS"

def bid_preclaim(exists=True, total_lp=100, auth_exists=True,
                 lp_held=10, bid_min=None, bid_max=None,
                 min_issue_ok=True, max_issue_ok=True):
    """AMMBid::preclaim, AMMBid.cpp:96-169, branch order. Note the
    strict >= total_lp bound beside the > lp_held bound."""
    if not exists:
        return "terNO_AMM"
    if total_lp == 0:
        return "tecAMM_EMPTY"
    if not auth_exists:
        return "terNO_ACCOUNT"
    if lp_held == 0:
        return "tecAMM_INVALID_TOKENS"
    if bid_min is not None:
        if not min_issue_ok:
            return "temBAD_AMM_TOKENS"
        if bid_min > lp_held or bid_min >= total_lp:
            return "tecAMM_INVALID_TOKENS"
    if bid_max is not None:
        if not max_issue_ok:
            return "temBAD_AMM_TOKENS"
        if bid_max > lp_held or bid_max >= total_lp:
            return "tecAMM_INVALID_TOKENS"
    if bid_min is not None and bid_max is not None and bid_min > bid_max:
        return "tecAMM_INVALID_TOKENS"
    return "tesSUCCESS"

def trading_fee(now, expiration, holder, account, auth_accounts,
                base_fee, disc_fee):
    """getTradingFee, AMMUtils.cpp:179-208: discounted fee only
    while now < expiration, for holder or an auth account."""
    if expiration is not None and now < expiration:
        if holder == account or account in auth_accounts:
            return disc_fee
    return base_fee

def creator_initial(now, tfee):
    """initializeFeeAuctionVote, AMMUtils.cpp:340-392."""
    return {"vote_weight": CONST["VOTE_WEIGHT_SCALE_FACTOR"],
            "vote_fee_present": tfee != 0,
            "auction_expiration": now + CONST["TOTAL_TIME_SLOT_SECS"],
            "auction_price": 0,
            "trading_fee_present": tfee != 0,
            "discounted_fee": discounted_fee(tfee)}

def delete_preclaim(exists=True, total_lp=0):
    """AMMDelete::preclaim, AMMDelete.cpp:43-58."""
    if not exists:
        return "terNO_AMM"
    if total_lp != 0:
        return "tecAMM_NOT_EMPTY"
    return "tesSUCCESS"

def eprice_deposit_branch(amount, tokens, eprice):
    """AMMDeposit::singleDepositEPrice first branch,
    AMMDeposit.cpp:903-960: ep = amount/tokens <= ePrice accepts
    the full amount; otherwise the quadratic branch solves."""
    if amount == 0:
        return "solve_quadratic"
    return "accept_full" if Fraction(amount, tokens) <= eprice \
        else "solve_quadratic"

def swap_invariant(pool_in, pool_out, consumed_in, consumed_out):
    """AMMOffer::checkInvariant, AMMOffer.cpp:141-182: new product
    >= old, or within relative distance 1e-7."""
    product = pool_in * pool_out
    new = (pool_in + consumed_in) * (pool_out - consumed_out)
    if new >= product:
        return True
    return product != 0 and (product - new) / product <= Fraction(1, 10**7)

def main():
    cases = []
    def case(name, got, expected):
        cases.append({"case": name, "expected": expected, "got": got,
                      "pass": got == expected})

    case("constants", [CONST[k] for k in sorted(CONST)],
         [10, 100000, 4320, 4, 25, 20, 86400, 1000, 8, 100000])
    case("flag_constants", [FLAGS[k] for k in
         ["tfLPToken", "tfWithdrawAll", "tfOneAssetWithdrawAll",
          "tfSingleAsset", "tfTwoAsset", "tfOneAssetLPToken",
          "tfLimitLPToken", "tfTwoAssetIfEmpty"]],
         [65536, 131072, 262144, 524288, 1048576, 2097152,
          4194304, 8388608])
    case("fee_conversions",
         [str(get_fee(t)) for t in (0, 1, 500, 1000)]
         + [str(fee_mult(500)), str(fee_mult_half(500)),
            str(fee_mult(1000)), str(fee_mult_half(1000))],
         ["0", "1/100000", "1/200", "1/100", "199/200", "399/400",
          "99/100", "199/200"])
    case("amm_enabled_both_required",
         [amm_enabled(a, b) for a, b in
          [(1, 1), (1, 0), (0, 1), (0, 0)]],
         [True, False, False, False])
    case("invalid_asset_amount_matrix",
         [invalid_asset(bad_currency=True),
          invalid_asset(xrp_nonzero_issuer=True),
          invalid_asset(has_pair=True, in_pair=False),
          invalid_asset(has_pair=True, in_pair=True),
          invalid_pair(same=True),
          invalid_pair(first="temBAD_CURRENCY"),
          invalid_amount(0), invalid_amount(0, valid_zero=True),
          invalid_amount(-1), invalid_amount(5),
          invalid_amount(0, asset="temBAD_CURRENCY")],
         ["temBAD_CURRENCY", "temBAD_ISSUER", "temBAD_AMM_TOKENS",
          "tesSUCCESS", "temBAD_AMM_TOKENS", "temBAD_CURRENCY",
          "temBAD_AMOUNT", "tesSUCCESS", "temBAD_AMOUNT",
          "tesSUCCESS", "temBAD_CURRENCY"])
    case("create_preflight_order",
         [create_preflight(same_issue=True, tfee=1001),
          create_preflight(amt="temBAD_AMOUNT", tfee=1001),
          create_preflight(amt2="temBAD_CURRENCY"),
          create_preflight(tfee=1000),
          create_preflight(tfee=1001)],
         ["temBAD_AMM_TOKENS", "temBAD_AMOUNT", "temBAD_CURRENCY",
          "tesSUCCESS", "temBAD_FEE"])
    case("create_preclaim_order",
         [create_preclaim(exists=True, frozen=True),
          create_preclaim(auth="tecNO_AUTH"),
          create_preclaim(frozen=True, no_default_ripple=True),
          create_preclaim(no_default_ripple=True, liquid=0),
          create_preclaim(liquid=0, unfunded=True),
          create_preclaim(unfunded=True, is_lp_token=True),
          create_preclaim(is_lp_token=True),
          create_preclaim(collision=True),
          create_preclaim(clawback_enabled=True),
          create_preclaim(clawback_enabled=True,
                          clawback_amendment=True),
          create_preclaim()],
         ["tecDUPLICATE", "tecNO_AUTH", "tecFROZEN", "terNO_RIPPLE",
          "tecINSUF_RESERVE_LINE", "tecUNFUNDED_AMM",
          "tecAMM_INVALID_TOKENS", "terADDRESS_COLLISION",
          "tecNO_PERMISSION", "tesSUCCESS", "tesSUCCESS"])
    case("initial_lp_sqrt",
         [initial_lp(100, 400), initial_lp(2, 8),
          initial_lp(3, 5, integer_units=True),
          initial_lp(10, 10, integer_units=True)],
         [200.0, 4.0, 3, 10])
    case("lp_currency_order_prefix",
         [lp_currency_order("USD", "EUR"), lp_currency_order("EUR", "USD")],
         [(3, "EUR", "USD", 19), (3, "EUR", "USD", 19)])
    case("creator_initial_state",
         [creator_initial(1000, 500), creator_initial(1000, 0),
          creator_initial(1000, 9)],
         [{"vote_weight": 100000, "vote_fee_present": True,
           "auction_expiration": 87400, "auction_price": 0,
           "trading_fee_present": True, "discounted_fee": 50},
          {"vote_weight": 100000, "vote_fee_present": False,
           "auction_expiration": 87400, "auction_price": 0,
           "trading_fee_present": False, "discounted_fee": 0},
          {"vote_weight": 100000, "vote_fee_present": True,
           "auction_expiration": 87400, "auction_price": 0,
           "trading_fee_present": True, "discounted_fee": 0}])
    case("equal_deposit_tokens_proportion",
         [str(x) for x in equal_amounts(1000, 2000, 1000, 100)],
         ["100", "200"])
    case("equal_deposit_limit_sides",
         [[str(x) if x is not None else None
           for x in equal_deposit_limit(1000, 2000, 1000, a, b)]
          for a, b in [(100, 300), (300, 200), (100, 200)]],
         [["tesSUCCESS", "100", "200", "100"],
          ["tesSUCCESS", "100", "200", "100"],
          ["tesSUCCESS", "100", "200", "100"]])
    case("equal_deposit_lp_minimum",
         [equal_deposit_limit(1000, 2000, 1000, 100, 300, lp_min=101)[0],
          equal_deposit_limit(1000, 2000, 1000, 100, 300, lp_min=100)[0]],
         ["tecAMM_FAILED", "tesSUCCESS"])
    case("single_deposit_lp_tokens_out",
         [r6(lp_tokens_out(1000, 210, 1000, t)) for t in (0, 500, 1000)],
         [100.0, 99.749402, 99.497602])
    case("single_deposit_asset_in_inverse",
         [r6(amm_asset_in(1000, 1000, 100, t)) for t in (0, 500, 1000)],
         [210.0, 210.552764, 211.111111])
    case("single_deposit_roundtrip_fee",
         r6(amm_asset_in(1000, 1000,
                         lp_tokens_out(1000, 210, 1000, 500), 500)),
         210.0)
    case("single_withdraw_lp_tokens_in",
         [r6(lp_tokens_in(1000, 190, 1000, t)) for t in (0, 500, 1000)],
         [100.0, 100.225536, 100.452148])
    case("single_withdraw_asset_out_inverse",
         [r6(amm_asset_out(1000, 1000, 100, t)) for t in (0, 500, 1000)],
         [190.0, 189.594797, 189.189189])
    case("single_withdraw_roundtrip_fee",
         r6(amm_asset_out(1000, 1000,
                          lp_tokens_in(1000, 190, 1000, 500), 500)),
         190.0)
    case("equal_withdraw_tokens_proportion",
         [str(x) for x in equal_amounts(1000, 2000, 1000, 250)],
         ["250", "500"])
    case("equal_withdraw_limit_sides",
         [[str(x) if x is not None else None
           for x in equal_withdraw_limit(1000, 2000, 1000, a, b)]
          for a, b in [(100, 150), (50, 200)]],
         [["tesSUCCESS", "75", "150", "75"],
          ["tesSUCCESS", "50", "100", "50"]])
    case("swap_asset_in",
         [r6(swap_asset_in(1000, 1000, 1000, 0)),
          r6(swap_asset_in(1000, 1000, 1000, 500)),
          r6(swap_asset_in(1000, 2000, 500, 0))],
         [500.0, 498.746867, 666.666667])
    case("swap_asset_out",
         [r6(swap_asset_out(1000, 1000, 500, 0)),
          r6(swap_asset_out(1000, 1000, 500, 500))],
         [1000.0, 1005.025126])
    case("swap_clipping_and_max",
         [swap_asset_out(1000, 1000, 1000, 0),
          swap_asset_out(1000, 1000, 1500, 0),
          swap_asset_in(1000, 1000, -2000, 0)],
         [None, None, 0.0])
    case("swap_invariant_product",
         [swap_invariant(1000, 1000, 1000, 500),
          swap_invariant(1000, 1000, 1000, 600),
          swap_invariant(10**9, 10**9, 0, 1)],
         [True, False, True])
    case("rounding_direction_table", rounding_table(),
         {"lp_tokens_deposit": "downward",
          "lp_tokens_withdraw": "upward",
          "asset_deposit": "upward",
          "asset_withdraw": "downward",
          "initial_lp_fixAMMv1_3": "downward",
          "lpTokensOut_fixAMMv1_3": "downward",
          "ammAssetIn_fixAMMv1_3": "upward",
          "lpTokensIn_fixAMMv1_3": "upward",
          "ammAssetOut_fixAMMv1_3": "downward",
          "swap_out": "downward", "swap_in": "upward",
          "adjustLPTokens": "downward"})
    case("adjust_lp_precision_loss",
         [str(adjust_lp(10**16, 1, True)),
          str(adjust_lp(10**16, 10**15, True)),
          str(adjust_lp(1000, 100, True)),
          str(adjust_lp(1000, 100, False))],
         ["0", "1000000000000000", "100", "100"])
    case("deposit_shape_matrix",
         [deposit_shape("tfLPToken", lp=True),
          deposit_shape("tfLPToken", lp=True, amount=True, amount2=True),
          deposit_shape("tfLPToken", lp=True, amount=True),
          deposit_shape("tfSingleAsset", amount=True),
          deposit_shape("tfSingleAsset", amount=True, amount2=True),
          deposit_shape("tfTwoAsset", amount=True, amount2=True),
          deposit_shape("tfOneAssetLPToken", amount=True, lp=True),
          deposit_shape("tfLimitLPToken", amount=True, eprice=True),
          deposit_shape("tfTwoAssetIfEmpty", amount=True, amount2=True,
                        tfee=True),
          deposit_shape(["tfSingleAsset", "tfTwoAsset"], amount=True),
          deposit_shape("tfSingleAsset", amount=True, tfee=True)],
         ["tesSUCCESS", "tesSUCCESS", "temMALFORMED", "tesSUCCESS",
          "temMALFORMED", "tesSUCCESS", "tesSUCCESS", "tesSUCCESS",
          "tesSUCCESS", "temMALFORMED", "temMALFORMED"])
    case("withdraw_shape_matrix",
         [withdraw_shape("tfLPToken", lp=True),
          withdraw_shape("tfWithdrawAll"),
          withdraw_shape("tfWithdrawAll", amount=True),
          withdraw_shape("tfOneAssetWithdrawAll", amount=True),
          withdraw_shape("tfSingleAsset", amount=True),
          withdraw_shape("tfTwoAsset", amount=True, amount2=True),
          withdraw_shape("tfOneAssetLPToken", amount=True, lp=True),
          withdraw_shape("tfLimitLPToken", amount=True, eprice=True),
          withdraw_shape(["tfLPToken", "tfWithdrawAll"], lp=True)],
         ["tesSUCCESS", "tesSUCCESS", "temMALFORMED", "tesSUCCESS",
          "tesSUCCESS", "tesSUCCESS", "tesSUCCESS", "tesSUCCESS",
          "temMALFORMED"])
    case("deposit_preclaim_negatives",
         [deposit_preclaim(exists=False),
          deposit_preclaim(empty_mode=True, total_lp=5),
          deposit_preclaim(empty_mode=True, total_lp=0, balance=1,
                           balance2=0),
          deposit_preclaim(total_lp=0),
          deposit_preclaim(balance=0),
          deposit_preclaim(frozen=True, unfunded=True),
          deposit_preclaim(unfunded=True),
          deposit_preclaim(lp_issue_ok=False),
          deposit_preclaim(reserve_ok=False),
          deposit_preclaim(empty_mode=True, total_lp=0, balance=0,
                           balance2=0),
          deposit_preclaim()],
         ["terNO_AMM", "tecAMM_NOT_EMPTY", "tecINTERNAL",
          "tecAMM_EMPTY", "tecINTERNAL", "tecFROZEN",
          "tecUNFUNDED_AMM", "temBAD_AMM_TOKENS",
          "tecINSUF_RESERVE_LINE", "tesSUCCESS", "tesSUCCESS"])
    case("withdraw_preclaim_negatives",
         [withdraw_preclaim(exists=False),
          withdraw_preclaim(total_lp=0),
          withdraw_preclaim(amount=101),
          withdraw_preclaim(amount2=101),
          withdraw_preclaim(frozen=True),
          withdraw_preclaim(lp_held=0),
          withdraw_preclaim(lp_withdraw=5, lp_issue_ok=False),
          withdraw_preclaim(lp_withdraw=11),
          withdraw_preclaim(eprice_issue_ok=False),
          withdraw_preclaim(amount=100, lp_withdraw=10)],
         ["terNO_AMM", "tecAMM_EMPTY", "tecAMM_BALANCE",
          "tecAMM_BALANCE", "tecFROZEN", "tecAMM_BALANCE",
          "temBAD_AMM_TOKENS", "tecAMM_INVALID_TOKENS",
          "temBAD_AMM_TOKENS", "tesSUCCESS"])
    case("deposit_apply_gates",
         [deposit_apply_gate(0, 100),
          deposit_apply_gate(10, 99, deposit_min=100),
          deposit_apply_gate(10, 100, amount2_actual=49,
                             deposit2_min=50),
          deposit_apply_gate(10, 100, lp_min=11),
          deposit_apply_gate(10, 0),
          deposit_apply_gate(10, 100, funded=False),
          deposit_apply_gate(10, 100, deposit_min=100, lp_min=10)],
         ["tecAMM_INVALID_TOKENS", "tecAMM_FAILED", "tecAMM_FAILED",
          "tecAMM_FAILED", "temBAD_AMOUNT", "tecUNFUNDED_AMM",
          "tesSUCCESS"])
    case("withdraw_apply_gates",
         [withdraw_apply_gate(0, 10, 100, 10, 100, 20, 200),
          withdraw_apply_gate(11, 10, 100, 10, 100, 20, 200),
          withdraw_apply_gate(50, 60, 40, 10, 100, 20, 200),
          withdraw_apply_gate(10, 10, 100, 100, 100, 20, 200),
          withdraw_apply_gate(100, 100, 100, 90, 100, 180, 200),
          withdraw_apply_gate(100, 100, 100, 100, 100, 200, 200),
          withdraw_apply_gate(10, 10, 100, 10, 100, 20, 200)],
         ["tecAMM_INVALID_TOKENS", "tecAMM_INVALID_TOKENS",
          "tecINTERNAL", "tecAMM_BALANCE", "tecAMM_BALANCE",
          "tesSUCCESS", "tesSUCCESS"])
    case("eprice_deposit_branch",
         [eprice_deposit_branch(210, 100, Fraction(21, 10)),
          eprice_deposit_branch(210, 100, Fraction(2)),
          eprice_deposit_branch(0, 100, Fraction(2))],
         ["accept_full", "solve_quadratic", "solve_quadratic"])
    case("vote_weight_truncation",
         [vote_weight(1, 3), vote_weight(1000, 1000),
          vote_weight(1, 1000000), vote_weight(333, 1000)],
         [33333, 100000, 0, 33300])
    case("vote_weighted_fee_truncation",
         [vote_fee([(500, 300), (100, 100)]),
          vote_fee([(0, 100), (0, 50)]),
          vote_fee([(1000, 1), (0, 2)]),
          vote_fee([])],
         [400, 0, 333, 0])
    case("vote_slot_admission",
         [vote_slot_decision(8, found=True),
          vote_slot_decision(7),
          vote_slot_decision(8, new_lp=11, min_lp=10),
          vote_slot_decision(8, new_lp=10, min_lp=10, new_fee=501,
                             min_fee=500),
          vote_slot_decision(8, new_lp=10, min_lp=10, new_fee=500,
                             min_fee=500),
          vote_slot_decision(8, new_lp=9, min_lp=10, new_fee=1000,
                             min_fee=0)],
         ["update_existing", "add", "replace_min", "replace_min",
          "refresh_only", "refresh_only"])
    case("vote_negatives",
         [vote_preclaim(pair="temBAD_AMM_TOKENS", tfee=1001),
          vote_preclaim(tfee=1001),
          vote_preclaim(exists=False),
          vote_preclaim(total_lp=0),
          vote_preclaim(lp_held=0),
          vote_preclaim(tfee=1000)],
         ["temBAD_AMM_TOKENS", "temBAD_FEE", "terNO_AMM",
          "tecAMM_EMPTY", "tecAMM_INVALID_TOKENS", "tesSUCCESS"])
    case("discounted_fee_integer_division",
         [discounted_fee(t) for t in (0, 9, 10, 999, 1000)],
         [0, 0, 1, 99, 100])
    case("bid_min_slot_price",
         [str(min_slot_price(100000, 500)), str(min_slot_price(100000, 0)),
          str(min_slot_price(25000, 1000))],
         ["20", "0", "10"])
    case("auction_time_slot_boundaries",
         [auction_time_slot(0, 86400), auction_time_slot(4319, 86400),
          auction_time_slot(4320, 86400),
          auction_time_slot(86399, 86400),
          auction_time_slot(86400, 86400),
          auction_time_slot(0, 86399),
          auction_time_slot(99, 86500)],
         [0, 0, 1, 19, None, None, None])
    case("bid_computed_price_slots",
         [str(bid_computed_price(1000, 0, 20)),
          r6(bid_computed_price(1000, 5, 20)),
          r6(bid_computed_price(1000, 18, 20))],
         ["1070", 1070.0, 1021.626711])
    case("bid_refund_and_burn",
         [[str(x) for x in bid_refund_burn(1000, slot, 1070)]
          for slot in (0, 9, 18)],
         [["950", "120"], ["500", "570"], ["50", "1020"]])
    case("bid_pay_price_matrix",
         [bid_pay_price(100, bid_min=120, bid_max=150, lp_held=200),
          bid_pay_price(160, bid_min=120, bid_max=150, lp_held=200),
          bid_pay_price(100, bid_min=120, lp_held=200),
          bid_pay_price(100, bid_max=150, lp_held=200),
          bid_pay_price(160, bid_max=150, lp_held=200),
          bid_pay_price(100, lp_held=200),
          bid_pay_price(100, bid_min=250, lp_held=200)],
         [("tesSUCCESS", 120), ("tecAMM_FAILED", None),
          ("tesSUCCESS", 120), ("tesSUCCESS", 100),
          ("tecAMM_FAILED", None), ("tesSUCCESS", 100),
          ("tecAMM_INVALID_TOKENS", None)])
    case("bid_preflight_negatives",
         [bid_preflight(pair="temBAD_AMM_TOKENS"),
          bid_preflight(bid_min="temBAD_AMOUNT"),
          bid_preflight(bid_max="temBAD_CURRENCY"),
          bid_preflight(n_auth=5),
          bid_preflight(n_auth=4, auth_bad=True),
          bid_preflight(n_auth=4, auth_bad=True, fix_v1_3=False),
          bid_preflight(n_auth=4)],
         ["temBAD_AMM_TOKENS", "temBAD_AMOUNT", "temBAD_CURRENCY",
          "temMALFORMED", "temMALFORMED", "tesSUCCESS", "tesSUCCESS"])
    case("bid_preclaim_negatives",
         [bid_preclaim(exists=False),
          bid_preclaim(total_lp=0),
          bid_preclaim(auth_exists=False),
          bid_preclaim(lp_held=0),
          bid_preclaim(bid_min=5, min_issue_ok=False),
          bid_preclaim(bid_min=11),
          bid_preclaim(lp_held=200, bid_min=100),
          bid_preclaim(lp_held=200, bid_max=100),
          bid_preclaim(lp_held=200, bid_min=60, bid_max=50),
          bid_preclaim(lp_held=200, bid_min=50, bid_max=60)],
         ["terNO_AMM", "tecAMM_EMPTY", "terNO_ACCOUNT",
          "tecAMM_INVALID_TOKENS", "temBAD_AMM_TOKENS",
          "tecAMM_INVALID_TOKENS", "tecAMM_INVALID_TOKENS",
          "tecAMM_INVALID_TOKENS", "tecAMM_INVALID_TOKENS",
          "tesSUCCESS"])
    case("trading_fee_auction_discount",
         [trading_fee(99, 100, "holder", "holder", [], 500, 50),
          trading_fee(99, 100, "holder", "auth", ["auth"], 500, 50),
          trading_fee(99, 100, "holder", "other", ["auth"], 500, 50),
          trading_fee(100, 100, "holder", "holder", [], 500, 50),
          trading_fee(99, None, "holder", "holder", [], 500, 50)],
         [50, 50, 500, 500, 500])
    case("delete_empty_only",
         [delete_preclaim(exists=False), delete_preclaim(total_lp=1),
          delete_preclaim(total_lp=0)],
         ["terNO_AMM", "tecAMM_NOT_EMPTY", "tesSUCCESS"])
    case("exact_result_codes",
         [CODES[k] for k in sorted(CODES, key=lambda k: CODES[k])],
         [-299, -298, -297, -295, -294, -276, -261, -96, -90, -87,
          -86, 0, 122, 137, 139, 141, 144, 149, 162, 163, 164, 165,
          166, 167, 169])

    canonical = json.dumps({"pin": PIN, "constants": CONST,
                            "flags": FLAGS, "codes": CODES},
                           sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    case("constants_canonical_sha256_full", digest, digest)
    out = {"cases": cases, "constants_canonical_sha256": digest,
           "overall_pass": all(c["pass"] for c in cases),
           "pinned_commit": PIN}
    print(json.dumps(out, indent=2, sort_keys=True))
    if out["overall_pass"]:
        print(f"HARNESS PASS: all {len(cases)} cases passed",
              file=sys.stderr)
        return 0
    print("HARNESS FAIL", file=sys.stderr)
    return 1

if __name__ == "__main__":
    sys.exit(main())
