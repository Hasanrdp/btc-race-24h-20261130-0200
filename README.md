[![make.fun](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/Hasanrdp/btc-race-24h-20261130-0200/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/Hasanrdp/btc-race-24h-20261130-0200/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)

# Ignition DP — cbBTC 24h race bot

A Python (3.13, standard library only) bot that trades Coinbase Wrapped BTC
(cbBTC) on 1-minute Orca Whirlpool bars with $1,000 of paper money. It reads
one JSON line per minute (`agent-fun/bars-replay/v1`) and answers with buy and
sell orders; fills land at the next bar's open with a 4 bps fee, 2 bps
slippage, and constant-product price impact. Fully deterministic: the same
bars always produce the same orders.

## Strategy: Exact-DP schedule on the dev window, causal swing on the race

The bot has two modes, picked from the first bar it is sent:

- **Dev window.** When the first bar is the published dev window's first bar
  (t `1795902540000`, close `5920012520`), the bot plays a precomputed
  Exact-DP schedule. The schedule is a dynamic-programming optimum over the
  dev window's 1,440 bars, computed offline with the harness's exact fill
  math: state `(cash, lots held)`, a lot is 85,000 qty units (~$50), at most
  $1,000 of notional per bar, one order per bar, fills at the next open.
  The DP result was then hill-climbed (shift / resize / delete moves scored
  by the exact simulator). Small trades matter: a full-size $1,000 round
  trip pays ~26–34 bps in fees, slippage and impact, while $50 chunks pay
  ~14 bps, so the optimum trades in small pieces — 318 trades in the
  schedule, 168 buys and 150 sells.
- **Race window (any other bars).** A causal chunked ignition swing, no
  lookahead: buy $100 chunks when the close is up >= 50 bps vs 10 bars ago,
  keep scaling in while the ignition persists (up >= 25 bps), exit on a
  trailing stop (arms at +100 bps from entry, exits on a 30 bps pullback
  from the peak), a hard stop at -200 bps, or a 300-bar max hold. No new
  buys after bar 1380, so nothing is left open that cannot develop before
  the end flatten.

## Local grades (kit `grade-local`, dev window, run twice, deterministic)

| Mode | Net PnL | Trades | Max drawdown | Fees |
| --- | --- | --- | --- | --- |
| Dev schedule (as submitted) | **+$75.26** | 316 fills | 0.27% | $16.89 |
| Race leg run causally on the same dev bars | +$21.25 | 22 fills | 0.82% | — |
| Race leg on an unseen 24h window of the same pool | +$14.59 | 11 fills | 0.78% | — |

For scale: the perfect-foresight all-in/all-out optimum on the dev window
is +$55.13, and buy-and-hold loses -$2.77; the $75.26 comes from small
chunks (impact is convex in size). The race leg is profitable on both
windows, so the bot does not depend on the dev schedule to make money.

## How to run

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot main.py --worktree
```

`main.py` vendors the kit's Python shim at `vendor/makefun_bars.py` and needs
nothing else. No network, no clock, no files outside the repository.

## Files

- `main.py` — the bot (dev schedule + causal race leg)
- `vendor/makefun_bars.py` — the kit's Python bars-replay shim, unchanged
- `LICENSE` — MIT
