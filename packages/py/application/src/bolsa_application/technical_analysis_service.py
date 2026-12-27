"""Publica y sigue la ficha de análisis técnico. No envía órdenes."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from bolsa_analytics.analysis.card_v1 import (
    ANALYSIS_ENGINE_VERSION,
    build_technical_analysis_card,
)
from bolsa_analytics.analysis.experiment_v1 import validate_experiment_for_ack
from bolsa_analytics.analysis.experimental_v1 import (
    build_experimental_card,
    experiment_config_hash,
    experimental_identity,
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
        research_notifier: Callable[[dict[str, Any]], None] | None = None,
        research: Any | None = None,
    ) -> None:
        self._analyses = analyses
        self._ohlcv = ohlcv
        self._instruments = instruments
        self._calendar_manifest_resolver = calendar_manifest_resolver
        self._research_notifier = research_notifier
        self._research = research

    async def get_or_publish(
        self,
        instrument_id: str,
        *,
        timeframe: str = "1d",
        reanalyze: bool = False,
        include_fundamentals: bool = True,
        fundamental_mode: str = "complete",
    ) -> dict[str, Any]:
        tf = TimeFrame(timeframe)
        if tf not in _ALLOWED_TIMEFRAMES:
            raise ValueError("La ficha solo se publica en diario o semanal.")
        if fundamental_mode not in {"complete", "scoring_only", "off"}:
            raise ValueError("fundamental_mode debe ser complete, scoring_only u off.")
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
        observed_card_ids: set[str] = set()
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
            # ADR-059.2: cada transición de seguimiento alimenta el ledger en la
            # misma transacción que la ficha, antes de cualquier reconstrucción.
            await self._try_feed_card(open_card, analytics_bars)
            observed_card_ids.add(str(getattr(open_card, "id", "")))

        latest = await self._analyses.latest(instrument_id, tf.value)
        publish_new = (
            reanalyze
            or latest is None
            or (as_of is not None and latest.as_of_bar_date != as_of)
        )
        if publish_new:
            profile_parameters = dict(getattr(profile, "parameters", None) or {})
            experiment_config = profile_parameters.get("experimentConfig")
            if isinstance(experiment_config, dict) and experiment_config:
                # ADR-059.2: la ficha nueva consume la configuración íntegra
                # promovida tras ACK humano (motor, pack, pesos, periodos y
                # umbrales), no solo el par de umbrales.
                publication = build_experimental_card(analytics_bars, experiment_config)
            else:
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
                engine_version=str(publication.get("engineVersion") or ANALYSIS_ENGINE_VERSION),
                publication=publication,
                status=status,
                news=news,
            )
            # ADR-059.2: la ficha recién publicada se materializa en el ledger sin
            # esperar a una lectura posterior, incluidos neutral/no_target/etc.
            await self._try_feed_card(latest, analytics_bars)
            observed_card_ids.add(str(getattr(latest, "id", "")))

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
            await self._try_feed_card(latest, analytics_bars)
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
        missing_feed = await self._missing_feed_count()
        learning_signal = {
            "event": "technical_analysis_published_or_followed",
            "instrumentId": instrument_id,
            "timeframe": tf.value,
            "cardIds": sorted(card_id for card_id in observed_card_ids if card_id),
            "status": status,
            "feedRows": len(history),
            "missingFeedRows": missing_feed,
            "readyForResearch": missing_feed == 0,
        }

        fundamental = (
            await self._fundamental_pit_block(
                instrument_id,
                instrument,
                publication,
                analytics_bars,
                as_of,
                fundamental_mode=fundamental_mode,
            )
            if include_fundamentals and fundamental_mode != "off"
            else None
        )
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
            "fundamentalPit": fundamental,
            "improvement": proposal,
            "scorecard": scorecard,
            "scorecardSegmented": scorecard_segmented,
            "activeThresholds": {"bullishMinPct": bullish, "bearishMaxPct": bearish},
            "activeProfile": (
                None if profile is None else _profile_version_dict(profile)
            ),
            "learningSignal": learning_signal,
        }

    def notify_committed(self, payload: dict[str, Any]) -> None:
        """Avisa al planificador de investigación después del commit.

        El servicio no persiste ni promociona nada aquí: solo emite la señal
        idempotente con los cardIds afectados. Un fallo del notificador no
        cambia la respuesta ya confirmada de la ficha.
        """
        if self._research_notifier is None:
            return
        signal = payload.get("learningSignal")
        if not isinstance(signal, dict):
            return
        try:
            self._research_notifier(dict(signal))
        except Exception:  # noqa: BLE001 - el aviso es best-effort tras el commit
            return

    async def _fundamental_pit_block(
        self,
        instrument_id: str,
        instrument: Any,
        publication: dict[str, Any],
        analytics_bars: list[AnalyticsBar],
        as_of: date | None,
        *,
        fundamental_mode: str,
    ) -> dict[str, Any] | None:
        """Compone ``fundamental_pit_v1`` separado del payload técnico.

        El bloque se calcula al mismo ``asOf`` de la ficha y solo se devuelve
        con su estado de guard explícito. Nunca modifica ``publication``,
        ``news`` ni los porcentajes/estado técnico; un hueco queda como hueco.
        """
        from bolsa_application.fundamental_pit_contract_v1 import (
            build_fundamental_pit_contract,
            compute_fundamental_pit_contract_hash,
            evaluate_fundamental_pit_consumption,
        )

        getter = getattr(self._instruments, "get_profile_snapshot", None)
        snapshot: dict[str, Any] | None = None
        if callable(getter):
            loaded = await getter(instrument_id)
            if isinstance(loaded, dict):
                snapshot = loaded
        ticker = str(
            getattr(instrument, "yahoo_symbol", None)
            or getattr(instrument, "symbol", None)
            or instrument_id
        )
        close_price = publication.get("referenceClose")
        if close_price is None and analytics_bars:
            close_price = analytics_bars[-1].close
        regime: str | None = None
        if analytics_bars:
            try:
                classified = classify_market_regime(
                    analytics_bars,
                    math_version=MATH_VERSION_MARKET_REGIME_V0,
                )
                if classified and classified != NO_REGIME:
                    regime = str(classified)
            except Exception:  # noqa: BLE001 - régimen es contexto opcional
                regime = None
        contract = build_fundamental_pit_contract(
            instrument_id=instrument_id,
            ticker=ticker,
            as_of=(as_of or datetime.now(UTC).date()).isoformat(),
            profile_snapshot=snapshot,
            close_price=None if close_price is None else float(close_price),
            regime=regime,
        )
        guard = evaluate_fundamental_pit_consumption(
            contract,
            require_complete=fundamental_mode != "scoring_only",
        )
        block = dict(contract)
        block.update(
            {
                "guard": guard,
                "consumable": guard["consumable"],
                "requestedMode": fundamental_mode,
                "contractPayload": contract,
                "contractHashValid": (
                    compute_fundamental_pit_contract_hash(contract)
                    == contract.get("contractHash")
                ),
                "separateFromTechnicalEngine": True,
                "independentOfNewsChannel": True,
            }
        )
        return block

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
        diagnosis["feedCoverage"] = {
            "cardsPublished": len(history),
            "feedRowsForInstrument": len(rows),
            "missingFeedRows": await self._missing_feed_count(),
            "rawN": diagnosis["n"],
            "nonOverlappingEpisodes": diagnosis["overlap"]["nonOverlappingEpisodes"],
        }
        diagnosis["artifactHash"] = diagnosis_artifact_hash(diagnosis)
        return diagnosis

    async def reconcile_feed(
        self,
        *,
        limit: int = 500,
        diagnosis_as_of: date | None = None,
    ) -> dict[str, Any]:
        """Reconciliador ADR-059.2: alimenta fichas sin fila o con snapshot obsoleto."""
        candidates: list[Any] = []
        lister = getattr(self._analyses, "list_feed_reconciliation_candidates", None)
        if callable(lister):
            candidates = list(await lister(limit=limit))
        else:
            # Compatibilidad con repositorios mínimos de pruebas: no hay barrido global.
            candidates = []
        bars_by_key: dict[tuple[str, str], list[AnalyticsBar]] = {}
        reconciled: list[str] = []
        for card in candidates:
            instrument_id = str(getattr(card, "instrument_id", ""))
            timeframe_value = str(getattr(card, "timeframe", "1d") or "1d")
            key = (instrument_id, timeframe_value)
            if key not in bars_by_key:
                tf = TimeFrame(timeframe_value)
                raw = await self._ohlcv.get_bars(instrument_id, timeframe=tf, limit=2000)
                bars_by_key[key] = _to_analytics(_closed_bars(raw, tf))
            await self._try_feed_card(card, bars_by_key[key])
            card_id = str(getattr(card, "id", ""))
            if card_id:
                reconciled.append(card_id)
        # Segunda pasada para cubrir filas que cambiaron mientras se reconciliaba.
        if callable(lister):
            remaining = await lister(limit=limit)
        else:
            remaining = []
        missing = await self._missing_feed_count()
        as_of = diagnosis_as_of or datetime.now(UTC).date()
        rows = await self._list_all_feed_rows()
        diagnosis = diagnose_feed(rows, diagnosis_as_of=as_of) if rows else None
        return {
            "reconciledCardIds": reconciled,
            "reconciledCount": len(reconciled),
            "remainingCandidates": len(remaining),
            "missingFeedRows": missing,
            "complete": missing == 0 and len(remaining) == 0,
            "diagnosisAsOf": as_of.isoformat(),
            "diagnosisArtifactHash": None if diagnosis is None else diagnosis["artifactHash"],
            "modifiesPublication": False,
            "modifiesThresholds": False,
            "promotesImprovement": False,
            "activationAllowed": False,
        }

    async def global_diagnosis(
        self,
        *,
        diagnosis_as_of: date | None = None,
        corpus_kind: str = "live",
    ) -> dict[str, Any]:
        """Diagnóstico agregado del ledger vivo, separado de cualquier replay."""
        as_of = diagnosis_as_of or datetime.now(UTC).date()
        rows = await self._list_all_feed_rows()
        diagnosis = diagnose_feed(rows, diagnosis_as_of=as_of)
        diagnosis["corpusKind"] = "live"
        diagnosis["scope"] = "global"
        diagnosis["feedCoverage"] = {
            "feedRows": len(rows),
            "missingFeedRows": await self._missing_feed_count(),
            "rawN": diagnosis["n"],
            "nonOverlappingEpisodes": diagnosis["overlap"]["nonOverlappingEpisodes"],
        }
        diagnosis["replayCountsSeparate"] = True
        diagnosis["artifactHash"] = diagnosis_artifact_hash(diagnosis)
        return diagnosis

    async def _list_all_feed_rows(self) -> list[dict[str, Any]]:
        lister = getattr(self._analyses, "list_all_feed", None)
        if callable(lister):
            items = await lister()
            return [dict(item.snapshot) for item in items]
        return []

    async def _missing_feed_count(self) -> int:
        counter = getattr(self._analyses, "count_cards_missing_feed", None)
        if callable(counter):
            return int(await counter())
        return 0

    async def _try_feed_card(self, row: Any, analytics_bars: list[AnalyticsBar]) -> None:
        """Materializa una fila del ledger si el repositorio soporta feed."""
        if not callable(getattr(self._analyses, "get_feed", None)):
            return
        if not callable(getattr(self._analyses, "upsert_feed", None)):
            return
        await self._feed_card(row, analytics_bars)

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
        items = [dict(row.snapshot) for row in rows]
        return {
            "instrumentId": instrument_id,
            "timeframe": tf.value,
            "n": len(rows),
            "rawN": len(items),
            "corpusKind": "live",
            "items": items,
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

    def _research_repo(self) -> Any | None:
        if self._research is not None:
            return self._research
        getter = getattr(self._analyses, "get_experiment", None)
        if callable(getter):
            return self._analyses
        return None

    async def acknowledge(self, experiment_or_proposal_id: str) -> dict[str, Any]:
        """ACK humano: solo promueve un experimento validado identificado por ID.

        No confía en umbrales ni puertas incluidos en el payload de una
        propuesta: exige el artefacto experimental íntegro, con hold-out único
        evaluado, puertas verdes, hash reproducible y ``corpusKind=replay``.
        """
        requested = str(experiment_or_proposal_id)
        research = self._research_repo()
        experiment: dict[str, Any] | None = None
        proposal: Any | None = None

        if research is not None:
            getter = getattr(research, "get_experiment", None)
            if callable(getter):
                loaded = await getter(requested)
                if isinstance(loaded, dict):
                    experiment = dict(loaded)

        if experiment is None:
            proposal_getter = getattr(self._analyses, "get_proposal", None)
            proposal = (
                await proposal_getter(requested) if callable(proposal_getter) else None
            )
            if proposal is None:
                raise KeyError(requested)
            if proposal.status != "awaiting_ack":
                raise ValueError(
                    "Solo se integra una propuesta que haya pasado las puertas."
                )
            proposal_payload = dict(getattr(proposal, "payload", {}) or {})
            attached = proposal_payload.get("experiment")
            if isinstance(attached, dict):
                experiment = dict(attached)
            else:
                experiment_id = proposal_payload.get("experimentId") or proposal_payload.get(
                    "validatedExperimentId"
                )
                if not experiment_id:
                    raise ValueError(
                        "ACK requiere un experimento validado identificado por su ID; "
                        "no se aceptan umbrales sueltos en la propuesta."
                    )
                if research is None:
                    raise ValueError(
                        "ACK requiere el repositorio de experimentos validados."
                    )
                loaded = await research.get_experiment(str(experiment_id))
                if not isinstance(loaded, dict):
                    raise ValueError(
                        "El experimento referenciado por la propuesta no existe o no es válido."
                    )
                experiment = dict(loaded)

        expected_id = str(
            experiment.get("experimentId") or experiment.get("id") or requested
        )
        check = validate_experiment_for_ack(
            experiment,
            expected_experiment_id=expected_id,
        )
        if not check["valid"]:
            raise ValueError(
                "Experimento no válido para ACK: " + "; ".join(check["reasons"])
            )
        experiment_id = str(experiment["experimentId"])
        if proposal is None and experiment_id != requested:
            raise ValueError("El ID del experimento no coincide con el solicitado.")
        config = check["config"]
        assert isinstance(config, dict)
        identity = experimental_identity(config)
        bullish_min = float(config["thresholds"][0])
        bearish_max = float(config["thresholds"][1])
        parameters = {
            "source": "validated_experiment",
            "experimentConfig": config,
            "experimentConfigHash": experiment_config_hash(config),
            "experimentId": experiment_id,
            "experimentArtifactHash": experiment.get("artifactHash"),
            "hypothesisId": experiment.get("hypothesisId"),
            "preregistrationHash": experiment.get("preregistrationHash"),
            "decision": experiment.get("decision"),
            "experimentVersion": experiment.get("experimentVersion"),
            "corpusId": experiment.get("corpusId"),
        }
        holdout_eval = experiment.get("holdoutEvaluation") or {}
        holdout_meta = holdout_eval.get("holdout") or {}
        evaluation_snapshot = {
            "experimentId": experiment_id,
            "artifactHash": experiment.get("artifactHash"),
            "decision": experiment.get("decision"),
            "status": experiment.get("status"),
            "gates": experiment.get("gates"),
            "reasons": experiment.get("reasons"),
            "holdout": {
                "sealHash": holdout_meta.get("sealHash"),
                "startDate": holdout_meta.get("startDate"),
                "endDate": holdout_meta.get("endDate"),
                "evaluatedOnce": holdout_meta.get("evaluatedOnce"),
            },
            "baseline": holdout_eval.get("baseline"),
            "candidate": holdout_eval.get("candidate"),
            "multipleComparisons": holdout_eval.get("multipleComparisons"),
        }
        create_kwargs: dict[str, Any] = {
            "engine_version": identity["engineVersion"],
            "indicator_pack": identity["indicatorPack"],
            "bullish_min_pct": bullish_min,
            "bearish_max_pct": bearish_max,
            "parameters": parameters,
            "source_proposal_id": None if proposal is None else str(proposal.id),
            "activation_reason": "human_ack",
            "source_hypothesis_id": experiment.get("hypothesisId"),
            "source_experiment_id": experiment_id,
            "source_corpus_id": experiment.get("corpusId"),
            "evaluation_snapshot": evaluation_snapshot,
        }
        accepted = _accepted_kwargs(self._analyses.create_profile_version, create_kwargs)
        version, _profile = await self._analyses.create_profile_version(**accepted)
        if proposal is not None:
            await self._analyses.decide_proposal(proposal, "acknowledged")
            payload = _proposal_dict(proposal)
        else:
            payload = {
                "experimentId": experiment_id,
                "status": "acknowledged",
                "decision": experiment.get("decision"),
            }
        payload["experimentId"] = experiment_id
        payload["experiment"] = experiment
        payload["experimentConfig"] = config
        payload["profileVersion"] = _profile_version_dict(version)
        payload["activationAllowed"] = False
        payload["integratesAutomatically"] = False
        marker = getattr(research, "mark_experiment_acknowledged", None)
        if callable(marker):
            await marker(experiment_id, profile_version_id=str(getattr(version, "id", "")))
        return payload

    async def veto(
        self,
        proposal_or_experiment_id: str,
        *,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        actor_text = _required_text(actor, "El actor del veto")
        reason_text = _required_text(reason, "El motivo del veto")
        requested = str(proposal_or_experiment_id)
        proposal_getter = getattr(self._analyses, "get_proposal", None)
        proposal = (
            await proposal_getter(requested) if callable(proposal_getter) else None
        )
        if proposal is None:
            research = self._research_repo()
            experiment = None
            if research is not None:
                getter = getattr(research, "get_experiment", None)
                if callable(getter):
                    experiment = await getter(requested)
            if experiment is None:
                raise KeyError(requested)
            profile = await self._analyses.active_profile()
            active_experiment = (
                None
                if profile is None
                else getattr(profile, "source_experiment_id", None)
                or (getattr(profile, "parameters", None) or {}).get("experimentId")
            )
            if str(active_experiment or "") != requested:
                raise ValueError(
                    "No hay una versión activa promovida desde este experimento."
                )
            previous_id = getattr(profile, "parent_version_id", None)
            if not previous_id:
                raise ValueError("No hay versión anterior que restaurar.")
            restored, event = await self._analyses.rollback_profile_version(
                from_version_id=str(profile.id),
                target_version_id=str(previous_id),
                actor=actor_text,
                reason=reason_text,
            )
            return {
                "experimentId": requested,
                "status": "vetoed",
                "profileVersion": _profile_version_dict(restored),
                "rollbackEvent": _rollback_event_dict(event),
            }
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
            if profile is None:
                raise ValueError("No hay versión activa que restaurar.")
            restored, event = await self._analyses.rollback_profile_version(
                from_version_id=str(profile.id),
                target_version_id=str(previous_id),
                actor=actor_text,
                reason=reason_text,
            )
            payload["profileVersion"] = _profile_version_dict(restored)
            payload["rollbackEvent"] = _rollback_event_dict(event)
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
        from_version_id: str,
        target_version_id: str,
        *,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        """Recupera una versión promovida anterior con auditoría inmutable.

        Diferente de la promoción: no exige ni crea un candidato elegible, pero
        exige identificar la versión activa que se revierte, un destino que sea
        su antepasado íntegro y actor/motivo explícitos.
        """
        from_id = _required_text(from_version_id, "La versión de origen")
        target_id = _required_text(target_version_id, "La versión destino")
        actor_text = _required_text(actor, "El actor del rollback")
        reason_text = _required_text(reason, "El motivo del rollback")
        target, event = await self._analyses.rollback_profile_version(
            from_version_id=from_id,
            target_version_id=target_id,
            actor=actor_text,
            reason=reason_text,
        )
        payload = _profile_version_dict(target)
        payload["rollbackReason"] = reason_text
        payload["rollbackEvent"] = _rollback_event_dict(event)
        return payload


def _accepted_kwargs(func: Callable[..., Any], kwargs: dict[str, Any]) -> dict[str, Any]:
    """Adapta kwargs a repositorios mínimos de pruebas sin ocultar TypeError reales."""
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return dict(kwargs)
    parameters = signature.parameters
    if any(item.kind is inspect.Parameter.VAR_KEYWORD for item in parameters.values()):
        return dict(kwargs)
    return {key: value for key, value in kwargs.items() if key in parameters}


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
        "sourceHypothesisId": getattr(row, "source_hypothesis_id", None),
        "sourceExperimentId": getattr(row, "source_experiment_id", None),
        "sourceCorpusId": getattr(row, "source_corpus_id", None),
        "evaluationSnapshot": getattr(row, "evaluation_snapshot", None),
        "activationReason": getattr(row, "activation_reason", None),
        "createdAt": created_at.isoformat() if created_at is not None else None,
    }


def _required_text(value: str | None, label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ValueError(f"{label} es obligatorio.")
    return text


def _rollback_event_dict(row: Any) -> dict[str, Any]:
    created_at = getattr(row, "created_at", None)
    return {
        "id": str(getattr(row, "id", "")),
        "fromVersionId": getattr(row, "from_version_id", None),
        "toVersionId": getattr(row, "to_version_id", None),
        "fromVersionNumber": int(getattr(row, "from_version_number", 0) or 0),
        "toVersionNumber": int(getattr(row, "to_version_number", 0) or 0),
        "relation": getattr(row, "relation", "ancestor_restore"),
        "targetParameterHash": getattr(row, "target_parameter_hash", None),
        "actor": getattr(row, "actor", None),
        "reason": getattr(row, "reason", None),
        "createdAt": created_at.isoformat() if created_at is not None else None,
    }


def _proposal_dict(row: Any) -> dict[str, Any]:
    return {
        "id": row.id,
        "status": row.status,
        "payload": row.payload,
    }
