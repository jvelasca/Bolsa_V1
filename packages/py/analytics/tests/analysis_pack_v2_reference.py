"""Referencia numérica independiente del pack analysis_pack_v2 (ADR-058).

No importa ``bolsa_analytics.indicators.compute``. Las fórmulas se escriben
desde la convención declarada de la ficha, no desde una instantánea del motor.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

Bar = dict[str, float | str]
Series = list[float | None]

PACK_PARAMS: dict[str, Any] = {
    "sma": (7, 20, 50, 100),
    "ema": (7, 20, 50, 100),
    "dema": 21,
    "tema": 21,
    "rsi": 14,
    "stochastic": (14, 3, 5),
    "willr": 14,
    "cmo": 20,
    "macd": (12, 26, 9),
    "trix": (15, 9),
    "adx": 14,
    "vortex": 21,
    "aroon": 14,
    "supertrend": (10, 3.0),
    "psar": (0.02, 0.2),
    "elder": 13,
    "repulse": (5, 40, 3),
    "coppock": (14, 11, 10),
    "roc_n_roll": (10, 10),
    "zigzag": 10.0,
    "pivots": "previous_bar",
}

CONVENTIONS: dict[str, str] = {
    "sma": "Media aritmética de las últimas `period` cierres. Nulo mientras falten barras.",
    "ema": "Semilla SMA de las primeras `period` barras; después alpha = 2/(period+1).",
    "emaOptional": "Espera `period` valores consecutivos medidos. Un nulo reinicia la semilla.",
    "rsi": "Wilder: primera media en el índice `period`; RSI 100 si la pérdida media es 0.",
    "atr": "Semilla SMA del true range; después Wilder (prev*(n-1)+tr)/n.",
    "macdSignal": "EMA clásica de la línea MACD densa; no rellena nulos con cero.",
    "stochastic": "%K crudo 14, SMA 3 = %K lento, SMA 5 = %D. high==low → 50.",
    "willr": "Nulo si high==low en la ventana.",
    "cmo": "0.0 si ganancias+pérdidas = 0.",
    "adx": "Wilder suma para TR/DM; ADX = media Wilder de DX. Primer ADX en 2*period-2.",
    "aroon": "Ventana de `period` barras (no period+1). 100*(period-barsSince)/period.",
    "supertrend": "Arranca con ATR; tendencia inicial 1; publica banda inferior si alcista.",
    "psar": "Primera barra: SAR = low, tendencia alcista, EP = high. Sin calentamiento nulo.",
    "repulse": "100*(EMA(C-L)-EMA(H-C))/(EMA(C-L)+EMA(H-C)); denom 0 → 0; luego EMA smooth y EMA lenta.",
    "coppock": "WMA 10 de ROC 14 + ROC 11.",
    "rocNRoll": "ROC 10 y EMA 10 de ese ROC, con semilla EMA de valores medidos.",
    "zigzag": "Pivote confirmado solo tras retroceso 10 %. Se escribe en el índice del extremo.",
    "pivots": "Standard, Woodie, Camarilla y Fibonacci con H/L/C de la vela anterior cerrada.",
    "ratios": "precio/media se publica y no vota.",
}


def build_pack_bars(count: int = 180) -> list[Bar]:
    """Serie determinista con oscilaciones suficientes para ZigZag 10 %."""
    bars: list[Bar] = []
    close = 100.0
    start = date(2024, 1, 2)
    for index in range(count):
        cycle = index % 48
        if cycle < 28:
            close *= 1.0075
        else:
            close *= 0.9905
        high = close * 1.011
        low = close * 0.989
        open_price = (high + low) / 2.0
        bars.append(
            {
                "timestamp": f"{(start + timedelta(days=index)).isoformat()}T00:00:00Z",
                "open": round(open_price, 6),
                "high": round(high, 6),
                "low": round(low, 6),
                "close": round(close, 6),
                "volume": 1000.0 + index,
            }
        )
    return bars


def closes_of(bars: list[Bar]) -> list[float]:
    return [float(bar["close"]) for bar in bars]


def _invalid_period(period: int) -> bool:
    return period < 1


def sma(values: list[float], period: int) -> Series:
    if _invalid_period(period):
        return [None] * len(values)
    out: Series = []
    for index in range(len(values)):
        if index + 1 < period:
            out.append(None)
            continue
        window = values[index - period + 1 : index + 1]
        out.append(sum(window) / period)
    return out


def ema(values: list[float], period: int) -> Series:
    if _invalid_period(period):
        return [None] * len(values)
    out: Series = []
    smoothing = 2 / (period + 1)
    current: float | None = None
    for index, close in enumerate(values):
        if index + 1 < period:
            out.append(None)
            continue
        if current is None:
            current = sum(values[index - period + 1 : index + 1]) / period
            out.append(current)
            continue
        current = close * smoothing + current * (1 - smoothing)
        out.append(current)
    return out


def ema_optional(values: Series, period: int) -> Series:
    out: Series = [None] * len(values)
    if _invalid_period(period):
        return out
    smoothing = 2 / (period + 1)
    current: float | None = None
    seed: list[float] = []
    for index, value in enumerate(values):
        if value is None:
            current = None
            seed = []
            continue
        if current is None:
            seed.append(value)
            if len(seed) < period:
                continue
            current = sum(seed) / period
            out[index] = current
            continue
        current = value * smoothing + current * (1 - smoothing)
        out[index] = current
    return out


def sma_optional(values: Series, period: int) -> Series:
    out: Series = [None] * len(values)
    if _invalid_period(period):
        return out
    for index in range(len(values)):
        if index + 1 < period:
            continue
        window = values[index - period + 1 : index + 1]
        if any(item is None for item in window):
            continue
        out[index] = sum(float(item) for item in window) / period
    return out


def dema(values: list[float], period: int) -> Series:
    first = ema(values, period)
    second = ema_optional(first, period)
    out: Series = []
    for left, right in zip(first, second, strict=True):
        if left is None or right is None:
            out.append(None)
        else:
            out.append(2 * left - right)
    return out


def tema(values: list[float], period: int) -> Series:
    first = ema(values, period)
    second = ema_optional(first, period)
    third = ema_optional(second, period)
    out: Series = []
    for a, b, c in zip(first, second, third, strict=True):
        if a is None or b is None or c is None:
            out.append(None)
        else:
            out.append(3 * a - 3 * b + c)
    return out


def rsi(values: list[float], period: int) -> Series:
    if _invalid_period(period) or not values:
        return [None] * len(values)
    out: Series = [None]
    avg_gain = 0.0
    avg_loss = 0.0
    for index in range(1, len(values)):
        change = values[index] - values[index - 1]
        gain = change if change > 0 else 0.0
        loss = -change if change < 0 else 0.0
        if index < period:
            avg_gain += gain
            avg_loss += loss
            out.append(None)
            continue
        if index == period:
            avg_gain = (avg_gain + gain) / period
            avg_loss = (avg_loss + loss) / period
        else:
            avg_gain = (avg_gain * (period - 1) + gain) / period
            avg_loss = (avg_loss * (period - 1) + loss) / period
        if avg_loss == 0:
            out.append(100.0)
        else:
            out.append(100 - 100 / (1 + avg_gain / avg_loss))
    return out


def _true_range(bar: Bar, prev: Bar | None) -> float:
    high = float(bar["high"])
    low = float(bar["low"])
    if prev is None:
        return high - low
    prev_close = float(prev["close"])
    return max(high - low, abs(high - prev_close), abs(low - prev_close))


def atr(bars: list[Bar], period: int) -> Series:
    if _invalid_period(period):
        return [None] * len(bars)
    out: Series = []
    current: float | None = None
    for index, bar in enumerate(bars):
        prev = bars[index - 1] if index > 0 else None
        tr = _true_range(bar, prev)
        if index + 1 < period:
            out.append(None)
            continue
        if current is None:
            total = 0.0
            for cursor in range(index - period + 1, index + 1):
                prev_bar = bars[cursor - 1] if cursor > 0 else None
                total += _true_range(bars[cursor], prev_bar)
            current = total / period
        else:
            current = (current * (period - 1) + tr) / period
        out.append(current)
    return out


def macd_full(values: list[float], fast: int, slow: int, signal_period: int) -> tuple[Series, Series, Series]:
    fast_ema = ema(values, fast)
    slow_ema = ema(values, slow)
    line: Series = []
    for left, right in zip(fast_ema, slow_ema, strict=True):
        if left is None or right is None:
            line.append(None)
        else:
            line.append(left - right)
    signal = macd_signal(line, signal_period)
    hist: Series = []
    for macd_value, signal_value in zip(line, signal, strict=True):
        if macd_value is None or signal_value is None:
            hist.append(None)
        else:
            hist.append(macd_value - signal_value)
    return line, signal, hist


def macd_signal(line: Series, signal_period: int) -> Series:
    out: Series = [None] * len(line)
    if _invalid_period(signal_period) or not line:
        return out
    first = next((index for index, value in enumerate(line) if value is not None), None)
    if first is None:
        return out
    dense: list[float] = []
    for value in line[first:]:
        if value is None:
            break
        dense.append(float(value))
    if len(dense) < signal_period:
        return out
    dense_ema = ema(dense, signal_period)
    for offset, value in enumerate(dense_ema):
        out[first + offset] = value
    return out


def stoch_k(bars: list[Bar], period: int) -> Series:
    if _invalid_period(period):
        return [None] * len(bars)
    out: Series = []
    for index in range(len(bars)):
        if index + 1 < period:
            out.append(None)
            continue
        window = bars[index - period + 1 : index + 1]
        low = min(float(bar["low"]) for bar in window)
        high = max(float(bar["high"]) for bar in window)
        close = float(bars[index]["close"])
        if high == low:
            out.append(50.0)
        else:
            out.append(((close - low) / (high - low)) * 100)
    return out


def stochastic(bars: list[Bar], k_period: int, smooth_k: int, d_period: int) -> tuple[Series, Series]:
    raw = stoch_k(bars, k_period)
    slow_k = sma_optional(raw, smooth_k)
    slow_d = sma_optional(slow_k, d_period)
    return slow_k, slow_d


def williams_r(bars: list[Bar], period: int) -> Series:
    if _invalid_period(period):
        return [None] * len(bars)
    out: Series = []
    for index in range(len(bars)):
        if index + 1 < period:
            out.append(None)
            continue
        window = bars[index - period + 1 : index + 1]
        highest = max(float(bar["high"]) for bar in window)
        lowest = min(float(bar["low"]) for bar in window)
        denom = highest - lowest
        if denom <= 0:
            out.append(None)
            continue
        out.append(-100.0 * (highest - float(bars[index]["close"])) / denom)
    return out


def cmo(values: list[float], period: int) -> Series:
    out: Series = [None] * len(values)
    if _invalid_period(period):
        return out
    for index in range(period, len(values)):
        gains = 0.0
        losses = 0.0
        for cursor in range(index - period + 1, index + 1):
            delta = values[cursor] - values[cursor - 1]
            if delta > 0:
                gains += delta
            elif delta < 0:
                losses -= delta
        denom = gains + losses
        out[index] = 0.0 if denom == 0 else 100.0 * (gains - losses) / denom
    return out


def roc(values: list[float], period: int) -> Series:
    if _invalid_period(period):
        return [None] * len(values)
    out: Series = []
    for index, close in enumerate(values):
        if index < period:
            out.append(None)
            continue
        prev = values[index - period]
        if prev == 0:
            out.append(None)
        else:
            out.append(100.0 * (close - prev) / prev)
    return out


def _wilder_sum(values: list[float], period: int) -> Series:
    out: Series = [None] * len(values)
    if _invalid_period(period) or len(values) < period:
        return out
    seed = sum(values[:period]) / period
    out[period - 1] = seed
    prev = seed
    for index in range(period, len(values)):
        prev = prev - prev / period + values[index]
        out[index] = prev
    return out


def adx(bars: list[Bar], period: int) -> tuple[Series, Series, Series]:
    n = len(bars)
    empty: Series = [None] * n
    if _invalid_period(period):
        return empty, list(empty), list(empty)
    plus_dm = [0.0] * n
    minus_dm = [0.0] * n
    tr = [0.0] * n
    for index, bar in enumerate(bars):
        if index == 0:
            tr[index] = float(bar["high"]) - float(bar["low"])
            continue
        prev = bars[index - 1]
        up_move = float(bar["high"]) - float(prev["high"])
        down_move = float(prev["low"]) - float(bar["low"])
        plus_dm[index] = up_move if up_move > down_move and up_move > 0 else 0.0
        minus_dm[index] = down_move if down_move > up_move and down_move > 0 else 0.0
        tr[index] = _true_range(bar, prev)
    smooth_tr = _wilder_sum(tr, period)
    smooth_plus = _wilder_sum(plus_dm, period)
    smooth_minus = _wilder_sum(minus_dm, period)
    plus_di: Series = [None] * n
    minus_di: Series = [None] * n
    dx: Series = [None] * n
    for index in range(n):
        str_v = smooth_tr[index]
        sp = smooth_plus[index]
        sm = smooth_minus[index]
        if str_v is None or sp is None or sm is None or str_v == 0:
            continue
        pdi = 100.0 * sp / str_v
        mdi = 100.0 * sm / str_v
        plus_di[index] = pdi
        minus_di[index] = mdi
        denom = pdi + mdi
        dx[index] = 0.0 if denom == 0 else 100.0 * abs(pdi - mdi) / denom
    adx_line: Series = [None] * n
    first_dx = period - 1
    if n >= first_dx + period:
        seed_vals = [dx[i] for i in range(first_dx, first_dx + period) if dx[i] is not None]
        if len(seed_vals) == period:
            seed = sum(seed_vals) / period
            adx_index = first_dx + period - 1
            adx_line[adx_index] = seed
            prev = seed
            for index in range(adx_index + 1, n):
                cur = dx[index]
                if cur is None:
                    continue
                prev = (prev * (period - 1) + cur) / period
                adx_line[index] = prev
    return adx_line, plus_di, minus_di


def vortex(bars: list[Bar], period: int) -> tuple[Series, Series]:
    n = len(bars)
    plus: Series = [None] * n
    minus: Series = [None] * n
    if _invalid_period(period) or n == 0:
        return plus, minus
    vm_plus = [0.0] * n
    vm_minus = [0.0] * n
    tr = [0.0] * n
    for index in range(1, n):
        bar = bars[index]
        prev = bars[index - 1]
        vm_plus[index] = abs(float(bar["high"]) - float(prev["low"]))
        vm_minus[index] = abs(float(bar["low"]) - float(prev["high"]))
        tr[index] = _true_range(bar, prev)
    for index in range(n):
        if index < period:
            continue
        tr_sum = sum(tr[index - period + 1 : index + 1])
        if tr_sum == 0:
            continue
        plus[index] = sum(vm_plus[index - period + 1 : index + 1]) / tr_sum
        minus[index] = sum(vm_minus[index - period + 1 : index + 1]) / tr_sum
    return plus, minus


def aroon(bars: list[Bar], period: int) -> tuple[Series, Series]:
    if _invalid_period(period):
        empty: Series = [None] * len(bars)
        return empty, list(empty)
    up: Series = []
    down: Series = []
    for index in range(len(bars)):
        if index + 1 < period:
            up.append(None)
            down.append(None)
            continue
        window = bars[index - period + 1 : index + 1]
        high = max(float(bar["high"]) for bar in window)
        low = min(float(bar["low"]) for bar in window)
        bars_since_high = 0
        bars_since_low = 0
        for offset, bar in enumerate(reversed(window)):
            if float(bar["high"]) == high:
                bars_since_high = offset
                break
        for offset, bar in enumerate(reversed(window)):
            if float(bar["low"]) == low:
                bars_since_low = offset
                break
        up.append(100.0 * (period - bars_since_high) / period)
        down.append(100.0 * (period - bars_since_low) / period)
    return up, down


def supertrend(bars: list[Bar], atr_period: int, multiplier: float) -> Series:
    if _invalid_period(atr_period):
        return [None] * len(bars)
    atr_line = atr(bars, atr_period)
    n = len(bars)
    out: Series = [None] * n
    final_ub: Series = [None] * n
    final_lb: Series = [None] * n
    trend = 1
    for index, bar in enumerate(bars):
        atr_value = atr_line[index]
        if atr_value is None:
            continue
        hl2 = (float(bar["high"]) + float(bar["low"])) / 2.0
        basic_ub = hl2 + multiplier * atr_value
        basic_lb = hl2 - multiplier * atr_value
        if index == 0 or final_ub[index - 1] is None:
            final_ub[index] = basic_ub
            final_lb[index] = basic_lb
        else:
            prev_ub = float(final_ub[index - 1])  # type: ignore[arg-type]
            prev_lb = float(final_lb[index - 1])  # type: ignore[arg-type]
            prev_close = float(bars[index - 1]["close"])
            final_ub[index] = basic_ub if basic_ub < prev_ub or prev_close > prev_ub else prev_ub
            final_lb[index] = basic_lb if basic_lb > prev_lb or prev_close < prev_lb else prev_lb
        close = float(bar["close"])
        if index > 0 and final_ub[index - 1] is not None and close > float(final_ub[index - 1]):  # type: ignore[arg-type]
            trend = 1
        elif index > 0 and final_lb[index - 1] is not None and close < float(final_lb[index - 1]):  # type: ignore[arg-type]
            trend = -1
        out[index] = final_lb[index] if trend == 1 else final_ub[index]
    return out


def psar(bars: list[Bar], step: float = 0.02, max_af: float = 0.2) -> Series:
    n = len(bars)
    if n == 0:
        return []
    out: Series = [None] * n
    bull = True
    af = step
    ep = float(bars[0]["high"])
    sar = float(bars[0]["low"])
    out[0] = sar
    for index in range(1, n):
        prev_sar = sar
        sar = prev_sar + af * (ep - prev_sar)
        bar = bars[index]
        if bull:
            sar = min(sar, float(bars[index - 1]["low"]))
            if index >= 2:
                sar = min(sar, float(bars[index - 2]["low"]))
            if float(bar["low"]) < sar:
                bull = False
                sar = ep
                ep = float(bar["low"])
                af = step
            else:
                if float(bar["high"]) > ep:
                    ep = float(bar["high"])
                    af = min(af + step, max_af)
        else:
            sar = max(sar, float(bars[index - 1]["high"]))
            if index >= 2:
                sar = max(sar, float(bars[index - 2]["high"]))
            if float(bar["high"]) > sar:
                bull = True
                sar = ep
                ep = float(bar["high"])
                af = step
            else:
                if float(bar["low"]) < ep:
                    ep = float(bar["low"])
                    af = min(af + step, max_af)
        out[index] = sar
    return out


def bulls_power(bars: list[Bar], period: int) -> Series:
    line = ema(closes_of(bars), period)
    return [
        None if line[index] is None else float(bars[index]["high"]) - float(line[index])  # type: ignore[arg-type]
        for index in range(len(bars))
    ]


def bears_power(bars: list[Bar], period: int) -> Series:
    line = ema(closes_of(bars), period)
    return [
        None if line[index] is None else float(bars[index]["low"]) - float(line[index])  # type: ignore[arg-type]
        for index in range(len(bars))
    ]


def trix(values: list[float], period: int, signal_period: int) -> tuple[Series, Series]:
    ema1 = ema(values, period)
    ema2 = ema_optional(ema1, period)
    ema3 = ema_optional(ema2, period)
    line: Series = [None] * len(values)
    for index in range(1, len(values)):
        current = ema3[index]
        previous = ema3[index - 1]
        if current is None or previous is None or previous == 0:
            continue
        line[index] = 100.0 * (current - previous) / previous
    return line, ema_optional(line, signal_period)


def wma_optional(values: Series, period: int) -> Series:
    out: Series = [None] * len(values)
    if _invalid_period(period):
        return out
    denominator = period * (period + 1) / 2
    for index in range(len(values)):
        window = values[index - period + 1 : index + 1]
        if index + 1 < period or any(value is None for value in window):
            continue
        weighted = 0.0
        for offset, value in enumerate(window, start=1):
            weighted += offset * float(value)  # type: ignore[arg-type]
        out[index] = weighted / denominator
    return out


def coppock(values: list[float]) -> Series:
    roc14 = roc(values, 14)
    roc11 = roc(values, 11)
    summed: Series = []
    for left, right in zip(roc14, roc11, strict=True):
        if left is None or right is None:
            summed.append(None)
        else:
            summed.append(left + right)
    return wma_optional(summed, 10)


def repulse(bars: list[Bar], period: int = 5, slow_period: int = 40, smooth: int = 3) -> tuple[Series, Series]:
    n = len(bars)
    empty: Series = [None] * n
    if _invalid_period(period) or _invalid_period(slow_period) or _invalid_period(smooth):
        return empty, list(empty)
    bull = ema([float(bar["close"]) - float(bar["low"]) for bar in bars], period)
    bear = ema([float(bar["high"]) - float(bar["close"]) for bar in bars], period)
    raw: Series = []
    for up, down in zip(bull, bear, strict=True):
        if up is None or down is None:
            raw.append(None)
            continue
        denom = up + down
        raw.append(0.0 if denom == 0 else 100.0 * (up - down) / denom)
    fast = ema_optional(raw, smooth)
    slow = ema_optional(fast, slow_period)
    return fast, slow


def roc_n_roll(values: list[float], period: int = 10, signal_period: int = 10) -> tuple[Series, Series]:
    line = roc(values, period)
    return line, ema_optional(line, signal_period)


def zigzag_pivots(bars: list[Bar], reversal_pct: float = 10.0) -> list[dict[str, float | int | str]]:
    n = len(bars)
    if n == 0 or reversal_pct <= 0:
        return []
    threshold = float(reversal_pct) / 100.0
    candidate_index = 0
    candidate_price = float(bars[0]["close"])
    direction = 0
    confirmed: list[dict[str, float | int | str]] = []
    for index in range(1, n):
        high = float(bars[index]["high"])
        low = float(bars[index]["low"])
        if direction >= 0 and high >= candidate_price:
            candidate_index = index
            candidate_price = high
            direction = 1
        elif direction <= 0 and low <= candidate_price:
            candidate_index = index
            candidate_price = low
            direction = -1
        reversed_up = (
            direction == 1
            and candidate_price > 0
            and (candidate_price - low) / candidate_price >= threshold
        )
        reversed_down = (
            direction == -1
            and candidate_price > 0
            and (high - candidate_price) / candidate_price >= threshold
        )
        if reversed_up or reversed_down:
            confirmed.append(
                {
                    "extremeIndex": candidate_index,
                    "extremeTimestamp": str(bars[candidate_index]["timestamp"]),
                    "confirmationIndex": index,
                    "confirmationTimestamp": str(bars[index]["timestamp"]),
                    "price": candidate_price,
                }
            )
            if reversed_up:
                direction = -1
                candidate_index = index
                candidate_price = low
            else:
                direction = 1
                candidate_index = index
                candidate_price = high
    return confirmed


def zigzag_series(bars: list[Bar], reversal_pct: float = 10.0) -> Series:
    out: Series = [None] * len(bars)
    for pivot in zigzag_pivots(bars, reversal_pct):
        out[int(pivot["extremeIndex"])] = float(pivot["price"])
    return out


def pivot_sets(high: float, low: float, close: float) -> dict[str, dict[str, float]]:
    span = high - low
    standard_p = (high + low + close) / 3
    woodie_p = (high + low + 2 * close) / 4
    return {
        "standard": {
            "r1": 2 * standard_p - low,
            "r2": standard_p + span,
            "s1": 2 * standard_p - high,
            "s2": standard_p - span,
        },
        "woodie": {
            "r1": 2 * woodie_p - low,
            "r2": woodie_p + span,
            "s1": 2 * woodie_p - high,
            "s2": woodie_p - span,
        },
        "camarilla": {
            "r1": close + span * 1.1 / 12,
            "r2": close + span * 1.1 / 6,
            "s1": close - span * 1.1 / 12,
            "s2": close - span * 1.1 / 6,
        },
        "fibonacci": {
            "r1": standard_p + 0.382 * span,
            "r2": standard_p + 0.618 * span,
            "s1": standard_p - 0.382 * span,
            "s2": standard_p - 0.618 * span,
        },
    }


def first_defined_index(series: Series) -> int | None:
    for index, value in enumerate(series):
        if value is not None:
            return index
    return None


def last_defined(series: Series) -> float | None:
    for value in reversed(series):
        if value is not None:
            return value
    return None


def series_digest(series: Series) -> dict[str, float | int | None]:
    first = first_defined_index(series)
    last_index = None
    last_value = None
    for index, value in enumerate(series):
        if value is not None:
            last_index = index
            last_value = value
    return {
        "length": len(series),
        "firstDefinedIndex": first,
        "firstDefinedValue": None if first is None else series[first],
        "lastDefinedIndex": last_index,
        "lastDefinedValue": last_value,
        "nullCount": sum(1 for value in series if value is None),
    }


def pack_series(bars: list[Bar]) -> dict[str, Series]:
    closes = closes_of(bars)
    macd, signal, hist = macd_full(closes, 12, 26, 9)
    stoch_k_line, stoch_d = stochastic(bars, 14, 3, 5)
    adx_line, plus_di, minus_di = adx(bars, 14)
    vortex_plus, vortex_minus = vortex(bars, 21)
    aroon_up, aroon_down = aroon(bars, 14)
    trix_line, trix_signal = trix(closes, 15, 9)
    roc_line, roc_signal = roc_n_roll(closes, 10, 10)
    repulse_fast, repulse_slow = repulse(bars, 5, 40, 3)
    bulls = bulls_power(bars, 13)
    bears = bears_power(bars, 13)
    elder: Series = []
    for left, right in zip(bulls, bears, strict=True):
        if left is None or right is None:
            elder.append(None)
        else:
            elder.append(left + right)
    series: dict[str, Series] = {
        "sma_7": sma(closes, 7),
        "sma_20": sma(closes, 20),
        "sma_50": sma(closes, 50),
        "sma_100": sma(closes, 100),
        "ema_7": ema(closes, 7),
        "ema_20": ema(closes, 20),
        "ema_50": ema(closes, 50),
        "ema_100": ema(closes, 100),
        "dema_21": dema(closes, 21),
        "tema_21": tema(closes, 21),
        "rsi_14": rsi(closes, 14),
        "stoch_k": stoch_k_line,
        "stoch_d": stoch_d,
        "willr_14": williams_r(bars, 14),
        "cmo_20": cmo(closes, 20),
        "macd": macd,
        "macd_signal": signal,
        "macd_hist": hist,
        "trix": trix_line,
        "trix_signal": trix_signal,
        "adx": adx_line,
        "plus_di": plus_di,
        "minus_di": minus_di,
        "vortex_plus": vortex_plus,
        "vortex_minus": vortex_minus,
        "aroon_up": aroon_up,
        "aroon_down": aroon_down,
        "supertrend": supertrend(bars, 10, 3.0),
        "psar": psar(bars, 0.02, 0.2),
        "elder_bulls": bulls,
        "elder_bears": bears,
        "elder_13": elder,
        "repulse_fast": repulse_fast,
        "repulse_slow": repulse_slow,
        "coppock": coppock(closes),
        "roc_n_roll": roc_line,
        "roc_n_roll_signal": roc_signal,
        "zigzag": zigzag_series(bars, 10.0),
    }
    return series
