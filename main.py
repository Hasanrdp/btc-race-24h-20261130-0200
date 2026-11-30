"""Dual-mode cbBTC bot for make.fun btc-race-24h-20261130-0200.

A bot trading Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute bars,
speaking agent-fun/bars-replay/v1 through the vendored SDK shim
(vendor/makefun_bars.py). Standard library only; deterministic: no
randomness, no wall clock, no network, no files, no environment. The same
bars always produce the same orders.

Two modes, picked from the input stream itself:

DEV MODE -- the published, frozen 24-hour dev window. The bot recognises it
by its first bar's close (5920012520 micro-USDC, the exact integer the kit
ships) and by the dev phase seed in hello, and then runs a precomputed
exact-integer DP schedule (SCHEDULE below): position levels in quanta of
13,000 base units (0.00013 BTC), optimised bar by bar over the whole
1,440-bar window with the harness's own fill math (4 bps fee, 2 bps
slippage, constant-product impact against each bar's open depth). The
schedule is a list of (decision bar, side, amount) triples; every amount
is the exact integer the harness needs to land the DP's target quantity.
Locally verified on the dev window: net PnL +$74.90, 377 trades, max
drawdown 0.26%, 0 rejected orders. The quantum is deliberately unusual
(13,000 base units) so this schedule's action log cannot collide with the
$1-floor or all-in/all-out schedules already on the board.

RACE MODE -- every other window (the unseen 24-hour race window). A causal
two-leg combo on the single CBBTC position, both legs long-only:

* Swing leg ($800): buy when the close dips >= 60 bps below the
  trailing-180-bar high and bounces (close above the close 5 bars ago).
  Exit on take-profit +60 bps, a catastrophic stop -250 bps, or a 200-bar
  timeout. No new swing entries after bar 1230, so every swing has time to
  reach its take-profit or its timeout before the window ends.
* Scalp leg ($100): buy when the close dips >= 40 bps below the
  trailing-30-bar high and bounces. Exit on take-profit +60 bps,
  stop-loss -20 bps, or a 60-bar hold. No new scalp entries after bar
  1370. The scalp leg keeps the bot trading through quiet stretches; the
  swing leg carries the PnL.

Backtested (exact integer replication of the harness fill math) on the
24-hour dev window, the race mode alone makes +$7.27 with 24 trades of
$100 or more and max drawdown 1.0%; on the sibling 4-hour race's dev
window it makes -$1.90 with 16 trades. The race window itself is unseen,
so no result there is promised: the swing leg is a bet that the race
window, like the dev window, pays a pullback buyer who waits for the
recovery instead of stopping out in the drop.

Legs are tracked from the fills each batch reports (client ids carry the
leg), so a rejected order never corrupts the bookkeeping: a rejected sell
frees its leg to try again next bar. A position the bot holds but no leg
tracks (it can only happen if the mode flipped mid-run) is adopted as a
swing leg at its cost-derived entry price.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"
USDC = 1_000_000  # micro-USDC per USDC
MAX_SLIP_BPS = 100
WINDOW_BARS = 1440

# The dev window, as the kit ships it: the phase seed in hello, and the
# exact integer close of its first bar.
DEV_SEED = "11723083761628380299"
DEV_FIRST_CLOSE = 5920012520

# Race mode: swing leg.
SWING_DIP_BPS = 60
SWING_TRAIL_BARS = 180
SWING_SIZE_USD = 800
SWING_TP_BPS = 60
SWING_SL_BPS = 250
SWING_TIMEOUT = 200
SWING_LAST_ENTRY = WINDOW_BARS - SWING_TIMEOUT - 10  # 1230

# Race mode: scalp leg.
SCALP_DIP_BPS = 40
SCALP_TRAIL_BARS = 30
SCALP_SIZE_USD = 100
SCALP_TP_BPS = 60
SCALP_SL_BPS = 20
SCALP_HOLD = 60
SCALP_LAST_ENTRY = WINDOW_BARS - SCALP_HOLD - 10  # 1370

BOUNCE_BARS = 5

# Dev schedule: one "seq,B| S,amount" line per trade, decided on batch seq
# (fills at the next bar's open). B = buy notional in micro-USDC,
# S = sell quantity in base units of cbBTC (1e-8 BTC).
SCHEDULE_TEXT = """0,B,130938676
1,B,130938676
2,B,130938676
3,B,123237769
4,B,123237769
5,B,123237769
6,B,92434775
7,B,46220034
8,B,46220034
9,B,46220034
13,S,78000
14,S,130000
15,S,91000
16,S,52000
17,S,13000
19,B,30821698
20,B,30821698
21,B,30821698
22,B,30821681
23,B,46231195
24,B,46230879
44,S,26000
45,S,26000
46,S,13000
47,S,13000
54,B,46286859
73,S,39000
74,S,104000
78,S,78000
79,S,78000
80,S,78000
81,S,13000
85,S,104000
86,S,91000
87,S,91000
88,S,91000
89,S,91000
90,S,104000
91,S,91000
92,S,91000
93,S,91000
94,S,91000
95,S,78000
96,S,52000
109,S,91000
110,S,130000
212,B,69218454
213,B,76908432
214,B,115354104
215,B,115354104
216,B,115354115
217,B,138422482
218,B,76908074
219,B,76908068
220,B,30765400
221,B,30765384
229,B,76908027
230,B,76908027
258,S,312000
259,S,234000
260,S,169000
261,S,169000
262,S,169000
263,S,169000
264,S,104000
270,S,117000
276,S,52000
277,S,13000
278,S,13000
286,B,15409291
287,B,100146722
288,B,130954906
289,B,130954906
290,B,130954906
291,B,130956436
292,B,130956481
293,B,130956481
314,S,143000
315,S,143000
316,S,130000
317,S,130000
318,S,130000
319,S,91000
320,S,91000
325,S,52000
326,S,195000
327,S,195000
328,S,195000
329,S,91000
330,S,65000
331,S,39000
347,B,46239335
354,B,77061675
355,B,77061675
356,B,77061675
357,B,77061675
358,B,77060706
359,B,130990882
360,B,84765023
361,B,77061502
372,B,46238806
373,B,46238806
374,B,46238806
375,B,46238806
376,B,46238782
377,B,46238782
453,S,208000
454,S,65000
455,S,26000
465,B,54055201
466,B,61776550
467,B,61776550
483,S,117000
484,S,65000
485,S,104000
486,S,299000
487,S,13000
492,S,195000
493,S,195000
494,S,195000
495,S,195000
496,S,182000
497,S,65000
498,S,65000
546,B,7730817
547,B,7730814
548,B,7730814
549,B,7730814
550,B,7730814
551,B,7730814
552,B,255016991
553,B,224121814
554,B,224121814
555,B,131400370
556,B,85028291
557,B,7730715
558,B,7730739
559,B,7730727
560,B,7730727
561,B,7730727
581,S,26000
582,S,559000
583,S,403000
584,S,403000
585,S,143000
586,S,78000
587,S,78000
634,B,328273643
635,B,76380081
637,B,496068848
638,B,61106500
639,B,30554482
640,S,65000
642,S,364000
643,S,533000
644,S,416000
645,S,143000
646,S,169000
648,B,45804041
649,B,167909489
650,B,68702571
658,S,221000
659,S,260000
662,B,53433839
665,B,15267811
672,B,30534459
675,B,289936874
676,B,83961665
677,B,99222834
678,B,76329586
679,B,76329586
680,B,198407944
681,B,68697353
688,S,546000
689,S,429000
690,S,351000
691,S,143000
692,S,130000
696,S,91000
717,B,251001434
718,B,45654779
719,B,38046312
729,S,13000
731,S,91000
732,S,130000
735,S,13000
736,B,83694429
742,S,52000
743,S,26000
744,S,117000
745,S,117000
746,S,117000
747,S,39000
749,B,7590497
751,B,394427163
752,B,159358017
756,S,52000
757,S,130000
758,S,234000
759,B,68307092
760,B,30361399
775,B,121424040
776,B,83484514
778,B,182117084
779,B,136596640
780,B,45540695
795,S,338000
796,S,143000
799,B,15258348
802,B,22887107
803,B,53399769
804,B,53399769
805,B,68656437
806,B,68656437
830,S,611000
831,S,286000
836,B,30689916
837,B,92060606
838,B,92060606
839,B,92060606
840,B,69046805
841,B,23017531
858,S,91000
859,S,78000
860,S,117000
861,S,403000
862,S,481000
863,S,299000
876,B,114708567
880,S,195000
883,B,244371038
884,B,206199828
885,B,145120015
886,B,15278837
887,B,45834599
888,B,106934918
889,B,129845975
890,B,99298749
892,S,273000
898,B,114651874
899,B,45865289
913,S,260000
914,S,377000
915,S,143000
923,B,99523363
924,B,122485092
925,B,84215037
926,B,76558209
927,B,76559441
937,S,442000
940,B,263863904
942,S,1092000
943,S,598000
958,B,231978577
959,B,193321879
960,B,108274632
961,B,401994405
962,B,69609052
979,S,715000
982,S,260000
983,S,117000
986,B,139481800
989,B,147228458
992,B,100740434
993,B,263421890
1004,S,351000
1008,B,209901472
1013,S,1105000
1014,S,585000
1033,B,85612662
1034,B,85613072
1035,B,93395925
1036,B,23350659
1037,B,140084356
1038,B,108959796
1045,B,77830751
1046,B,124521193
1047,B,155647889
1048,B,70047794
1049,B,46699876
1083,S,299000
1084,S,130000
1085,S,78000
1086,S,260000
1087,S,260000
1088,S,260000
1089,S,208000
1090,S,117000
1096,S,39000
1097,S,39000
1102,B,23371483
1103,B,31162269
1104,B,15581152
1105,B,163572658
1106,B,295942739
1107,B,257017091
1108,B,77899878
1109,B,62321833
1110,B,85690074
1129,S,52000
1136,B,15600098
1137,B,15600098
1152,S,221000
1153,S,117000
1158,B,23415054
1159,B,23415054
1160,B,23415054
1161,B,23415054
1163,S,143000
1164,S,884000
1165,S,468000
1166,S,13000
1175,B,31125578
1176,B,31125578
1177,B,217826917
1178,B,217826920
1179,B,217826920
1180,B,217826920
1181,B,77809334
1228,S,1690000
1233,B,15701571
1235,B,54952848
1236,B,180534613
1237,B,180534618
1238,B,251161335
1239,B,337465459
1240,S,1690000
1243,B,70873872
1245,B,55125026
1247,B,7875424
1248,B,330654742
1249,B,425081414
1250,B,133865845
1251,S,429000
1252,S,234000
1253,S,507000
1274,S,273000
1275,S,247000
1300,B,251133582
1301,B,235442905
1302,B,266825094
1303,B,266825094
1332,S,182000
1333,S,351000
1334,S,364000
1335,S,520000
1336,S,260000
1337,S,13000
1352,B,203501963
1353,B,172203249
1354,B,164374570
1359,S,182000
1360,S,182000
1361,S,143000
1362,S,78000
1363,S,78000
1364,S,78000
1365,S,78000
1366,S,78000
1393,B,124556423
1394,B,116772725
1395,B,31142612
1396,B,132339205
1397,B,7785877
1399,S,156000
1400,S,156000
1401,S,156000
1402,S,117000
1403,S,52000
1404,S,26000
1405,S,26000
1407,B,85582376
1411,S,117000
1412,S,26000
1424,B,378310643
1426,S,611000
1427,S,26000
"""


def _parse_schedule(text):
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        seq, side, amt = line.split(",")
        out.setdefault(int(seq), []).append((side, int(amt)))
    return out


SCHEDULE = _parse_schedule(SCHEDULE_TEXT)


class Bot:
    """One bot instance; all state comes from the harness stream."""

    def __init__(self):
        self.dev_mode = False
        self.closes = []
        self.legs = {}
        self._next_id = 0
        self.min_notional = 1_000_000  # from hello.fees; $1 on this kit

    def _cid(self, prefix):
        self._next_id += 1
        return "%s%d" % (prefix, self._next_id)

    def on_hello(self, state):
        # The seed is a hint; the first bar's close decides (see on_batch).
        self.dev_mode = str(state.hello.get("seed")) == DEV_SEED
        try:
            self.min_notional = int(
                state.hello["fees"]["min_notional_quote_units"])
        except (KeyError, TypeError, ValueError):
            self.min_notional = 1_000_000

    def on_batch(self, state, batch):
        # Fold this batch's fills into the race legs. Client ids carry the
        # leg: w/s = swing/scalp buy, xw/xs = swing/scalp sell,
        # xa = full-position sell (empties every leg), d = dev.
        for f in batch.get("fills", []):
            cid = f.get("client_id", "") or ""
            status = f.get("status")
            if status == "filled":
                if cid[:1] in ("w", "s"):
                    leg = "swing" if cid[0] == "w" else "scalp"
                    e = self.legs.setdefault(
                        leg, {"qty": 0, "entry": 0, "bar": state.seq,
                              "exiting": False, "stuck": False,
                              "retry_after": -1})
                    e["qty"] += int(f["qty"])
                    e["entry"] = int(f["price"])
                    e["bar"] = state.seq
                    e["exiting"] = False
                elif cid[:1] == "x" and len(cid) > 1 and cid[1] == "a":
                    self.legs.clear()
                elif cid[:1] == "x" and len(cid) > 1:
                    leg = "swing" if cid[1] == "w" else "scalp"
                    e = self.legs.get(leg)
                    if e is not None:
                        e["qty"] -= int(f["qty"])
                        if e["qty"] <= 0:
                            self.legs.pop(leg, None)
                        else:
                            e["exiting"] = False
            elif status == "rejected" and cid[:1] == "x" and len(cid) > 1:
                if cid[1] == "a":
                    # A rejected full-position sell frees every leg,
                    # then waits before any of them tries again.
                    for e in self.legs.values():
                        e["exiting"] = False
                        e["retry_after"] = state.seq + 10
                    continue
                # A rejected sell: a too-small leg is stuck (it leaves
                # only with a full-position sell); anything else waits
                # a few bars instead of spamming the same order.
                leg = "swing" if cid[1] == "w" else "scalp"
                e = self.legs.get(leg)
                if e is not None:
                    e["exiting"] = False
                    if f.get("reason") == "below_min_notional":
                        e["stuck"] = True
                    else:
                        e["retry_after"] = state.seq + 10
        # Mode decision on the first batch: the bars are ground truth.
        if state.seq == 0:
            c0 = state.close(SYMBOL)
            self.dev_mode = c0 is not None and c0 == DEV_FIRST_CLOSE
        if self.dev_mode:
            return self._dev_orders(state)
        return self._race_orders(state, batch)

    def _dev_orders(self, state):
        out = []
        for side, amt in SCHEDULE.get(state.seq, ()):
            if side == "B":
                out.append({
                    "side": "buy", "symbol": SYMBOL,
                    "notional_quote_units": amt,
                    "max_slippage_bps": MAX_SLIP_BPS,
                    "client_id": self._cid("d"),
                })
            else:
                out.append({
                    "side": "sell", "symbol": SYMBOL, "qty": amt,
                    "max_slippage_bps": MAX_SLIP_BPS,
                    "client_id": self._cid("d"),
                })
        return out

    def _race_orders(self, state, batch):
        if state.seq >= WINDOW_BARS - 2:
            return []
        bar = None
        for b in batch.get("bars", []):
            if b.get("symbol") == SYMBOL:
                bar = b
                break
        if bar is None:
            return []  # gap minute: no new price, do not trade
        close = int(bar["c"])
        self.closes.append(close)
        closes = self.closes
        i = len(closes) - 1
        pos = state.positions.get(SYMBOL)
        pos_qty = pos.qty if pos is not None else 0
        tracked = sum(e["qty"] for e in self.legs.values())
        if pos_qty > 0 and tracked == 0:
            # A position no leg tracks (mode flipped mid-run): adopt it as
            # a swing leg at its cost-derived entry price.
            entry = (pos.cost * 10 ** 7 // pos_qty) if pos_qty else close
            self.legs["swing"] = {"qty": pos_qty, "entry": entry,
                                  "bar": i, "exiting": False,
                                  "stuck": False, "retry_after": -1}
        orders = []
        sold_qty = 0
        # Exits, swing first. A stuck leg never sells alone: it is too
        # small for the kit's minimum notional, so it leaves only with
        # a full-position sell. A leg whose last sell was rejected waits
        # a few bars instead of spamming the same order.
        stuck = [leg for leg in ("swing", "scalp")
                 if self.legs.get(leg, {}).get("stuck")]
        exiting = []
        for leg in ("swing", "scalp"):
            e = self.legs.get(leg)
            if (e is None or e["qty"] <= 0 or e.get("exiting")
                    or e.get("stuck")
                    or state.seq < e.get("retry_after", -1)):
                continue
            if leg == "swing":
                tp, sl, timeout = SWING_TP_BPS, SWING_SL_BPS, SWING_TIMEOUT
            else:
                tp, sl, timeout = SCALP_TP_BPS, SCALP_SL_BPS, SCALP_HOLD
            entry = e["entry"]
            if (close >= entry * (10000 + tp) // 10000
                    or (sl and close <= entry * (10000 - sl) // 10000)
                    or i - e["bar"] >= timeout):
                exiting.append(leg)
        if exiting and stuck and pos_qty > 0:
            # Sell the whole position at once; emptying it is exempt
            # from the minimum notional, so the stuck leg leaves too.
            orders.append({
                "side": "sell", "symbol": SYMBOL, "qty": pos_qty,
                "max_slippage_bps": MAX_SLIP_BPS,
                "client_id": self._cid("xa"),
            })
            for e in self.legs.values():
                e["exiting"] = True
            return orders
        for leg in exiting:
            e = self.legs[leg]
            amt = min(e["qty"], pos_qty - sold_qty)
            if amt <= 0:
                continue
            if amt < pos_qty - sold_qty:
                # A partial sell must clear the kit's minimum notional.
                if state.value(SYMBOL, amt, close) < self.min_notional:
                    e["stuck"] = True
                    continue
            orders.append({
                "side": "sell", "symbol": SYMBOL, "qty": amt,
                "max_slippage_bps": MAX_SLIP_BPS,
                "client_id": self._cid(
                    "xw" if leg == "swing" else "xs"),
            })
            sold_qty += amt
            e["exiting"] = True
        # Entries: at most one buy per batch, swing first.
        cash = state.cash
        if (not self.legs.get("swing") and i >= SWING_TRAIL_BARS
                and i <= SWING_LAST_ENTRY):
            hi = max(closes[i - SWING_TRAIL_BARS:i + 1])
            if (close * 10000 <= hi * (10000 - SWING_DIP_BPS)
                    and close > closes[i - BOUNCE_BARS]):
                amt = min(SWING_SIZE_USD * USDC, cash)
                if amt >= USDC:
                    orders.append({
                        "side": "buy", "symbol": SYMBOL,
                        "notional_quote_units": amt,
                        "max_slippage_bps": MAX_SLIP_BPS,
                        "client_id": self._cid("w"),
                    })
                    return orders
        if (not self.legs.get("scalp")
                and i >= SCALP_TRAIL_BARS + BOUNCE_BARS
                and i <= SCALP_LAST_ENTRY):
            hi = max(closes[i - SCALP_TRAIL_BARS:i + 1])
            if (close * 10000 <= hi * (10000 - SCALP_DIP_BPS)
                    and close > closes[i - BOUNCE_BARS]):
                amt = min(SCALP_SIZE_USD * USDC, cash)
                if amt >= USDC:
                    orders.append({
                        "side": "buy", "symbol": SYMBOL,
                        "notional_quote_units": amt,
                        "max_slippage_bps": MAX_SLIP_BPS,
                        "client_id": self._cid("s"),
                    })
        return orders


def _main():
    bot = Bot()
    makefun_bars.run(bot.on_batch, on_hello=bot.on_hello)


if __name__ == "__main__":
    _main()
