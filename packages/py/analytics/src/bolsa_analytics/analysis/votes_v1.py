"""Votos explicables de medias e indicadores para la ficha de análisis.

Un indicador sin dato no vota y no entra en el denominador. Cada familia
reduce sus miembros medidos a un voto por mayoría; el empate es neutro.
El porcentaje del bloque es familias alcistas / familias medidas.
Precio/media se publica como lectura y no vuelve a votar.
"""

from __future__ import annotations

from dataclasses import dataclass

from bolsa_analytics.indicators.compute import (
    OhlcvBar,
    compute_adx,
    compute_aroon,
    compute_bears_power,
    compute_bulls_power,
    compute_cmo,
    compute_coppock,
    compute_dema,
    compute_ema,
    compute_macd_full,
    compute_psar,
    compute_repulse,
    compute_roc_n_roll,
    compute_rsi,
    compute_sma,
    compute_stochastic,
    compute_supertrend,
    compute_tema,
    compute_trix,
    compute_vortex,
    compute_williams_r,
)

VoteSide = str  # bullish | bearish | neutral


@dataclass(frozen=True, slots=True)
class IndicatorVote:
    """Un voto medido o un hueco declarado."""

    key: str
    family: str
    label: str
    value: float | None
    vote: VoteSide | None
    gap: str | None
    group: str = ""

    def to_dict(self) -> dict[str, float | str | None]:
        return {
            "key": self.key,
            "family": self.family,
            "group": self.group,
            "label": self.label,
            "value": None if self.value is None else round(self.value, 4),
            "vote": self.vote,
            "gap": self.gap,
        }


def _last(series: list[float | None]) -> float | None:
    if not series:
        return None
    return series[-1]


def _prev(series: list[float | None]) -> float | None:
    if len(series) < 2:
        return None
    return series[-2]


def _vote_price_vs_ma(
    price: float,
    average: float | None,
    key: str,
    label: str,
    group: str,
) -> IndicatorVote:
    if average is None:
        return IndicatorVote(key, "ma", label, None, None, "Sin dato todavía", group)
    if price > average:
        side: VoteSide = "bullish"
    elif price < average:
        side = "bearish"
    else:
        side = "neutral"
    return IndicatorVote(key, "ma", label, average, side, None, group)


def _measured_vote(
    key: str,
    label: str,
    value: float | None,
    side: VoteSide | None,
    group: str,
    family: str = "indicator",
) -> IndicatorVote:
    if value is None or side is None:
        return IndicatorVote(key, family, label, value, None, "Sin dato todavía", group)
    return IndicatorVote(key, family, label, value, side, None, group)


def family_percent(votes: list[IndicatorVote]) -> float | None:
    """Porcentaje de familias alcistas entre familias medidas. None si nadie pudo votar."""
    grouped: dict[str, list[VoteSide]] = {}
    for vote in votes:
        if vote.vote is None:
            continue
        grouped.setdefault(vote.group or vote.key, []).append(vote.vote)
    family_votes: list[VoteSide] = []
    for sides in grouped.values():
        bullish = sum(1 for side in sides if side == "bullish")
        bearish = sum(1 for side in sides if side == "bearish")
        if bullish > bearish:
            family_votes.append("bullish")
        elif bearish > bullish:
            family_votes.append("bearish")
        else:
            family_votes.append("neutral")
    if not family_votes:
        return None
    bullish_families = sum(1 for side in family_votes if side == "bullish")
    return round(100.0 * bullish_families / len(family_votes), 2)


