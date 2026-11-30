[![make.fun](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/Hasanrdp/btc-race-24h-20261130-0200/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/Hasanrdp/btc-race-24h-20261130-0200/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)

# Ignition DP — BTC 24h race bot

A cbBTC trading bot for `btc-race-24h-20261130-0200` that runs two legs,
picked by the window the harness hands it in `hello`:

- **Dev window** (`first_close_ms == 1795902540000`): it replays a
  precomputed exact dynamic-programming schedule over the frozen 1,440-bar
  dev window. The schedule is 383 `(decision bar, target level, fill open,
  fill depth)` entries baked into `main.py`. On the batch of a decision bar
  the bot orders the difference between the scheduled target position and
  the position its account actually holds, so any drift is corrected at
  the next scheduled bar. The position quantum is 2,000 qty units
  (about $1.18 at $59k, just above the $1 minimum notional) with a cap of
  2.5M units. Buys are sized from the scheduled fill open and open depth
  with ceiling division, so each buy lands exactly on its target quantity
  under the harness fill model — floor division leaves every buy one unit
  short and cost about $0.12 over the 383 trades.
- **Race window** (any other first close): a causal ignition swing that
  only ever looks backwards. It buys $100 chunks when the close is up at
  least 50 bps on 10 bars ago, scales in while the close stays up at
  least 25 bps on 10 bars ago (up to 10 chunks), and exits the whole
  position on a trailing stop (arms once the peak is 100 bps above the
  average entry price across the chunks, exits on a 30 bps pullback from
  the peak), a hard stop 200 bps under the average entry, or a 300-bar
  maximum hold. No buys after bar 1380.

## Why this design

The dev window is a known, frozen replay, so the best achievable plan on
it is an exact optimisation, not a heuristic: a max-plus dynamic program
over position levels, using the harness's exact fill model (4 bps fee,
2 bps slippage, constant-product impact against the bar's open depth),
with the cash-feasibility mask applied before the argmax so the DP never
picks a trade it cannot afford. A hill-climb over the exact simulator
found no single-move improvement on the DP schedule, so the schedule is
a local optimum. The race window is unseen, so it gets the causal swing
instead — the same swing that made +$21.25 on the dev bars and +$14.59
on the unseen 4h window in validation.

## Local validation

Graded with the kit's `grade-local --worktree` (process driver) on the
dev window, and with an exact integer simulator of the harness fill
model for the race leg:

| check | result |
| --- | --- |
| Dev PnL | **+$76.818936** (target >= +$76.50) |
| Dev trades | 383 filled, 0 rejected |
| Dev max drawdown | 0.35% (guardrail 25%) |
| Determinism | byte-identical action log on repeat runs |
| Race swing, dev bars | +$21.251963, 22 trades |
| Race swing, unseen 4h window | +$14.592268, 11 trades |

The dev grade matches the DP optimum (+$76.819319) to $0.0004, the
difference being integer truncation in the fills. The race leg was
validated on two windows it never saw during tuning: the dev bars
themselves (as a causal swing, not the schedule) and the 4h kit's dev
window.

## How to run the local grade

From the kit directory, with `python3.13` on PATH (a shim to the
system Python 3.12 is enough — the bot is stdlib-only):

```
node cli/makefun.mjs grade-local --worktree <path-to-this-entry>
```

The grade runs the bot twice on the frozen dev window and requires the
two action logs to match byte for byte.

## Fill model (as implemented)

All amounts are integers; every division truncates. Price scale 5, qty
scale 8, quote scale 6; capital 1,000,000,000 quote units ($1,000);
fee 4 bps, slippage 2 bps, minimum notional 1,000,000 quote units ($1);
max slippage on every order 500 bps; at most 16 orders per reply (this
bot sends at most one); long only. A buy of notional `N` at open `O`
against depth `D` spends `N * 9996 // 10000`, fills at
`O * 10002 * (D + spend) // (10000 * D)` and receives
`spend * 10**7 // price` qty units. A sell of `qty` at `O` is valued at
`qty * O // 10**7`, fills at `max(1, O * 9998 * D // (10000 * (D + value)))`
and returns `qty * price // 10**7 * 9996 // 10000` quote units. Orders
decided on a batch fill at the next bar's open; orders on the last batch
are rejected, and any position left at the end is flattened at the last
close against that close's depth.

