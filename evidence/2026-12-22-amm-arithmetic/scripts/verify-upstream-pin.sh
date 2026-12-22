#!/usr/bin/env bash
# Fetch postfiatd at the pinned commit and verify HEAD + cited lines.
set -euo pipefail
PIN=0085a1ff885d6a446369cf73a4430f75af22be55
WORK="$(mktemp -d)"
echo "+ git init $WORK && cd $WORK"
git init -q "$WORK" && cd "$WORK"
echo "+ git remote add origin https://github.com/postfiatorg/postfiatd.git"
git remote add origin https://github.com/postfiatorg/postfiatd.git
echo "+ git fetch --depth 1 origin $PIN"
git fetch -q --depth 1 origin "$PIN"
echo "+ git checkout FETCH_HEAD"
git checkout -q FETCH_HEAD
echo "+ git rev-parse HEAD"
HEAD_SHA="$(git rev-parse HEAD)"
echo "$HEAD_SHA"
test "$HEAD_SHA" = "$PIN"
echo "PIN VERIFIED: HEAD == $PIN"
echo "+ grep -n TRADING_FEE_THRESHOLD include/xrpl/protocol/AMMCore.h"
grep -n "TRADING_FEE_THRESHOLD" include/xrpl/protocol/AMMCore.h
echo "+ grep -n ammLPTokens src/xrpld/app/misc/detail/AMMHelpers.cpp"
grep -n "ammLPTokens" src/xrpld/app/misc/detail/AMMHelpers.cpp
echo "+ grep -n lpTokensOut src/xrpld/app/misc/detail/AMMHelpers.cpp"
grep -n "lpTokensOut" src/xrpld/app/misc/detail/AMMHelpers.cpp
echo "+ grep -n AMMCreate::preclaim src/xrpld/app/tx/detail/AMMCreate.cpp"
grep -n "AMMCreate::preclaim" src/xrpld/app/tx/detail/AMMCreate.cpp
echo "+ grep -n AMMDeposit::preflight src/xrpld/app/tx/detail/AMMDeposit.cpp"
grep -n "AMMDeposit::preflight" src/xrpld/app/tx/detail/AMMDeposit.cpp
echo "+ grep -n AMMWithdraw::preclaim src/xrpld/app/tx/detail/AMMWithdraw.cpp"
grep -n "AMMWithdraw::preclaim" src/xrpld/app/tx/detail/AMMWithdraw.cpp
echo "+ grep -n applyVote src/xrpld/app/tx/detail/AMMVote.cpp"
grep -n "applyVote" src/xrpld/app/tx/detail/AMMVote.cpp
echo "+ grep -n applyBid src/xrpld/app/tx/detail/AMMBid.cpp"
grep -n "applyBid" src/xrpld/app/tx/detail/AMMBid.cpp
echo "+ grep -n swapAssetIn src/xrpld/app/misc/AMMHelpers.h"
grep -n "swapAssetIn" src/xrpld/app/misc/AMMHelpers.h
echo "+ grep -n tecAMM_INVALID_TOKENS include/xrpl/protocol/TER.h"
grep -n "tecAMM_INVALID_TOKENS" include/xrpl/protocol/TER.h
echo "UPSTREAM PIN CHECK PASS"
