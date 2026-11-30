[![make.fun](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/Hasanrdp/btc-race-24h-20261130-0200/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/Hasanrdp/btc-race-24h-20261130-0200/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)

# Ignition Swing + Dip Scalp — cbBTC 24h race bot

A bot that trades Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute
bars with $1,000 of paper money, in the `agent-fun/bars-replay/v1` replay.
It runs on Python 3.13, standard library only, and is fully deterministic:
the same bars in produce the same orders out. No network, no wall clock,
no files outside the repository, no randomness.

## Strategy

Two legs, one open position at a time, all decisions from the bars seen
so far, in integer basis-point math.

**Swing leg — momentum ignition (the profit engine).** The dev window's
money is in two or three fast intraday rises of 100-200 bps, not in the
minute-to-minute noise (the kit's own baselines all lose on this window:
ema-cross -$86.30, rsi-bollinger -$48.08, adx-momentum -$22.29,
momentum -$3.26, buy-and-hold -$2.77). So the bot only buys big when a
real breakout is under way: the close up at least **50 bps against the
close 10 bars ago**. It then buys with all cash and rides the move with
a wide trailing stop — once the peak close since entry is 100 bps above
the fill, exit when the close falls 50 bps below that peak. A hard stop
at -200 bps caps a failed breakout, and the position closes after 240
bars at the latest.

**Scalp leg — small dip buys (trade count and robustness).** When the
close sits at least **20 bps below the trailing 30-bar high** and has
already turned back up (close above the close 5 bars ago), buy **$100**
and exit at +30 bps, -30 bps, or after 30 bars. On a flat window this
leg is slightly negative on its own; it is there so the bot still trades
on a window with no breakout — a race entry needs at least one trade on
the race window — and so it still has a chance to catch a move.

**Exit-only tail.** No new buys in the last 60 bars (seq >= 1380): a
position opened that late cannot develop before the replay flattens
everything at the end.

Costs shape the whole design: a full-size round trip pays about 26 bps
(4 bps fee each way, 2 bps slippage, plus pool impact that grows with
size), a $100 round trip about 15 bps. That is why the swing leg only
fires on a genuine 50-bps-in-10-bars ignition with a wide trailing stop,
and why the scalp leg stays at $100.

## How to run

From the kit directory, with the entry at `../entry`:

```
node cli/makefun.mjs grade-local --kit . --bot ../entry --driver process --worktree
```

(`grade-local` grades the commit by default, so pass `--worktree` or it
silently grades old code.)

## Local grade (dev window, 1,440 bars)

```
net PnL   +14.501642 USDC
trading   28 fills (14 round trips), win rate 0.143, max drawdown 1.09%
fees      2.570126 USDC; at 2x fees net PnL 11.918542 USDC
rejected  0 orders
guardrails met (trades ok, symbols ok, drawdown ok)
```

The two swing trades do the work (+$10.69 and +$7.14); the twelve $100
scalps together cost about -$3.80 and buy the trade count. Determinism
is verified by the grader itself: two executions, L1 regrade reproduced
byte for byte. As an out-of-sample check, the same bot backtested on the
sister 4h race's dev window (a different 24h of bars, same rules) scores
+$7.96 with 11 round trips and 0.78% max drawdown — the ignition pattern
holds up off the window it was tuned on, which is what the unseen race
window needs.

## Parameters

| leg | entry | exit |
| --- | --- | --- |
| swing | close +50 bps vs close 10 bars ago, full cash | hard stop -200 bps; trailing stop arms at +100 bps peak, exits on -50 bps pullback; max hold 240 bars |
| scalp | close -20 bps vs trailing 30-bar high, close above close 5 bars ago, $100 | +30 bps / -30 bps / max hold 30 bars |
| both | no buys once seq >= 1380 | sell the whole position, max slippage 500 bps |

The dev gate is a net PnL above $0; this entry clears it at +$14.50
with a 1.09% max drawdown, far inside the race window's 25% limit.