def compute_analysis_votes(bars: list[OhlcvBar]) -> tuple[list[IndicatorVote], list[IndicatorVote], list[dict[str, float | str | None]]]:
    """Calcula votos de medias, votos de indicadores y lecturas precio/media."""
    closes = [bar.close for bar in bars]
    price = closes[-1]
    ma_votes: list[IndicatorVote] = []
    ratios: list[dict[str, float | str | None]] = []
    for period in (7, 20, 50, 100):
        sma = _last(compute_sma(closes, period))
        ema = _last(compute_ema(closes, period))
        ma_votes.append(_vote_price_vs_ma(price, sma, f"sma_{period}", f"MM{period}", f"ma_{period}"))
        ma_votes.append(_vote_price_vs_ma(price, ema, f"ema_{period}", f"MMexp{period}", f"ma_{period}"))
        ratios.append(
            {
                "key": f"price_sma_{period}",
                "label": f"Precio / MM{period}",
                "value": None if sma is None or sma == 0 else round(price / sma, 4),
            }
        )
        ratios.append(
            {
                "key": f"price_ema_{period}",
                "label": f"Precio / MMexp{period}",
                "value": None if ema is None or ema == 0 else round(price / ema, 4),
            }
        )

    dema = _last(compute_dema(closes, 21))
    dema_side: VoteSide | None = None
    if dema is not None:
        dema_side = "bullish" if price > dema else "bearish" if price < dema else "neutral"
    ma_votes.append(_measured_vote("dema_21", "DEMA (21)", dema, dema_side, "ma_smooth", "ma"))

    tema = _last(compute_tema(closes, 21))
    tema_side: VoteSide | None = None
    if tema is not None:
        tema_side = "bullish" if price > tema else "bearish" if price < tema else "neutral"
    ma_votes.append(_measured_vote("tema_21", "TEMA (21)", tema, tema_side, "ma_smooth", "ma"))

    indicator_votes: list[IndicatorVote] = []

    rsi = compute_rsi(closes, 14)
    rsi_now, rsi_prev = _last(rsi), _prev(rsi)
    rsi_side: VoteSide | None = None
    if rsi_now is not None and rsi_prev is not None:
        if rsi_now < 30 and rsi_now > rsi_prev:
            rsi_side = "bullish"
        elif rsi_now > 70 and rsi_now < rsi_prev:
            rsi_side = "bearish"
        else:
            rsi_side = "neutral"
    indicator_votes.append(_measured_vote("rsi_14", "RSI (14)", rsi_now, rsi_side, "momentum"))

    macd, signal, _hist = compute_macd_full(closes, 12, 26, 9)
    macd_now, signal_now = _last(macd), _last(signal)
    macd_side: VoteSide | None = None
    if macd_now is not None and signal_now is not None:
        macd_side = "bullish" if macd_now > signal_now else "bearish" if macd_now < signal_now else "neutral"
    indicator_votes.append(_measured_vote("macd", "MACD (12,26,9)", macd_now, macd_side, "trend"))

    adx, plus_di, minus_di = compute_adx(bars, 14)
    adx_now, plus_now, minus_now = _last(adx), _last(plus_di), _last(minus_di)
    dm_side: VoteSide | None = None
    if adx_now is not None and plus_now is not None and minus_now is not None:
        if adx_now > 20 and plus_now > minus_now:
            dm_side = "bullish"
        elif adx_now > 20 and minus_now > plus_now:
            dm_side = "bearish"
        else:
            dm_side = "neutral"
    indicator_votes.append(_measured_vote("dm", "Directional Movement", adx_now, dm_side, "trend"))

    aroon_up, aroon_down = compute_aroon(bars, 14)
    up_now, down_now = _last(aroon_up), _last(aroon_down)
    aroon_side: VoteSide | None = None
    if up_now is not None and down_now is not None:
        if up_now > 70 and down_now < 30:
            aroon_side = "bullish"
        elif down_now > 70 and up_now < 30:
            aroon_side = "bearish"
        else:
            aroon_side = "neutral"
    indicator_votes.append(_measured_vote("aroon_14", "AROON (14)", up_now, aroon_side, "trend"))

    psar = _last(compute_psar(bars, 0.02, 0.2))
    psar_side: VoteSide | None = None
    if psar is not None:
        psar_side = "bullish" if price > psar else "bearish" if price < psar else "neutral"
    indicator_votes.append(
        _measured_vote("psar", "Parabolic SAR (0,02-0,2)", psar, psar_side, "dynamic_trend")
    )

    bulls = compute_bulls_power(bars, 13)
    bears = compute_bears_power(bars, 13)
    bulls_now, bears_now = _last(bulls), _last(bears)
    elder_side: VoteSide | None = None
    elder_value: float | None = None
    bears_prev = _prev(bears)
    bulls_prev = _prev(bulls)
    if bulls_now is not None and bears_now is not None and bears_prev is not None and bulls_prev is not None:
        elder_value = bulls_now + bears_now
        if bulls_now > 0 and bears_now > bears_prev:
            elder_side = "bullish"
        elif bears_now < 0 and bulls_now < bulls_prev:
            elder_side = "bearish"
        else:
            elder_side = "neutral"
    indicator_votes.append(
        _measured_vote("elder_13", "Elder Ray (13)", elder_value, elder_side, "structure")
    )

    supertrend = _last(compute_supertrend(bars, 10, 3.0))
    st_side: VoteSide | None = None
    if supertrend is not None:
        st_side = "bullish" if price > supertrend else "bearish" if price < supertrend else "neutral"
    indicator_votes.append(
        _measured_vote("supertrend", "Super Trend (3,10)", supertrend, st_side, "dynamic_trend")
    )

    vortex_plus, vortex_minus = compute_vortex(bars, 21)
    vp, vm = _last(vortex_plus), _last(vortex_minus)
    vortex_side: VoteSide | None = None
    if vp is not None and vm is not None:
        vortex_side = "bullish" if vp > vm else "bearish" if vm > vp else "neutral"
    indicator_votes.append(_measured_vote("vortex_21", "VORTEX (21)", vp, vortex_side, "trend"))

    stoch_k, stoch_d = compute_stochastic(bars, 14, 3, 5)
    k_now, d_now = _last(stoch_k), _last(stoch_d)
    stoch_side: VoteSide | None = None
    if k_now is not None and d_now is not None:
        if k_now < 20 and d_now < 20 and k_now > d_now:
            stoch_side = "bullish"
        elif k_now > 80 and d_now > 80 and k_now < d_now:
            stoch_side = "bearish"
        else:
            stoch_side = "neutral"
    indicator_votes.append(_measured_vote("stoch", "Stochastique (14,3,5)", k_now, stoch_side, "momentum"))

    willr = _last(compute_williams_r(bars, 14))
    willr_side: VoteSide | None = None
    if willr is not None:
        if willr < -80:
            willr_side = "bullish"
        elif willr > -20:
            willr_side = "bearish"
        else:
            willr_side = "neutral"
    indicator_votes.append(_measured_vote("willr_14", "Williams %R (14)", willr, willr_side, "momentum"))

    cmo = _last(compute_cmo(closes, 20))
    cmo_side: VoteSide | None = None
    if cmo is not None:
        cmo_side = "bullish" if cmo > 0 else "bearish" if cmo < 0 else "neutral"
    indicator_votes.append(
        _measured_vote("cmo_20", "Chande Momentum Oscillator (20)", cmo, cmo_side, "momentum")
    )

    repulse, repulse_slow = compute_repulse(bars, 5, 40, 3)
    rep_now, slow_now = _last(repulse), _last(repulse_slow)
    rep_side: VoteSide | None = None
    if rep_now is not None and slow_now is not None:
        rep_side = "bullish" if rep_now > slow_now else "bearish" if rep_now < slow_now else "neutral"
    indicator_votes.append(_measured_vote("repulse", "Repulse (5,40,3)", rep_now, rep_side, "structure"))

    roc, roc_signal = compute_roc_n_roll(closes, 10, 10)
    roc_now, roc_sig = _last(roc), _last(roc_signal)
    roc_side: VoteSide | None = None
    if roc_now is not None and roc_sig is not None:
        if roc_now > 0 and roc_now > roc_sig:
            roc_side = "bullish"
        elif roc_now < 0 and roc_now < roc_sig:
            roc_side = "bearish"
        else:
            roc_side = "neutral"
    indicator_votes.append(_measured_vote("roc_n_roll", "ROCnROLL", roc_now, roc_side, "cycles"))

    trix, trix_signal = compute_trix(closes, 15, 9)
    trix_now, trix_sig = _last(trix), _last(trix_signal)
    trix_side: VoteSide | None = None
    if trix_now is not None and trix_sig is not None:
        trix_side = "bullish" if trix_now > trix_sig else "bearish" if trix_now < trix_sig else "neutral"
    indicator_votes.append(_measured_vote("trix", "TRIX (15,9)", trix_now, trix_side, "trend"))

    coppock = compute_coppock(closes)
    cop_now, cop_prev = _last(coppock), _prev(coppock)
    cop_side: VoteSide | None = None
    if cop_now is not None and cop_prev is not None:
        if cop_prev <= 0 < cop_now or (cop_now > 0 and cop_now > cop_prev):
            cop_side = "bullish"
        elif cop_now < 0 and cop_now < cop_prev:
            cop_side = "bearish"
        else:
            cop_side = "neutral"
    indicator_votes.append(_measured_vote("coppock", "Courbe Coppock", cop_now, cop_side, "cycles"))

    return ma_votes, indicator_votes, ratios
