"""Persistencia aislada del ciclo de investigación ADR-059.2.

Las tablas de investigación no tienen claves foráneas hacia las tablas vivas
ni escriben en el ledger de producción. El hold-out se sella y cada intento
de apertura queda auditado; un segundo acceso a la misma familia se bloquea
salvo autorización expresa.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_infrastructure.database.models import (
    AnalysisHoldoutAccessRow,
    AnalysisLearningExperimentRow,
    AnalysisLearningHypothesisRow,
    AnalysisLearningSegmentResultRow,
    AnalysisReplayCorpusRow,
)
from bolsa_infrastructure.ids import new_id


class SqlAlchemyLearningResearchRepository:
    """Repositorio de corpus replay, hipótesis, experimentos y hold-out."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save_corpus(self, corpus: dict[str, Any]) -> AnalysisReplayCorpusRow:
        corpus_id = str(corpus["corpusId"])
        existing = await self.get_corpus_row(corpus_id)
        if existing is not None:
            return existing
        row = AnalysisReplayCorpusRow(
            id=new_id(),
            corpus_id=corpus_id,
            corpus_version=str(corpus.get("corpusVersion") or "replay_corpus_v1"),
            corpus_kind=str(corpus.get("corpusKind") or "replay"),
            code_commit=str(corpus.get("codeCommit") or "unknown"),
            bars_hash=str(corpus.get("barsHash") or ""),
            calendar_hash=str(corpus.get("calendarHash") or ""),
            artifact_hash=str(corpus.get("artifactHash") or ""),
            baseline_profile=dict(corpus.get("baselineProfile") or {}),
            payload=dict(corpus),
            created_at=datetime.now(UTC),
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def get_corpus_row(self, corpus_id: str) -> AnalysisReplayCorpusRow | None:
        stmt = select(AnalysisReplayCorpusRow).where(
            AnalysisReplayCorpusRow.corpus_id == corpus_id
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_corpus(self, corpus_id: str) -> dict[str, Any] | None:
        row = await self.get_corpus_row(corpus_id)
        return None if row is None else dict(row.payload)

    async def list_corpora(self) -> list[dict[str, Any]]:
        stmt = select(AnalysisReplayCorpusRow).order_by(
            AnalysisReplayCorpusRow.created_at.desc()
        )
        result = await self._session.execute(stmt)
        return [
            {
                "corpusId": row.corpus_id,
                "corpusVersion": row.corpus_version,
                "corpusKind": row.corpus_kind,
                "codeCommit": row.code_commit,
                "barsHash": row.bars_hash,
                "calendarHash": row.calendar_hash,
                "artifactHash": row.artifact_hash,
                "createdAt": row.created_at.isoformat() if row.created_at else None,
                "construction": (row.payload or {}).get("construction"),
                "slices": (row.payload or {}).get("slices"),
            }
            for row in result.scalars().all()
        ]

    async def save_hypothesis(
        self,
        corpus_id: str,
        hypothesis: dict[str, Any],
        *,
        status: str = "preregistered",
    ) -> AnalysisLearningHypothesisRow:
        hypothesis_id = str(hypothesis["hypothesisId"])
        existing = await self.get_hypothesis_row(hypothesis_id)
        if existing is not None:
            return existing
        row = AnalysisLearningHypothesisRow(
            id=new_id(),
            hypothesis_id=hypothesis_id,
            corpus_id=corpus_id,
            family=str(hypothesis.get("family") or "unknown"),
            preregistration_hash=str(hypothesis.get("preregistrationHash") or ""),
            status=str(status),
            protocol=dict(hypothesis.get("protocol") or {}),
            payload=dict(hypothesis),
            created_at=datetime.now(UTC),
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def get_hypothesis_row(self, hypothesis_id: str) -> AnalysisLearningHypothesisRow | None:
        stmt = select(AnalysisLearningHypothesisRow).where(
            AnalysisLearningHypothesisRow.hypothesis_id == hypothesis_id
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_hypothesis(self, hypothesis_id: str) -> dict[str, Any] | None:
        row = await self.get_hypothesis_row(hypothesis_id)
        return None if row is None else dict(row.payload)

    async def update_hypothesis_status(self, hypothesis_id: str, status: str) -> None:
        row = await self.get_hypothesis_row(hypothesis_id)
        if row is not None:
            row.status = str(status)
            await self._session.flush()

    async def list_hypotheses(
        self,
        *,
        corpus_id: str | None = None,
    ) -> list[dict[str, Any]]:
        stmt = select(AnalysisLearningHypothesisRow).order_by(
            AnalysisLearningHypothesisRow.created_at.desc()
        )
        if corpus_id is not None:
            stmt = stmt.where(AnalysisLearningHypothesisRow.corpus_id == corpus_id)
        result = await self._session.execute(stmt)
        return [
            {
                **dict(row.payload),
                "status": row.status,
                "createdAt": row.created_at.isoformat() if row.created_at else None,
            }
            for row in result.scalars().all()
        ]

    async def save_experiment(
        self,
        experiment: dict[str, Any],
        *,
        hypothesis_id: str,
        corpus_id: str,
    ) -> AnalysisLearningExperimentRow:
        experiment_id = str(
            experiment.get("experimentId") or experiment.get("id") or new_id()
        )
        existing = await self.get_experiment_row(experiment_id)
        if existing is not None:
            return existing
        now = datetime.now(UTC)
        reasons_raw = experiment.get("reasons") or []
        payload = dict(experiment)
        payload["experimentId"] = experiment_id
        row = AnalysisLearningExperimentRow(
            id=experiment_id,
            experiment_id=experiment_id,
            hypothesis_id=hypothesis_id,
            corpus_id=corpus_id,
            status=str(experiment.get("status") or "inconclusive"),
            decision=str(experiment.get("decision") or "INCONCLUSA"),
            protocol_hash=experiment.get("protocolHash"),
            candidate_config_hash=experiment.get("candidateConfigHash"),
            baseline_config=dict(experiment.get("baselineConfig") or {}),
            candidate_config=dict(experiment.get("candidateConfig") or {}),
            development=experiment.get("development"),
            holdout=experiment.get("holdoutEvaluation"),
            result=payload,
            reasons=[str(item) for item in reasons_raw],
            ack_eligible=bool(experiment.get("ackEligible")),
            created_at=now,
            completed_at=now,
        )
        self._session.add(row)
        await self._session.flush()
        await self._replace_segment_results(experiment_id, experiment, now=now)
        return row

    async def _replace_segment_results(
        self,
        experiment_id: str,
        experiment: dict[str, Any],
        *,
        now: datetime,
    ) -> None:
        # Idempotencia: un experimento determinista no duplica sus segmentos.
        stmt = select(AnalysisLearningSegmentResultRow).where(
            AnalysisLearningSegmentResultRow.experiment_id == experiment_id
        )
        existing = list((await self._session.execute(stmt)).scalars().all())
        if existing:
            return
        rows: list[AnalysisLearningSegmentResultRow] = []
        development = experiment.get("development") or {}
        holdout = experiment.get("holdoutEvaluation") or {}
        segments: list[tuple[str, str, str, str, dict[str, Any]]] = []
        for arm in ("baseline", "candidate"):
            if isinstance(development.get(arm), dict):
                segments.append(("development", "overall", "overall", arm, development[arm]))
            if isinstance(holdout.get(arm), dict):
                segments.append(("holdout", "overall", "overall", arm, holdout[arm]))
            for group, kind in (
                ("byAsset", "asset"),
                ("byRegime", "regime"),
                ("byDirection", "direction"),
            ):
                for key, metrics in ((development.get(group) or {}).get(arm) or {}).items():
                    segments.append(("development", kind, str(key), arm, metrics))
                for key, metrics in ((holdout.get(group) or {}).get(arm) or {}).items():
                    segments.append(("holdout", kind, str(key), arm, metrics))
        for fold in (development.get("walkForward") or {}).get("folds") or []:
            fold_key = str(fold.get("fold"))
            for arm in ("baseline", "candidate"):
                metrics = fold.get(arm)
                if isinstance(metrics, dict):
                    segments.append(
                        ("development", "fold", fold_key, arm, metrics)
                    )
        for stage, kind, key, arm, metrics in segments:
            rows.append(
                AnalysisLearningSegmentResultRow(
                    id=new_id(),
                    experiment_id=experiment_id,
                    stage=stage,
                    segment_kind=kind,
                    segment_key=key,
                    arm=arm,
                    metrics=dict(metrics),
                    created_at=now,
                )
            )
        for row in rows:
            self._session.add(row)
        await self._session.flush()

    async def get_experiment_row(self, experiment_id: str) -> AnalysisLearningExperimentRow | None:
        stmt = select(AnalysisLearningExperimentRow).where(
            AnalysisLearningExperimentRow.experiment_id == experiment_id
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_experiment(self, experiment_id: str) -> dict[str, Any] | None:
        row = await self.get_experiment_row(experiment_id)
        return None if row is None else dict(row.result)

    async def mark_experiment_acknowledged(
        self,
        experiment_id: str,
        *,
        profile_version_id: str,
    ) -> None:
        row = await self.get_experiment_row(experiment_id)
        if row is None:
            return
        result = dict(row.result or {})
        result["acknowledged"] = True
        result["promotedProfileVersionId"] = str(profile_version_id)
        result["acknowledgedAt"] = datetime.now(UTC).isoformat()
        row.result = result
        row.status = "promoted_after_ack"
        await self._session.flush()

    async def list_experiments(
        self,
        *,
        hypothesis_id: str | None = None,
        corpus_id: str | None = None,
    ) -> list[dict[str, Any]]:
        stmt = select(AnalysisLearningExperimentRow).order_by(
            AnalysisLearningExperimentRow.created_at.desc()
        )
        if hypothesis_id is not None:
            stmt = stmt.where(AnalysisLearningExperimentRow.hypothesis_id == hypothesis_id)
        if corpus_id is not None:
            stmt = stmt.where(AnalysisLearningExperimentRow.corpus_id == corpus_id)
        result = await self._session.execute(stmt)
        return [dict(row.result) for row in result.scalars().all()]

    async def list_segment_results(self, experiment_id: str) -> list[dict[str, Any]]:
        stmt = (
            select(AnalysisLearningSegmentResultRow)
            .where(AnalysisLearningSegmentResultRow.experiment_id == experiment_id)
            .order_by(
                AnalysisLearningSegmentResultRow.stage.asc(),
                AnalysisLearningSegmentResultRow.segment_kind.asc(),
                AnalysisLearningSegmentResultRow.segment_key.asc(),
                AnalysisLearningSegmentResultRow.arm.asc(),
            )
        )
        result = await self._session.execute(stmt)
        return [
            {
                "stage": row.stage,
                "segmentKind": row.segment_kind,
                "segmentKey": row.segment_key,
                "arm": row.arm,
                "metrics": row.metrics,
            }
            for row in result.scalars().all()
        ]

    async def request_holdout_access(
        self,
        *,
        corpus_id: str,
        holdout_seal_hash: str,
        hypothesis_id: str,
        hypothesis_family: str,
        experiment_id: str | None = None,
        explicit_authorization: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Autoriza o bloquea la apertura del hold-out y audita el intento."""
        stmt = (
            select(AnalysisHoldoutAccessRow)
            .where(
                AnalysisHoldoutAccessRow.corpus_id == corpus_id,
                AnalysisHoldoutAccessRow.hypothesis_family == hypothesis_family,
                AnalysisHoldoutAccessRow.allowed.is_(True),
            )
            .order_by(AnalysisHoldoutAccessRow.requested_at.asc())
        )
        previous = list((await self._session.execute(stmt)).scalars().all())
        explicit = (explicit_authorization or "").strip()
        now = datetime.now(UTC)
        if previous and not explicit:
            row = AnalysisHoldoutAccessRow(
                id=new_id(),
                corpus_id=corpus_id,
                holdout_seal_hash=holdout_seal_hash,
                hypothesis_id=hypothesis_id,
                hypothesis_family=hypothesis_family,
                experiment_id=experiment_id,
                allowed=False,
                reason="holdout_already_accessed_for_family",
                explicit_authorization=None,
                metadata_payload=dict(metadata or {}),
                requested_at=now,
            )
            self._session.add(row)
            await self._session.flush()
            return {
                "allowed": False,
                "accessId": row.id,
                "reason": row.reason,
                "previousAccesses": len(previous),
            }
        reason = "holdout_access_override" if previous else "holdout_single_access_granted"
        row = AnalysisHoldoutAccessRow(
            id=new_id(),
            corpus_id=corpus_id,
            holdout_seal_hash=holdout_seal_hash,
            hypothesis_id=hypothesis_id,
            hypothesis_family=hypothesis_family,
            experiment_id=experiment_id,
            allowed=True,
            reason=reason,
            explicit_authorization=explicit or None,
            metadata_payload=dict(metadata or {}),
            requested_at=now,
        )
        self._session.add(row)
        await self._session.flush()
        return {
            "allowed": True,
            "accessId": row.id,
            "reason": reason,
            "previousAccesses": len(previous),
            "heldOutPreviously": bool(previous),
            "explicitAuthorization": explicit or None,
        }

    async def list_holdout_accesses(
        self,
        *,
        corpus_id: str | None = None,
    ) -> list[dict[str, Any]]:
        stmt = select(AnalysisHoldoutAccessRow).order_by(
            AnalysisHoldoutAccessRow.requested_at.asc()
        )
        if corpus_id is not None:
            stmt = stmt.where(AnalysisHoldoutAccessRow.corpus_id == corpus_id)
        result = await self._session.execute(stmt)
        return [
            {
                "accessId": row.id,
                "corpusId": row.corpus_id,
                "holdoutSealHash": row.holdout_seal_hash,
                "hypothesisId": row.hypothesis_id,
                "hypothesisFamily": row.hypothesis_family,
                "experimentId": row.experiment_id,
                "allowed": row.allowed,
                "reason": row.reason,
                "explicitAuthorization": row.explicit_authorization,
                "requestedAt": row.requested_at.isoformat() if row.requested_at else None,
            }
            for row in result.scalars().all()
        ]
