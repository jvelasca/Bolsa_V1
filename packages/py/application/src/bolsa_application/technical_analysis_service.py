"""Publica y sigue la ficha de análisis técnico. No envía órdenes."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from bolsa_analytics.analysis.card_v1 import (
    ANALYSIS_ENGINE_VERSION,
    INDICATOR_PACK_ID,
    build_technical_analysis_card,
)
from bolsa_analytics.analysis.improvement_v1 import evaluate_improvement_candidate
from bolsa_analytics.analysis.learning_feed_v1 import (
    build_feed_snapshot,
    diagnose_feed,
    diagnosis_artifact_hash,
    merge_feed_snapshot,
)
from bolsa_analytics.analysis.outcome_v1 import (
    ENGINE_V1,
    TERMINAL_STATUSES,
    resolve_analysis_outcome,
    summarize_analysis_scorecard,
    summarize_analysis_scorecard_segmented,
)
from bolsa_analytics.analysis.simulation_input_v1 import (
    build_candidate_simulation_input,
)
from bolsa_analytics.indicators.compute import OhlcvBar as AnalyticsBar
from bolsa_domain.value_objects.timeframe import TimeFrame
from bolsa_infrastructure.database.repositories.instrument_repository import (
    SqlAlchemyInstrumentRepository,
)
from bolsa_infrastructure.database.repositories.ohlcv_repository import SqlAlchemyOhlcvRepository
from bolsa_infrastructure.database.repositories.technical_analysis_repository import (
    SqlAlchemyTechnicalAnalysisRepository,
)
from bolsa_market.market_calendar import CalendarError, canonical_calendar_venue

from bolsa_application.discovery_market_regime import (
    MATH_VERSION_MARKET_REGIME_V0,
    NO_REGIME,
    classify_market_regime,
)
from bolsa_application.technical_analysis_news import build_news_block

_ALLOWED_TIMEFRAMES = {TimeFrame.D1, TimeFrame.W1}


def _bar_date(timestamp: str) -> date:
    return date.fromisoformat(timestamp[:10])


def _closed_bars(bars: list[Any], timeframe: TimeFrame) -> list[Any]:
    """Quita la vela del periodo aún abierto. El análisis usa solo cierres."""
    if not bars:
        return []
    last = _bar_date(bars[-1].timestamp)
    today = datetime.now(UTC).date()
    if timeframe == TimeFrame.D1 and last >= today:
        return bars[:-1]
    if timeframe == TimeFrame.W1 and last.isocalendar()[:2] == today.isocalendar()[:2]:
        return bars[:-1]
    return bars


def _to_analytics(bars: list[Any]) -> list[AnalyticsBar]:
    return [
        AnalyticsBar(
            timestamp=bar.timestamp,
            open=float(bar.open),
            high=float(bar.high),
            low=float(bar.low),
            close=float(bar.close),
            volume=float(bar.volume),
        )
        for bar in bars
    ]


class TechnicalAnalysisService:
    """On-demand: publica la ficha, sigue el estado y propone mejoras sin integrarlas."""

    def __init__(
        self,
        analyses: SqlAlchemyTechnicalAnalysisRepository,
        ohlcv: SqlAlchemyOhlcvRepository,
        instruments: SqlAlchemyInstrumentRepository,
        *,
        calendar_manifest_resolver: Callable[[str], Any | None] | None = None,
    ) -> None:
        self._analyses = analyses
        self._ohlcv = ohlcv
        self._instruments = instruments
        self._calendar_manifest_resolver = calendar_manifest_resolver

    async def get_or_publish(
        self,
        instrument_id: str,
        *,
        timeframe: str = "1d",
        reanalyze: bool = False,
    ) -> dict[str, Any]:
        tf = TimeFrame(timeframe)
        if tf not in _ALLOWED_TIMEFRAMES:
            raise ValueError("La ficha solo se publica en diario o semanal.")
        instrument = await self._instruments.get_by_id(instrument_id)
        if instrument is None:
            raise KeyError(instrument_id)

        raw_bars = await self._ohlcv.get_bars(instrument_id, timeframe=tf, limit=400)
        bars = _closed_bars(raw_bars, tf)
        analytics_bars = _to_analytics(bars)
        hourly_bars = await self._hourly_bars(instrument_id, tf)
        profile = await self._analyses.active_profile()
        bullish = 60.0 if profile is None else float(profile.bullish_min_pct)
        bearish = 40.0 if profile is None else float(profile.bearish_max_pct)

        as_of = _bar_date(bars[-1].timestamp) if bars else None
        closed_operable = False
        for open_card in await self._analyses.list_open(instrument_id, tf.value):
            closed_operable = (
                await self._follow_card(
                    open_card,
                    analytics_bars,
                    hourly_bars,
                    instrument=instrument,
                    timeframe=tf,
                )
                or closed_operable
            )

        latest = await self._analyses.latest(instrument_id, tf.value)
        publish_new = (
            reanalyze
            or latest is None
            or (as_of is not None and latest.as_of_bar_date != as_of)
        )
        if publish_new:
            publication = build_technical_analysis_card(
                analytics_bars,
                bullish_min_pct=bullish,
                bearish_max_pct=bearish,
            )
            if profile is not None:
                publication["profileId"] = str(getattr(profile, "id", ""))
                version_number = getattr(profile, "version", None)
                if version_number is not None:
                    publication["profileVersion"] = int(version_number)
            news: dict[str, Any] | None = await build_news_block(
                instrument.yahoo_symbol, as_of=as_of
            )
            status = publication.get("status") or "unmeasured"
            latest = await self._analyses.insert_publication(
                instrument_id=instrument_id,
                timeframe=tf.value,
                as_of_bar_date=as_of or datetime.now(UTC).date(),
                engine_version=ANALYSIS_ENGINE_VERSION,
                publication=publication,
                status=status,
                news=news,
            )

        assert latest is not None
        publication = dict(latest.publication)
        outcome = latest.outcome
        status = latest.status
        news = latest.news
        if publication.get("status") == "in_progress" and status == "in_progress":
            closed_operable = (
                await self._follow_card(
                    latest,
                    analytics_bars,
                    hourly_bars,
                    instrument=instrument,
                    timeframe=tf,
                )
                or closed_operable
            )
            publication = dict(latest.publication)
            outcome = latest.outcome
            status = latest.status
            news = latest.news

        history = await self._analyses.list_for(instrument_id, tf.value)
        history_cards = [
            {
                "cardId": getattr(row, "id", None),
                "instrumentId": getattr(row, "instrument_id", instrument_id),
                "timeframe": getattr(row, "timeframe", tf.value),
                "asOfBarDate": getattr(row, "as_of_bar_date", None),
                "createdAt": getattr(row, "created_at", None),
                "status": row.status,
                "publication": row.publication,
                "outcome": row.outcome,
            }
            for row in history
        ]
        feed_bars = await self._feed_bars(instrument_id, tf)
        await self._rebuild_feed(history, feed_bars)

        proposal = None
        open_proposal = await self._analyses.latest_open_proposal(instrument_id)
        if closed_operable and open_proposal is None and len(analytics_bars) >= 120:
            feed_rows = [
                dict(item.snapshot)
                for item in await self._analyses.list_feed(instrument_id, tf.value)
            ]
            diagnosis = diagnose_feed(
                feed_rows,
                diagnosis_as_of=as_of or datetime.now(UTC).date(),
            )
            diagnosis["artifactHash"] = diagnosis_artifact_hash(diagnosis)
            diagnosis_input = build_candidate_simulation_input(
                diagnosis,
                ledger_rows=feed_rows,
            )
            peer_bars = await self._peer_bar_sets(instrument, tf, analytics_bars)
            evaluation = evaluate_improvement_candidate(
                analytics_bars,
                baseline_bullish_min_pct=bullish,
                baseline_bearish_max_pct=bearish,
                peer_bars=peer_bars,
                as_of=as_of,
                diagnosis_input=diagnosis_input,
                timeframe=tf.value,
                hourly_bars=hourly_bars if tf == TimeFrame.D1 else None,
                session_provider=(
                    lambda start, last: self._manifest_sessions(instrument, start, last)
                ),
                instrument_id=instrument_id,
            )
            stored = await self._analyses.add_proposal(
                instrument_id=instrument_id,
                status=str(evaluation["status"]),
                payload=evaluation,
            )
            proposal = _proposal_dict(stored)
        elif open_proposal is not None:
            proposal = _proposal_dict(open_proposal)

        scorecard = summarize_analysis_scorecard(history_cards)
        scorecard_segmented = summarize_analysis_scorecard_segmented(history_cards)

        return {
            "id": latest.id,
            "instrumentId": instrument_id,
            "timeframe": tf.value,
            "asOfBarDate": latest.as_of_bar_date.isoformat(),
            "engineVersion": latest.engine_version,
            "status": status,
            "publication": publication,
            "outcome": outcome,
            "news": news,
            "improvement": proposal,
            "scorecard": scorecard,
            "scorecardSegmented": scorecard_segmented,
            "activeThresholds": {"bullishMinPct": bullish, "bearishMaxPct": bearish},
            "activeProfile": (
                None if profile is None else _profile_version_dict(profile)
            ),
        }

    async def diagnose(
        self,
        instrument_id: str,
        *,
        timeframe: str = "1d",
        diagnosis_as_of: date | None = None,
    ) -> dict[str, Any]:
        """Diagnóstico ADR-059.1. No modifica la ficha ni el perfil de umbrales."""
        tf = TimeFrame(timeframe)
        if tf not in _ALLOWED_TIMEFRAMES:
            raise ValueError("La ficha solo se publica en diario o semanal.")
        instrument = await self._instruments.get_by_id(instrument_id)
        if instrument is None:
            raise KeyError(instrument_id)
        as_of = diagnosis_as_of or datetime.now(UTC).date()
        history = await self._analyses.list_for(instrument_id, tf.value)
        feed_bars = await self._feed_bars(instrument_id, tf)
        await self._rebuild_feed(history, feed_bars)
        rows = [dict(item.snapshot) for item in await self._analyses.list_feed(instrument_id, tf.value)]
        diagnosis = diagnose_feed(rows, diagnosis_as_of=as_of)
        diagnosis["instrumentId"] = instrument_id
        diagnosis["timeframe"] = tf.value
        diagnosis["artifactHash"] = diagnosis_artifact_hash(diagnosis)
        return diagnosis

    async def list_outcome_feed(
        self,
        instrument_id: str,
        *,
        timeframe: str = "1d",
    ) -> dict[str, Any]:
        """Ledger de desenlaces del valor. Reconstruye fichas aún no alimentadas."""
        tf = TimeFrame(timeframe)
        if tf not in _ALLOWED_TIMEFRAMES:
            raise ValueError("La ficha solo se publica en diario o semanal.")
        instrument = await self._instruments.get_by_id(instrument_id)
        if instrument is None:
            raise KeyError(instrument_id)
        history = await self._analyses.list_for(instrument_id, tf.value)
        feed_bars = await self._feed_bars(instrument_id, tf)
        await self._rebuild_feed(history, feed_bars)
        rows = await self._analyses.list_feed(instrument_id, tf.value)
        return {
            "instrumentId": instrument_id,
            "timeframe": tf.value,
            "n": len(rows),
            "items": [dict(row.snapshot) for row in rows],
        }

    async def _feed_bars(self, instrument_id: str, timeframe: TimeFrame) -> list[AnalyticsBar]:
        raw = await self._ohlcv.get_bars(instrument_id, timeframe=timeframe, limit=2000)
        return _to_analytics(_closed_bars(raw, timeframe))

    async def _rebuild_feed(self, cards: list[Any], analytics_bars: list[AnalyticsBar]) -> None:
        for card in cards:
            await self._feed_card(card, analytics_bars)

    async def _feed_card(self, row: Any, analytics_bars: list[AnalyticsBar]) -> None:
        subsequent_dates = [
            _bar_date(bar.timestamp)
            for bar in analytics_bars
            if _bar_date(bar.timestamp) > row.as_of_bar_date
        ]
        prefix = [bar for bar in analytics_bars if _bar_date(bar.timestamp) <= row.as_of_bar_date]
        publish_index: int | None = None
        for index, bar in enumerate(analytics_bars):
            if _bar_date(bar.timestamp) == row.as_of_bar_date:
                publish_index = index
                break
        classified = classify_market_regime(prefix, math_version=MATH_VERSION_MARKET_REGIME_V0)
        regime: str | None = classified or None
        regime_gap: str | None = None
        if not prefix:
            regime_gap = "Sin barras as-of para clasificar el régimen."
            regime = None
        elif classified == NO_REGIME:
            regime_gap = "Régimen no clasificado: barras insuficientes o degeneradas."
            regime = None
        snapshot = build_feed_snapshot(
            card_id=row.id,
            instrument_id=row.instrument_id,
            timeframe=row.timeframe,
            as_of_bar_date=row.as_of_bar_date,
            engine_version=row.engine_version,
            publication=dict(row.publication),
            status=row.status,
            outcome=row.outcome,
            published_at=row.created_at.isoformat() if row.created_at else None,
            subsequent_bar_dates=subsequent_dates,
            regime=regime,
            regime_math_version=MATH_VERSION_MARKET_REGIME_V0,
            regime_gap=regime_gap,
            publish_index=publish_index,
        )
        existing = await self._analyses.get_feed(row.id)
        previous = None if existing is None else dict(existing.snapshot)
        merged, changed = merge_feed_snapshot(
            previous,
            snapshot,
            fed_at=datetime.now(UTC).isoformat(),
        )
        if not changed:
            return
        resolved = merged.get("resolvedBarDate")
        await self._analyses.upsert_feed(
            card_id=row.id,
            instrument_id=row.instrument_id,
            timeframe=row.timeframe,
            as_of_bar_date=row.as_of_bar_date,
            engine_version=str(merged.get("engineVersion") or row.engine_version),
            status=str(merged.get("status") or row.status),
            identity_key=str(merged.get("identityKey") or ""),
            resolved_bar_date=None if not resolved else date.fromisoformat(str(resolved)[:10]),
            snapshot=merged,
        )

    async def _hourly_bars(self, instrument_id: str, timeframe: TimeFrame) -> list[AnalyticsBar]:
        if timeframe != TimeFrame.D1:
            return []
        raw = await self._ohlcv.get_bars(instrument_id, timeframe=TimeFrame.H1, limit=800)
        return _to_analytics(raw)

    async def _peer_bar_sets(
        self,
        instrument: Any,
        timeframe: TimeFrame,
        current_bars: list[AnalyticsBar],
    ) -> list[list[AnalyticsBar]]:
        peers: list[list[AnalyticsBar]] = [current_bars]
        rows = await self._instruments.list_with_meta(exchange=instrument.exchange, active_only=True)
        for row in rows:
            peer_id = row.id
            if not peer_id or peer_id == instrument.id:
                continue
            raw = await self._ohlcv.get_bars(peer_id, timeframe=timeframe, limit=400)
            bars = _to_analytics(_closed_bars(raw, timeframe))
            if len(bars) >= 120:
                peers.append(bars)
            if len(peers) >= 3:
                break
        return peers

    def _manifest_sessions(
        self,
        instrument: Any,
        as_of_bar_date: date,
        last_bar_date: date,
    ) -> tuple[set[date] | None, str | None, str | None]:
        """Sesiones del manifiesto del venue o fallback declarado.

        Devuelve ``(sesiones, venue, motivo_fallback)``. Si no hay manifiesto o
        la fecha queda fuera de cobertura no se oculta: ``sesiones=None`` y el
        motivo se registra en el desenlace (``calendarSource=weekday_fallback``).
        """
        try:
            venue = canonical_calendar_venue(
                getattr(instrument, "exchange", None),
                yahoo_symbol=getattr(instrument, "yahoo_symbol", None),
                symbol=getattr(instrument, "symbol", None),
                country=getattr(instrument, "country", None),
            )
        except CalendarError as exc:
            return None, None, str(exc)
        if self._calendar_manifest_resolver is None:
            return None, venue, "calendar_resolver_not_configured"
        try:
            manifest = self._calendar_manifest_resolver(venue)
            if manifest is None:
                return None, venue, "calendar_manifest_unavailable"
            sessions = manifest.trading_days(
                as_of_bar_date + timedelta(days=1),
                last_bar_date,
            )
            return set(sessions), venue, None
        except CalendarError as exc:
            return None, venue, str(exc)

    async def _follow_card(
        self,
        row: Any,
        analytics_bars: list[AnalyticsBar],
        hourly_bars: list[AnalyticsBar],
        *,
        instrument: Any | None = None,
        timeframe: TimeFrame | None = None,
    ) -> bool:
        """Actualiza estado y evidencia. No reescribe la publicación. True si cierra ciclo."""
        publication = dict(row.publication)
        if publication.get("status") != "in_progress":
            return False
        subsequent = [
            bar
            for bar in analytics_bars
            if _bar_date(bar.timestamp) > row.as_of_bar_date
        ]
        engine_version = str(
            publication.get("engineVersion") or row.engine_version or ENGINE_V1
        )
        tf = timeframe or TimeFrame(str(getattr(row, "timeframe", "1d") or "1d"))
        if instrument is None and subsequent:
            instrument = await self._instruments.get_by_id(row.instrument_id)
        session_dates: set[date] | None = None
        calendar_venue: str | None = None
        calendar_fallback_reason: str | None = None
        if subsequent and instrument is not None and tf in {TimeFrame.D1, TimeFrame.W1}:
            last = _bar_date(subsequent[min(len(subsequent), 20) - 1].timestamp)
            session_dates, calendar_venue, calendar_fallback_reason = (
                self._manifest_sessions(instrument, row.as_of_bar_date, last)
            )
        outcome = resolve_analysis_outcome(
            direction=publication.get("direction"),
            invalidation=(publication.get("invalidation") or {}).get("price"),
            target1=(publication.get("target1") or {}).get("price"),
            target2=(publication.get("target2") or {}).get("price"),
            subsequent_bars=subsequent,
            entry=publication.get("referenceClose"),
            engine_version=engine_version,
            as_of_bar_date=row.as_of_bar_date,
            session_dates=session_dates,
            intrabar_bars=hourly_bars or None,
            timeframe=tf.value,
            calendar_venue=calendar_venue,
            calendar_fallback_reason=calendar_fallback_reason,
        )
        status = str(outcome["status"])
        await self._analyses.update_follow_up(
            row,
            status=status,
            outcome=outcome,
            news=row.news,
        )
        return status in TERMINAL_STATUSES

    async def acknowledge(self, proposal_id: str) -> dict[str, Any]:
        proposal = await self._analyses.get_proposal(proposal_id)
        if proposal is None:
            raise KeyError(proposal_id)
        if proposal.status != "awaiting_ack":
            raise ValueError("Solo se integra una propuesta que haya pasado las puertas.")
        if proposal.payload.get("promotableToGlobal") is False:
            raise ValueError("Un solo valor no puede promover el perfil global.")
        thresholds = proposal.payload.get("candidateThresholds") or {}
        version, _profile = await self._analyses.create_profile_version(
            engine_version=ANALYSIS_ENGINE_VERSION,
            indicator_pack=INDICATOR_PACK_ID,
            bullish_min_pct=float(thresholds["bullishMinPct"]),
            bearish_max_pct=float(thresholds["bearishMaxPct"]),
            parameters={
                "candidateThresholds": dict(thresholds),
                "source": "improvement_proposal",
            },
            source_proposal_id=str(proposal.id),
            activation_reason="human_ack",
        )
        await self._analyses.decide_proposal(proposal, "acknowledged")
        payload = _proposal_dict(proposal)
        payload["profileVersion"] = _profile_version_dict(version)
        return payload

    async def veto(self, proposal_id: str) -> dict[str, Any]:
        proposal = await self._analyses.get_proposal(proposal_id)
        if proposal is None:
            raise KeyError(proposal_id)
        payload = _proposal_dict(proposal)
        if proposal.status == "acknowledged":
            profile = await self._analyses.active_profile()
            previous_id = (
                None
                if profile is None
                else getattr(profile, "parent_version_id", None)
            )
            if not previous_id:
                raise ValueError("No hay versión anterior que restaurar.")
            restored = await self._analyses.activate_profile_version(str(previous_id))
            payload["profileVersion"] = _profile_version_dict(restored)
        await self._analyses.decide_proposal(proposal, "vetoed")
        return payload

    async def list_profile_versions(self) -> dict[str, Any]:
        active = await self._analyses.active_profile()
        versions = await self._analyses.list_profile_versions()
        return {
            "activeVersionId": None if active is None else str(active.id),
            "activeVersion": None if active is None else _profile_version_dict(active),
            "n": len(versions),
            "versions": [_profile_version_dict(item) for item in versions],
        }

    async def rollback_profile(
        self,
        target_version_id: str,
        *,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Activa una versión anterior sin borrar ni reescribir el historial."""
        target = await self._analyses.activate_profile_version(
            target_version_id,
            activation_reason=reason or "governed_rollback",
        )
        payload = _profile_version_dict(target)
        payload["rollbackReason"] = reason
        return payload


def _profile_version_dict(row: Any) -> dict[str, Any]:
    created_at = getattr(row, "created_at", None)
    return {
        "id": str(getattr(row, "id", "")),
        "versionId": str(getattr(row, "id", "")),
        "version": int(getattr(row, "version", 0) or 0),
        "parentVersionId": getattr(row, "parent_version_id", None),
        "engineVersion": getattr(row, "engine_version", None),
        "indicatorPack": getattr(row, "indicator_pack", None),
        "thresholds": {
            "bullishMinPct": float(getattr(row, "bullish_min_pct", 0.0)),
            "bearishMaxPct": float(getattr(row, "bearish_max_pct", 0.0)),
        },
        "parameters": dict(getattr(row, "parameters", None) or {}),
        "parameterHash": getattr(row, "parameter_hash", None),
        "sourceProposalId": getattr(row, "source_proposal_id", None),
        "activationReason": getattr(row, "activation_reason", None),
        "createdAt": created_at.isoformat() if created_at is not None else None,
    }


def _proposal_dict(row: Any) -> dict[str, Any]:
    return {
        "id": row.id,
        "status": row.status,
        "payload": row.payload,
    }
