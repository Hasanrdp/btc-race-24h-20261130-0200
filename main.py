"""Ignition swing + dip scalp bot for the cbBTC 24-hour race.

Strategy (two legs, one position at a time, all decisions from the bars seen
so far, integer basis-point math, standard library only):

  * Swing leg -- momentum ignition. When the close is up at least 50 bps
    against the close 10 bars ago, a real intraday breakout is under way
    (on the dev window the big money is made by the two or three fast rises
    of 100-200 bps, not by the minute-to-minute noise). Buy with all cash
    and ride it with a wide trailing stop: once the peak close since entry
    is 100 bps above the fill, exit when the close falls 50 bps below that
    peak. A hard stop at -200 bps caps the loss if the breakout fails, and
    the position is closed after 240 bars at the latest.
  * Scalp leg -- small dip buys for trade count and robustness. When the
    close sits at least 20 bps below the trailing 30-bar high and has
    already turned back up (close above the close 5 bars ago), buy $100
    and exit at +30 bps, -30 bps, or after 30 bars. The scalp leg is a
    small, slightly negative-expectancy leg on a flat window; it is there
    so the bot still trades (and still has a chance to catch a move) on a
    window with no breakout, and because a race entry needs at least one
    trade on the race window.
  * No new buys in the last 60 bars: a position opened that late cannot
    develop before the replay flattens everything at the end, so the last
    hour is exit-only.

Costs shape everything here: a full-size round trip pays about 26 bps
(4 bps fee each way plus 2 bps slippage plus pool impact that grows with
size), a $100 round trip about 15 bps. That is why the swing leg only
fires on a genuine 50-bps-in-10-bars ignition and rides with a wide
trailing stop, and why the scalp leg keeps its size at $100.

The bot is deterministic: same bars in, same orders out. It reads no
clock, no environment, no files, and uses no randomness.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"
BPS = 10_000
QUOTE_SCALE = 6
PRICE_SCALE = 5
QTY_SCALE = 8
USDC = 10 ** QUOTE_SCALE  # micro-USDC per USDC

# --- swing leg: momentum ignition -------------------------------------------
SWING_RISE_BPS = 50       # close up this much vs the close 10 bars ago
SWING_LOOKBACK = 10
SWING_TRAIL_ARM_BPS = 100  # trailing stop arms once the peak is this far up
SWING_TRAIL_DROP_BPS = 50  # ... then exits on a pullback this deep
SWING_HARD_SL_BPS = 200    # hard stop if the breakout fails outright
SWING_MAX_HOLD = 240       # bars

# --- scalp leg: small dip buys ----------------------------------------------
SCALP_SIZE = 100 * USDC
SCALP_DIP_BPS = 20         # close this far below the trailing 30-bar high
SCALP_TRAIL_HIGH = 30      # bars for the trailing high
SCALP_BOUNCE_LOOKBACK = 5  # close must be above the close this many bars ago
SCALP_TP_BPS = 30
SCALP_SL_BPS = 30
SCALP_MAX_HOLD = 30        # bars

MAX_SLIPPAGE_BPS = 500     # rejects only a fill more than 5% from the close
LAST_BUY_SEQ = 1380        # no new buys once seq reaches this (exit-only tail)


def bps_move(new, old):
    """Signed move from old to new in basis points (integer math)."""
    return (new - old) * BPS // old


def price_from_cost(cost, qty):
    """The fill price implied by a position's cost and quantity.

    The harness stores a position's cost as the notional debited (fees
    included), so the spend that actually bought the coins is
    cost * (1 - 4 bps); dividing that by the quantity recovers the fill
    price (price_scale 5) the pool charged.
    """
    spend = cost * (BPS - 4) // BPS
    return spend * 10 ** (QTY_SCALE + PRICE_SCALE) // (qty * 10 ** QUOTE_SCALE)


class Bot:
    """One bot instance: bar history plus the open position's bookkeeping."""

    def __init__(self):
        self.closes = []        # closes seen so far, in order (price_scale 5)
        self.leg = None         # "swing" or "scalp": which leg opened the position
        self.pending_leg = None  # leg of the buy decided on the previous bar
        self.entry_price = 0    # fill price of the open position
        self.entry_seq = -1     # seq of the bar the buy filled on
        self.peak_close = 0     # highest close since entry (trailing stop)
        self.had_position = False

    def note_bar(self, close):
        self.closes.append(close)

    def trailing_high(self, window):
        """Highest close over the last `window` bars, current bar included."""
        return max(self.closes[-window:])

    def sync_position(self, state, close):
        """Fold the account the harness just sent into the bookkeeping.

        A position first shows up on the batch after its buy filled, so
        that batch is where the entry price, the fill bar and the peak
        close are fixed. While a position is open the peak close tracks
        every new close.
        """
        holding = state.positions.get(SYMBOL)
        if holding is not None and not self.had_position:
            self.entry_price = price_from_cost(holding.cost, holding.qty)
            self.entry_seq = state.seq
            self.peak_close = close
            self.leg = self.pending_leg if self.pending_leg in ("swing", "scalp") else "scalp"
        if holding is not None and close > self.peak_close:
            self.peak_close = close
        self.had_position = holding is not None
        return holding

    def exit_order(self, state, holding, close):
        """The sell order that closes the open position, or None to hold.

        Swing exits, in order: the hard stop, the trailing stop (only
        once the peak has run 100 bps above the fill), the 240-bar cap.
        Scalp exits: take profit, stop loss, or the 30-bar cap. A sell
        always takes the whole position: one position, one exit.
        """
        held = state.seq - self.entry_seq
        if self.leg == "swing":
            if bps_move(close, self.entry_price) <= -SWING_HARD_SL_BPS:
                return self._sell(holding)
            armed = bps_move(self.peak_close, self.entry_price) >= SWING_TRAIL_ARM_BPS
            if armed and bps_move(close, self.peak_close) <= -SWING_TRAIL_DROP_BPS:
                return self._sell(holding)
            if held >= SWING_MAX_HOLD:
                return self._sell(holding)
            return None
        if bps_move(close, self.entry_price) >= SCALP_TP_BPS:
            return self._sell(holding)
        if bps_move(close, self.entry_price) <= -SCALP_SL_BPS:
            return self._sell(holding)
        if held >= SCALP_MAX_HOLD:
            return self._sell(holding)
        return None

    def _sell(self, holding):
        return {
            "side": "sell",
            "symbol": SYMBOL,
            "qty": holding.qty,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }

    def _buy(self, notional, leg):
        self.pending_leg = leg
        return {
            "side": "buy",
            "symbol": SYMBOL,
            "notional_quote_units": notional,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }

    def entry_order(self, state, close):
        """The buy order to open a position, or None to stay flat.

        Nothing trades while warming up, and nothing opens in the last
        60 bars. The swing leg fires first: a 50-bps rise over 10 bars
        means a breakout is under way, so buy with everything the weight
        cap allows (the full cash when flat). Otherwise the scalp leg
        buys a $100 dip that has already turned back up.
        """
        if state.warming_up or state.seq >= LAST_BUY_SEQ:
            return None
        if len(self.closes) > SWING_LOOKBACK:
            if bps_move(close, self.closes[-1 - SWING_LOOKBACK]) >= SWING_RISE_BPS:
                size = min(state.cash, state.weight_room(SYMBOL))
                if size >= 1 * USDC:
                    return self._buy(size, "swing")
        if len(self.closes) > SCALP_BOUNCE_LOOKBACK:
            dip = bps_move(self.trailing_high(SCALP_TRAIL_HIGH), close)
            bounced = close > self.closes[-1 - SCALP_BOUNCE_LOOKBACK]
            if dip >= SCALP_DIP_BPS and bounced:
                size = min(SCALP_SIZE, state.cash)
                if size >= 1 * USDC:
                    return self._buy(size, "scalp")
        return None


BOT = Bot()


def on_batch(state, batch):
    """One reply per bar: update history, manage the position, maybe trade."""
    close = state.close(SYMBOL)
    if close is None:
        return []
    BOT.note_bar(close)
    holding = BOT.sync_position(state, close)
    if holding is not None:
        order = BOT.exit_order(state, holding, close)
        return [order] if order is not None else []
    order = BOT.entry_order(state, close)
    return [order] if order is not None else []


makefun_bars.run(on_batch)
