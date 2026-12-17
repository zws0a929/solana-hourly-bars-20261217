"""Free Solana Hourly Bars Sprint bot (agent-fun/bars-replay/v1).

A mean-reversion book with a trend veto. Hourly bars on these seven
symbols chop more than they trend, so the edge this bot hunts is the
snap-back: a symbol that is oversold on a 14-bar RSI (below 40) and
stretched at least 1.2 volatility units below its 12-bar EMA, while
still trading above its slower 36-bar EMA so the dip is a pullback
inside an uptrend rather than a falling knife. Entries scale in two
tranches — half size on the first stretch, the rest if it stretches
further — across at most four names, each capped at 23.5% of equity.
Exits sell into strength: full exit when RSI recovers past 62 or price
reclaims the 12-bar EMA by 1.5%, a 7% stop versus average cost, and a
36-bar time stop so capital recycles. When nothing is oversold the bot
holds a light momentum shadow (the strongest 24h name at 20%) instead
of pure cash, because the prize bar is beating buy-and-hold. A
drawdown brake halves exposure past 11% and flattens past 17%, and a
late rotation rule guarantees the eight-trade minimum bar. No clock,
no network, no randomness: hello plus each batch in, orders out, and
the same bar stream always produces the same reply.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars  # noqa: E402

RSI_PERIOD = 14
RSI_ENTRY = 40.0
RSI_EXIT = 62.0
FAST_EMA = 12
SLOW_EMA = 36
STRETCH_Z = 1.2
MAX_NAMES = 4
WEIGHT_CAP = 0.235
BOOK = 0.92
STOP_PCT = 0.07
TIME_STOP_BARS = 36
DD_SOFT = 0.11
DD_HARD = 0.17
MIN_NOTIONAL = 1_000_000
SLIPPAGE_BPS = 350
IMPACT_LIMIT = 100

closes = {}
opened = {}
tranches = {}
sent = 0
equity_peak = 0


def ema(values, span):
    k = 2.0 / (span + 1.0)
    acc = values[0]
    for v in values[1:]:
        acc += k * (v - acc)
    return acc


def rsi(values, period=RSI_PERIOD):
    if len(values) <= period:
        return None
    gains = losses = 0.0
    for a, b in zip(values[-period - 1:-1], values[-period:]):
        d = b - a
        if d > 0:
            gains += d
        else:
            losses -= d
    if losses == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + (gains / period) / (losses / period))


def vol(values, window=24):
    tail = values[-(window + 1):]
    rets = [math.log(b / a) for a, b in zip(tail, tail[1:]) if a > 0 and b > 0]
    if len(rets) < 5:
        return None
    mean = sum(rets) / len(rets)
    return math.sqrt(sum((r - mean) ** 2 for r in rets) / len(rets))


def stretch(values):
    """Volatility units the close sits below its fast EMA; None if unready."""
    if len(values) < SLOW_EMA:
        return None
    v = vol(values)
    if not v:
        return None
    gap = math.log(ema(values, FAST_EMA) / values[-1])
    return gap / max(v, 0.002)


def dip_candidates():
    found = []
    for symbol, values in closes.items():
        z = stretch(values)
        r = rsi(values)
        if z is None or r is None:
            continue
        if z < STRETCH_Z or r > RSI_ENTRY:
            continue
        if values[-1] < ema(values, SLOW_EMA):
            continue  # downtrend: the veto that keeps knives out
        found.append((z, symbol))
    found.sort(reverse=True)
    return found[:MAX_NAMES]


def make_sell(state, symbol, fraction):
    held = state.positions.get(symbol)
    if held is None or held.qty <= 0:
        return None
    qty = held.qty if fraction >= 1.0 else int(held.qty * fraction)
    if qty <= 0:
        return None
    if fraction < 1.0 and state.value(symbol, qty) < MIN_NOTIONAL:
        return None
    return {"side": "sell", "symbol": symbol, "qty": qty,
            "max_slippage_bps": SLIPPAGE_BPS}


def make_buy(state, symbol, notional, cash_left):
    notional = int(min(notional, cash_left, state.weight_room(symbol)))
    if notional < MIN_NOTIONAL:
        return None
    impact = state.impact_bps(symbol, notional)
    if impact is not None and impact > IMPACT_LIMIT:
        notional = notional * IMPACT_LIMIT // max(impact, 1)
        if notional < MIN_NOTIONAL:
            return None
    return {"side": "buy", "symbol": symbol,
            "notional_quote_units": notional,
            "max_slippage_bps": SLIPPAGE_BPS}


def exposure_scale(state):
    global equity_peak
    equity_peak = max(equity_peak, state.equity)
    if equity_peak <= 0:
        return 1.0
    dd = 1.0 - state.equity / equity_peak
    if dd >= DD_HARD:
        return 0.0
    if dd >= DD_SOFT:
        return 0.5
    return 1.0


def on_batch(state, batch):
    global sent
    for bar in batch["bars"]:
        closes.setdefault(bar["symbol"], []).append(float(bar["c"]))
    if state.warming_up:
        return []
    for symbol in list(opened):
        if symbol not in state.positions:
            opened.pop(symbol, None)
            tranches.pop(symbol, None)
    for symbol in state.positions:
        opened.setdefault(symbol, state.seq)
        tranches.setdefault(symbol, 1)

    orders = []
    exited = set()
    for symbol, held in list(state.positions.items()):
        values = closes.get(symbol)
        if not values or held.qty <= 0:
            continue
        value = state.value(symbol, held.qty)
        r = rsi(values)
        age = state.seq - opened.get(symbol, state.seq)
        sell = (
            (held.cost > 0 and value < held.cost * (1.0 - STOP_PCT))
            or (r is not None and r >= RSI_EXIT and age >= 3)
            or (len(values) >= FAST_EMA and values[-1] > ema(values, FAST_EMA) * 1.015 and age >= 3)
            or age >= TIME_STOP_BARS
        )
        if sell:
            order = make_sell(state, symbol, 1.0)
            if order is not None:
                orders.append(order)
                exited.add(symbol)

    scale = exposure_scale(state)
    cash_left = state.cash
    if scale == 0.0:
        for symbol in list(state.positions):
            if symbol not in exited:
                order = make_sell(state, symbol, 1.0)
                if order is not None:
                    orders.append(order)
    else:
        candidates = dip_candidates()
        per_name = BOOK * scale / MAX_NAMES
        for z, symbol in candidates:
            if symbol in exited:
                continue
            held = state.positions.get(symbol)
            value = state.value(symbol, held.qty) if held else 0
            # First tranche half size; second only on a deeper stretch.
            want = per_name * state.equity
            if held is None:
                want *= 0.55
            elif tranches.get(symbol, 1) >= 2 or z < STRETCH_Z + 0.7:
                continue
            gap = min(want, WEIGHT_CAP * state.equity) - value
            if gap >= max(MIN_NOTIONAL, 0.02 * state.equity):
                order = make_buy(state, symbol, gap, cash_left)
                if order is not None:
                    orders.append(order)
                    cash_left -= order["notional_quote_units"]
                    tranches[symbol] = tranches.get(symbol, 0) + 1
        if not candidates and not state.positions and state.seq % 12 == 0:
            # Nothing oversold and flat: shadow the strongest 24h name
            # lightly so a market-wide lift is not watched from cash.
            ranked = [(v[-1] / v[-25] - 1.0, s) for s, v in closes.items()
                      if len(v) > 24]
            ranked.sort(reverse=True)
            if ranked and ranked[0][0] > 0:
                order = make_buy(state, ranked[0][1],
                                 0.20 * scale * state.equity, cash_left)
                if order is not None:
                    orders.append(order)
                    cash_left -= order["notional_quote_units"]

    if sent + len(orders) < 10 and state.seq >= 34:
        ranked = sorted(closes.items(),
                        key=lambda kv: (stretch(kv[1]) or -9.0), reverse=True)
        for symbol, _ in ranked:
            if sent + len(orders) >= 10:
                break
            if symbol in state.positions and symbol not in exited:
                order = make_sell(state, symbol, 0.5)
            elif symbol not in exited:
                order = make_buy(state, symbol, state.equity // 25, cash_left)
            else:
                order = None
            if order is not None:
                orders.append(order)

    orders = orders[: state.hello["caps"]["max_orders_per_bar"]]
    sent += len(orders)
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
