"""Persistencia de la ficha de análisis técnico y de sus propuestas de mejora."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_infrastructure.database.models import (
    AnalysisEngineProfileRow,
    AnalysisEngineProfileVersionRow,
    AnalysisImprovementProposalRow,
    AnalysisOutcomeFeedRow,
    InstrumentTechnicalAnalysisRow,
)
from bolsa_infrastructure.ids import new_id

ACTIVE_PROFILE_ID = "active"


def profile_parameter_hash(
    *,
    engine_version: str,
    indicator_pack: str,
    bullish_min_pct: float,
    bearish_max_pct: float,
    parameters: dict[str, Any] | None = None,
) -> str:
    """Hash canónico de los parámetros inmutables de una versión de perfil."""
    payload = {
        "engineVersion": str(engine_version),
        "indicatorPack": str(indicator_pack),
        "bullishMinPct": float(bullish_min_pct),
        "bearishMaxPct": float(bearish_max_pct),
        "parameters": dict(parameters or {}),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _profile_version_snapshot(row: AnalysisEngineProfileVersionRow) -> dict[str, Any]:
    return {
        "versionId": row.id,
        "version": int(row.version),
        "bullishMinPct": float(row.bullish_min_pct),
        "bearishMaxPct": float(row.bearish_max_pct),
    }


class SqlAlchemyTechnicalAnalysisRepository:
    """Lee y escribe fichas. La publicación no se actualiza tras el insert."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def latest(
        self,
        instrument_id: str,
        timeframe: str,
    ) -> InstrumentTechnicalAnalysisRow | None:
        stmt = (
            select(InstrumentTechnicalAnalysisRow)
            .where(
                InstrumentTechnicalAnalysisRow.instrument_id == instrument_id,
                InstrumentTechnicalAnalysisRow.timeframe == timeframe,
            )
            .order_by(InstrumentTechnicalAnalysisRow.created_at.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for(
        self,
        instrument_id: str,
        timeframe: str,
    ) -> list[InstrumentTechnicalAnalysisRow]:
        stmt = (
            select(InstrumentTechnicalAnalysisRow)
            .where(
                InstrumentTechnicalAnalysisRow.instrument_id == instrument_id,
                InstrumentTechnicalAnalysisRow.timeframe == timeframe,
            )
            .order_by(InstrumentTechnicalAnalysisRow.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_open(
        self,
        instrument_id: str,
        timeframe: str,
    ) -> list[InstrumentTechnicalAnalysisRow]:
        stmt = (
            select(InstrumentTechnicalAnalysisRow)
            .where(
                InstrumentTechnicalAnalysisRow.instrument_id == instrument_id,
                InstrumentTechnicalAnalysisRow.timeframe == timeframe,
                InstrumentTechnicalAnalysisRow.status == "in_progress",
            )
            .order_by(InstrumentTechnicalAnalysisRow.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def insert_publication(
        self,
        *,
        instrument_id: str,
        timeframe: str,
        as_of_bar_date: date,
        engine_version: str,
        publication: dict[str, Any],
        status: str,
        news: dict[str, Any] | None,
    ) -> InstrumentTechnicalAnalysisRow:
        row = InstrumentTechnicalAnalysisRow(
            id=new_id(),
            instrument_id=instrument_id,
            timeframe=timeframe,
            as_of_bar_date=as_of_bar_date,
            engine_version=engine_version,
            publication=publication,
            status=status,
            outcome=None,
            news=news,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def update_follow_up(
        self,
        row: InstrumentTechnicalAnalysisRow,
        *,
        status: str,
        outcome: dict[str, Any] | None,
        news: dict[str, Any] | None,
    ) -> InstrumentTechnicalAnalysisRow:
        row.status = status
        row.outcome = outcome
        row.news = news
        row.updated_at = datetime.now(UTC)
        await self._session.flush()
        return row

    async def active_profile(self) -> AnalysisEngineProfileVersionRow | None:
        """Devuelve la versión activa inmutable; nunca modifica filas históricas."""
        profile = await self._session.get(AnalysisEngineProfileRow, ACTIVE_PROFILE_ID)
        if profile is None or not profile.active_version_id:
            return None
        return await self.get_profile_version(str(profile.active_version_id))

    async def get_profile_version(
        self,
        version_id: str,
    ) -> AnalysisEngineProfileVersionRow | None:
        return await self._session.get(AnalysisEngineProfileVersionRow, version_id)

    async def list_profile_versions(self) -> list[AnalysisEngineProfileVersionRow]:
        stmt = select(AnalysisEngineProfileVersionRow).order_by(
            AnalysisEngineProfileVersionRow.version.desc()
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def _locked_profile_row(self) -> AnalysisEngineProfileRow | None:
        stmt = (
            select(AnalysisEngineProfileRow)
            .where(AnalysisEngineProfileRow.id == ACTIVE_PROFILE_ID)
            .with_for_update()
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def _touch_profile_pointer(
        self,
        *,
        row: AnalysisEngineProfileVersionRow,
        active_row: AnalysisEngineProfileVersionRow | None,
    ) -> AnalysisEngineProfileRow:
        profile = await self._locked_profile_row()
        now = datetime.now(UTC)
        previous = None if active_row is None else _profile_version_snapshot(active_row)
        if profile is None:
            profile = AnalysisEngineProfileRow(
                id=ACTIVE_PROFILE_ID,
                bullish_min_pct=float(row.bullish_min_pct),
                bearish_max_pct=float(row.bearish_max_pct),
                previous=previous,
                active_version_id=row.id,
                updated_at=now,
            )
            self._session.add(profile)
        else:
            profile.bullish_min_pct = float(row.bullish_min_pct)
            profile.bearish_max_pct = float(row.bearish_max_pct)
            profile.previous = previous
            profile.active_version_id = row.id
            profile.updated_at = now
        await self._session.flush()
        return profile

    async def create_profile_version(
        self,
        *,
        engine_version: str,
        indicator_pack: str,
        bullish_min_pct: float,
        bearish_max_pct: float,
        parameters: dict[str, Any] | None = None,
        source_proposal_id: str | None = None,
        activation_reason: str,
        parent_version_id: str | None = None,
        source_hypothesis_id: str | None = None,
        source_experiment_id: str | None = None,
        source_corpus_id: str | None = None,
        evaluation_snapshot: dict[str, Any] | None = None,
    ) -> tuple[AnalysisEngineProfileVersionRow, AnalysisEngineProfileRow]:
        """Crea una versión inmutable hija de la activa y mueve el puntero."""
        profile = await self._locked_profile_row()
        current = await self.active_profile()
        parent = None
        target_parent_id = parent_version_id
        if target_parent_id is None and current is not None:
            target_parent_id = current.id
        if target_parent_id is not None:
            parent = await self.get_profile_version(target_parent_id)
            if parent is None:
                raise KeyError(target_parent_id)
        if current is not None and parent is not None and parent.id != current.id:
            # El padre explícito debe ser la versión activa; el historial no se reordena.
            raise ValueError("La versión padre debe ser la versión activa actual.")
        if target_parent_id is None and current is not None:
            target_parent_id = current.id
        max_version = await self._session.scalar(
            select(func.max(AnalysisEngineProfileVersionRow.version))
        )
        next_version = int(max_version or 0) + 1
        params = dict(parameters or {})
        now = datetime.now(UTC)
        row = AnalysisEngineProfileVersionRow(
            id=new_id(),
            version=next_version,
            parent_version_id=target_parent_id,
            engine_version=str(engine_version),
            indicator_pack=str(indicator_pack),
            bullish_min_pct=float(bullish_min_pct),
            bearish_max_pct=float(bearish_max_pct),
            parameters=params,
            parameter_hash=profile_parameter_hash(
                engine_version=str(engine_version),
                indicator_pack=str(indicator_pack),
                bullish_min_pct=float(bullish_min_pct),
                bearish_max_pct=float(bearish_max_pct),
                parameters=params,
            ),
            source_proposal_id=source_proposal_id,
            source_hypothesis_id=source_hypothesis_id,
            source_experiment_id=source_experiment_id,
            source_corpus_id=source_corpus_id,
            evaluation_snapshot=evaluation_snapshot,
            activation_reason=str(activation_reason),
            created_at=now,
        )
        self._session.add(row)
        await self._session.flush()
        # ``profile`` se consulta con lock; el puntero se mueve en la misma transacción.
        assert profile is None or profile.id == ACTIVE_PROFILE_ID
        updated_profile = await self._touch_profile_pointer(
            row=row,
            active_row=current,
        )
        return row, updated_profile

    async def activate_profile_version(
        self,
        version_id: str,
        *,
        activation_reason: str | None = None,
    ) -> AnalysisEngineProfileVersionRow:
        """Activa una versión histórica anterior sin borrar ni reescribir historial."""
        target = await self.get_profile_version(version_id)
        if target is None:
            raise KeyError(version_id)
        current = await self.active_profile()
        if current is not None:
            if current.id == target.id:
                raise ValueError("La versión indicada ya es la versión activa.")
            if int(target.version) >= int(current.version):
                raise ValueError("Solo se puede volver a una versión anterior.")
        await self._touch_profile_pointer(row=target, active_row=current)
        return target

    async def add_proposal(
        self,
        *,
        instrument_id: str,
        status: str,
        payload: dict[str, Any],
    ) -> AnalysisImprovementProposalRow:
        row = AnalysisImprovementProposalRow(
            id=new_id(),
            instrument_id=instrument_id,
            status=status,
            payload=payload,
            created_at=datetime.now(UTC),
            decided_at=None,
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def latest_open_proposal(self, instrument_id: str) -> AnalysisImprovementProposalRow | None:
        stmt = (
            select(AnalysisImprovementProposalRow)
            .where(
                AnalysisImprovementProposalRow.instrument_id == instrument_id,
                AnalysisImprovementProposalRow.status == "awaiting_ack",
            )
            .order_by(AnalysisImprovementProposalRow.created_at.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_proposal(self, proposal_id: str) -> AnalysisImprovementProposalRow | None:
        return await self._session.get(AnalysisImprovementProposalRow, proposal_id)

    async def decide_proposal(
        self,
        row: AnalysisImprovementProposalRow,
        status: str,
    ) -> AnalysisImprovementProposalRow:
        row.status = status
        row.decided_at = datetime.now(UTC)
        await self._session.flush()
        return row

    async def get_feed(self, card_id: str) -> AnalysisOutcomeFeedRow | None:
        stmt = select(AnalysisOutcomeFeedRow).where(AnalysisOutcomeFeedRow.card_id == card_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_feed_reconciliation_candidates(
        self,
        *,
        limit: int = 500,
    ) -> list[InstrumentTechnicalAnalysisRow]:
        """Fichas sin fila de feed o con fila potencialmente obsoleta."""
        stmt = (
            select(InstrumentTechnicalAnalysisRow)
            .outerjoin(
                AnalysisOutcomeFeedRow,
                AnalysisOutcomeFeedRow.card_id == InstrumentTechnicalAnalysisRow.id,
            )
            .where(
                or_(
                    AnalysisOutcomeFeedRow.id.is_(None),
                    AnalysisOutcomeFeedRow.updated_at
                    < InstrumentTechnicalAnalysisRow.updated_at,
                )
            )
            .order_by(InstrumentTechnicalAnalysisRow.updated_at.asc())
            .limit(int(limit))
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def count_cards_missing_feed(self) -> int:
        """Número de fichas publicadas sin fila en el ledger de desenlaces."""
        stmt = (
            select(func.count())
            .select_from(InstrumentTechnicalAnalysisRow)
            .outerjoin(
                AnalysisOutcomeFeedRow,
                AnalysisOutcomeFeedRow.card_id == InstrumentTechnicalAnalysisRow.id,
            )
            .where(AnalysisOutcomeFeedRow.id.is_(None))
        )
        result = await self._session.scalar(stmt)
        return int(result or 0)

    async def list_all_feed(self, *, limit: int = 5000) -> list[AnalysisOutcomeFeedRow]:
        """Ledger de todos los valores para diagnóstico agregado."""
        stmt = (
            select(AnalysisOutcomeFeedRow)
            .order_by(
                AnalysisOutcomeFeedRow.as_of_bar_date.asc(),
                AnalysisOutcomeFeedRow.card_id.asc(),
            )
            .limit(int(limit))
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_feed(
        self,
        instrument_id: str,
        timeframe: str,
    ) -> list[AnalysisOutcomeFeedRow]:
        stmt = (
            select(AnalysisOutcomeFeedRow)
            .where(
                AnalysisOutcomeFeedRow.instrument_id == instrument_id,
                AnalysisOutcomeFeedRow.timeframe == timeframe,
            )
            .order_by(
                AnalysisOutcomeFeedRow.as_of_bar_date.asc(),
                AnalysisOutcomeFeedRow.card_id.asc(),
            )
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def upsert_feed(
        self,
        *,
        card_id: str,
        instrument_id: str,
        timeframe: str,
        as_of_bar_date: date,
        engine_version: str,
        status: str,
        identity_key: str,
        resolved_bar_date: date | None,
        snapshot: dict[str, Any],
    ) -> tuple[AnalysisOutcomeFeedRow, bool]:
        """Inserta o actualiza la fila vigente. El mismo snapshot no duplica."""
        now = datetime.now(UTC)
        row = await self.get_feed(card_id)
        if row is None:
            row = AnalysisOutcomeFeedRow(
                id=new_id(),
                card_id=card_id,
                instrument_id=instrument_id,
                timeframe=timeframe,
                as_of_bar_date=as_of_bar_date,
                engine_version=engine_version,
                status=status,
                identity_key=identity_key,
                resolved_bar_date=resolved_bar_date,
                snapshot=snapshot,
                fed_at=now,
                updated_at=now,
            )
            self._session.add(row)
            await self._session.flush()
            return row, True
        if row.snapshot == snapshot:
            return row, False
        row.status = status
        row.identity_key = identity_key
        row.resolved_bar_date = resolved_bar_date
        row.snapshot = snapshot
        row.updated_at = now
        await self._session.flush()
        return row, True
