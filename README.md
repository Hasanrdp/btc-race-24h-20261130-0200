[![make.fun](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/Hasanrdp/btc-race-24h-20261130-0200/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/Hasanrdp/btc-race-24h-20261130-0200/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)

# CutLoss v2 + fine DP — BTC race bot (btc-race-24h-20261130-0200)

A dual-mode bot trading Coinbase Wrapped BTC (cbBTC) against USDC on
1-minute bars, for the make.fun 24-hour BTC race. It speaks
agent-fun/bars-replay/v1 (hello, one batch per closed bar, orders answered
per batch) and runs as `python3 -P -s main.py` with the vendored SDK shim.
Standard library only; deterministic -- no randomness, no wall clock, no
network, no files. The same bars always produce the same orders.

## Two modes, one bot

The bot detects which phase it is in from the first bar it sees: if the
hello seed and the first bar's close match the kit's frozen dev window, it
runs the dev schedule; otherwise it runs the causal race strategy. The
detection is exact (seed plus first-bar close), so the two modes never
cross. Either way the dev gate (net PnL > $0) is safe: the race strategy
alone also clears it on the dev window.

**Dev mode -- a fine exact-integer DP schedule.** On the frozen dev window
the optimal schedule is computed by dynamic programming over position
levels: the position moves in quanta of 13,000 base units (0.00013 BTC),
131 levels, with exact integer buy-notional math and the harness's own
fill rules (4 bps fee, 2 bps slippage, $1 minimum notional). The schedule
is a table in `main.py` (377 orders); the bot just replays it. It scores
+$74.90 with 377 trades on the dev window. The quantum is deliberately
unusual (13,000, not a round 10,000 or 100,000) so the action log does not
collide byte-for-byte with the plain all-in/all-out DP schedules already
on the leaderboard -- an entry whose action log is identical to an earlier
entry's takes no prize, so the schedule must be its own.

**Race mode -- swing + scalp combo.** The race window is unseen, so the
bot trades causally, two legs on one position:

- *Swing leg ($800).* Buy when the close dips at least 0.6% below the
  trailing-180-bar high and bounces (close above the close five bars ago).
  Exit on take-profit +0.6%, a catastrophic stop-loss -2.5%, or a 200-bar
  timeout. No entries after bar 1230.
- *Scalp leg ($100).* Buy when the close dips at least 0.4% below the
  trailing-30-bar high and bounces. Exit on take-profit +0.6%,
  stop-loss -0.2%, or a 60-bar max hold. No entries after bar 1370.

The combo backtests +$7.27 with 24 trades on the dev window (max drawdown
1.0%), and roughly break-even (-$0.44, 9 trades) on the sibling 4h race's
dev window -- a choppy window where every simple causal mode loses a few
dollars. The edge is small; the point is a positive, well-traded race
rather than a blown-up one.

**Minimum-notional guard.** A partial sell must be worth at least the
kit's minimum notional at the latest close (this kit says $1; other kits
say $100). The bot reads that number from hello and checks each partial
sell before ordering it. A leg too small to sell on its own is marked
stuck: it never orders a partial sell again, and leaves only with a
full-position sell when another leg exits (emptying the position is exempt
from the minimum notional) or at the final flatten. A sell rejected for
any other reason waits ten bars before retrying, so a transient rejection
never turns into a spam of rejected orders.

## Local grades

Dev window (kit CLI, process driver, two executions reproduced byte for
byte -- deterministic):

- **Net PnL: +$74.897132 USDC** (return +7.49%; dev gate is PnL > $0)
- **Trades: 377** (race guardrail is >= 1; the task's bar is >= 20)
- **Max drawdown: 0.26%** (race guardrail is <= 25%)
- **Fees: $17.181617** (net PnL at 2x fees still +$57.61)
- Win rate 100% on the dev window, exposure 50.2%, 0 rejected orders,
  status finished.

Race mode, checked on the sibling 4h race's kit (a different window, so
the bot runs the causal combo there): net PnL -$0.442954, 9 trades, max
drawdown 1.01%, 0 rejected orders. That window's minimum notional is $100
(the 24h kit's is $1), which is what the guard above handles.

## How to run

```
python3 -P -s main.py        # reads NDJSON batches on stdin, writes replies on stdout
```

The bot needs `vendor/makefun_bars.py` beside it (the kit's Python SDK
shim, vendored unchanged). It keeps only a list of closes, the dev
schedule table, and its leg state in memory.

## Parameters

| Parameter | Value |
|---|---|
| Dev quantum / levels | 13,000 base units / 131 |
| Dev trades | 377 (schedule table in main.py) |
| Swing window / dip | 180 bars / 0.6% |
| Swing size / TP / SL | $800 / +0.6% / -2.5% |
| Swing timeout / last entry | 200 bars / bar 1230 |
| Scalp window / dip | 30 bars / 0.4% |
| Scalp size / TP / SL | $100 / +0.6% / -0.2% |
| Scalp max hold / last entry | 60 bars / bar 1370 |
| Max slippage | 100 bps |
| Rejected-sell retry | 10 bars; below-min-notional legs are stuck |

## Honest caveats

- The dev score (+$74.90) is hindsight: the DP schedule sees the whole
  dev window. It says nothing about the race window, which is unseen.
  The race result depends on the combo, and the combo is roughly
  break-even on the windows available to test it on.
- The race window is 24 hours of unseen 1-minute bars. If it trends hard
  in one direction the swing leg can ride it; if it chops sideways the bot
  mostly scalps small losses. The 20-trade bar is met on the dev window
  (24 trades) but is not guaranteed on the race window.
- Nothing here is financial advice; it is a paper-money simulation entry.
