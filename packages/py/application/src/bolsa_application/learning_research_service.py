"""Servicio de investigación gobernada ADR-059.2.

Orquesta corpus replay, diagnóstico, hipótesis pre-registradas, desarrollo,
hold-out sellado de acceso único y persistencia en tablas de investigación.
No modifica el ledger vivo, no promociona perfiles y no activa AUTO/PAPER/LIVE.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, Callable

from bolsa_analytics.analysis.experiment_v1 import (
    HOLDOUT_FRACTION,
    WALK_FORWARD_FOLDS,
    EMBARGO_BARS,
    REPLAY_CORPUS_VERSION,
    build_replay_corpus,
    build_replay_diagnosis,
    evaluate_development,
    evaluate_holdout,
    finalize_experiment,
    generate_hypotheses,
    seal_holdout,
)
from bolsa_analytics.analysis.experimental_v1 import BASELINE_CONFIG
from bolsa_analytics.indicators.compute import OhlcvBar

RegimeClassifier = Callable[[list[OhlcvBar]], str | None]


class LearningResearchService:
    """Ciclo gobernado de investigación con corpus replay separado del ledger vivo."""

    def __init__(
        self,
        research: Any,
        *,
        calendar_manifest_resolver: Callable[[str], Any | None] | None = None,
    ) -> None:
        self._research = research
        self._calendar_manifest_resolver = calendar_manifest_resolver

    async def create_replay_corpus(
        self,
        assets: dict[str, list[OhlcvBar]],
        *,
        corpus_version: str = REPLAY_CORPUS_VERSION,
        code_commit: str,
        calendar_hash: str,
        baseline_profile: dict[str, Any] | None = None,
        hourly_bars: dict[str, list[OhlcvBar]] | None = None,
        holdout_fraction: float = HOLDOUT_FRACTION,
        embargo_bars: int = EMBARGO_BARS,
        walk_forward_folds: int = WALK_FORWARD_FOLDS,
        persist: bool = True,
    ) -> dict[str, Any]:
        corpus = build_replay_corpus(
            assets,
            corpus_version=corpus_version,
            code_commit=code_commit,
            calendar_hash=calendar_hash,
            baseline_profile=baseline_profile,
            hourly_bars=hourly_bars,
            holdout_fraction=holdout_fraction,
            embargo_bars=embargo_bars,
            walk_forward_folds=walk_forward_folds,
        )
        if persist:
            await self._research.save_corpus(corpus)
        return corpus

    async def get_corpus(self, corpus_id: str) -> dict[str, Any]:
        corpus = await self._research.get_corpus(corpus_id)
        if corpus is None:
            raise KeyError(corpus_id)
        return dict(corpus)

    async def list_corpora(self) -> dict[str, Any]:
        corpora = await self._research.list_corpora()
        return {
            "n": len(corpora),
            "corpusKind": "replay",
            "liveSeparate": True,
            "corpora": corpora,
        }

    async def build_diagnosis(
        self,
        corpus_id: str,
        *,
        diagnosis_as_of: date | str | None = None,
        regime_classifier: RegimeClassifier | None = None,
        session_provider: Callable[[date, date], Any] | None = None,
    ) -> dict[str, Any]:
        corpus = await self.get_corpus(corpus_id)
        return build_replay_diagnosis(
            corpus,
            diagnosis_as_of=diagnosis_as_of,
            regime_classifier=regime_classifier,
            session_provider=session_provider,
        )

    async def propose_hypotheses(
        self,
        corpus_id: str,
        *,
        max_candidates_per_family: int = 3,
        diagnosis: dict[str, Any] | None = None,
        regime_classifier: RegimeClassifier | None = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        corpus = await self.get_corpus(corpus_id)
        if diagnosis is None:
            diagnosis = build_replay_diagnosis(corpus, regime_classifier=regime_classifier)
        generated = generate_hypotheses(
            diagnosis,
            corpus,
            max_candidates_per_family=max_candidates_per_family,
        )
        generated["corpusId"] = corpus.get("corpusId")
        generated["corpusKind"] = "replay"
        generated["diagnosisArtifactHash"] = diagnosis.get("artifactHash")
        if persist:
            for hypothesis in generated.get("hypotheses") or []:
                await self._research.save_hypothesis(
                    corpus_id,
                    hypothesis,
                    status="preregistered",
                )
        return generated

    async def list_hypotheses(
        self,
        *,
        corpus_id: str | None = None,
    ) -> dict[str, Any]:
        hypotheses = await self._research.list_hypotheses(corpus_id=corpus_id)
        return {
            "n": len(hypotheses),
            "corpusKind": "replay",
            "hypotheses": hypotheses,
        }

    async def get_hypothesis(self, hypothesis_id: str) -> dict[str, Any]:
        hypothesis = await self._research.get_hypothesis(hypothesis_id)
        if hypothesis is None:
            raise KeyError(hypothesis_id)
        return dict(hypothesis)

    async def run_experiment(
        self,
        hypothesis_id: str,
        *,
        evaluate_holdout_after_development: bool = True,
        explicit_holdout_authorization: str | None = None,
        regime_classifier: RegimeClassifier | None = None,
        session_provider: Callable[[date, date], Any] | None = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        hypothesis = await self.get_hypothesis(hypothesis_id)
        protocol = hypothesis.get("protocol") or {}
        corpus_id = str(protocol.get("corpusId") or "")
        if not corpus_id:
            raise ValueError("La hipótesis no declara corpusId.")
        corpus = await self.get_corpus(corpus_id)
        development = evaluate_development(
            corpus,
            hypothesis,
            regime_classifier=regime_classifier,
            session_provider=session_provider,
        )
        holdout_result: dict[str, Any] | None = None
        if development.get("status") == "ready_for_holdout":
            if not evaluate_holdout_after_development:
                return {
                    **development,
                    "experimentId": None,
                    "holdoutSkipped": True,
                    "note": "Desarrollo superado; el hold-out se abrirá tras pre-registro.",
                }
            holdout_meta = seal_holdout(corpus)
            access = await self._research.request_holdout_access(
                corpus_id=corpus_id,
                holdout_seal_hash=str(holdout_meta.get("sealHash")),
                hypothesis_id=str(hypothesis["hypothesisId"]),
                hypothesis_family=str(hypothesis.get("family") or "unknown"),
                explicit_authorization=explicit_holdout_authorization,
                metadata={
                    "developmentArtifactHash": development.get("artifactHash"),
                    "preregistrationHash": hypothesis.get("preregistrationHash"),
                },
            )
            if not access.get("allowed"):
                holdout_result = {
                    "experimentVersion": "adr059_2_experiment_v1",
                    "stage": "holdout",
                    "status": "rejected_by_holdout_gate",
                    "reasons": [
                        "Hold-out bloqueado: ya fue abierto para esta familia "
                        "de hipótesis; se requiere autorización expresa nueva."
                    ],
                    "gates": {"holdoutAccess": False},
                    "holdout": {
                        "sealHash": holdout_meta.get("sealHash"),
                        "singleAccess": True,
                        "evaluatedOnce": False,
                    },
                    "sampleInsufficient": True,
                    "holdoutAccessed": False,
                    "integratesAutomatically": False,
                    "activationAllowed": False,
                    "access": access,
                }
            else:
                holdout_result = evaluate_holdout(
                    corpus,
                    hypothesis,
                    access_token=str(holdout_meta.get("sealHash")),
                    regime_classifier=regime_classifier,
                    session_provider=session_provider,
                )
                holdout_result["holdout"]["accessId"] = access.get("accessId")
                holdout_result["holdout"]["override"] = bool(access.get("heldOutPreviously"))
        experiment = finalize_experiment(hypothesis, development, holdout_result)
        decision = str(experiment.get("decision") or "INCONCLUSA")
        status = str(experiment.get("status") or "rejected_by_development_gate")
        if persist:
            await self._research.save_experiment(
                experiment,
                hypothesis_id=str(hypothesis["hypothesisId"]),
                corpus_id=corpus_id,
            )
            await self._research.update_hypothesis_status(
                str(hypothesis["hypothesisId"]),
                {
                    "CONFIRMADA": "validated_awaiting_ack",
                    "REFUTADA": "refuted",
                    "INCONCLUSA": "inconclusive",
                }.get(decision, "refuted"),
            )
        return experiment

    async def get_experiment(self, experiment_id: str) -> dict[str, Any]:
        experiment = await self._research.get_experiment(experiment_id)
        if experiment is None:
            raise KeyError(experiment_id)
        return dict(experiment)

    async def list_experiments(
        self,
        *,
        hypothesis_id: str | None = None,
        corpus_id: str | None = None,
    ) -> dict[str, Any]:
        experiments = await self._research.list_experiments(
            hypothesis_id=hypothesis_id,
            corpus_id=corpus_id,
        )
        return {
            "n": len(experiments),
            "corpusKind": "replay",
            "liveSeparate": True,
            "experiments": experiments,
        }

    async def get_experiment_segments(self, experiment_id: str) -> dict[str, Any]:
        segments = await self._research.list_segment_results(experiment_id)
        return {"experimentId": experiment_id, "n": len(segments), "segments": segments}

    async def list_holdout_accesses(
        self,
        *,
        corpus_id: str | None = None,
    ) -> dict[str, Any]:
        accesses = await self._research.list_holdout_accesses(corpus_id=corpus_id)
        return {"n": len(accesses), "accesses": accesses}

    async def overview(
        self,
        *,
        corpus_id: str | None = None,
    ) -> dict[str, Any]:
        corpora = await self._research.list_corpora()
        hypotheses = await self._research.list_hypotheses(corpus_id=corpus_id)
        experiments = await self._research.list_experiments(corpus_id=corpus_id)
        accesses = await self._research.list_holdout_accesses(corpus_id=corpus_id)
        validated = [
            item
            for item in experiments
            if item.get("status") == "validated_awaiting_ack"
        ]
        recent = [
            {
                "experimentId": item.get("experimentId"),
                "hypothesisId": item.get("hypothesisId"),
                "hypothesisFamily": item.get("hypothesisFamily"),
                "status": item.get("status"),
                "decision": item.get("decision"),
                "gates": item.get("gates"),
                "reasons": item.get("reasons") or [],
                "ackEligible": bool(item.get("ackEligible")),
                "requiresHumanAck": bool(item.get("requiresHumanAck")),
                "artifactHash": item.get("artifactHash"),
                "holdoutAccessed": bool(item.get("holdoutAccessed")),
                "holdoutAccessedOnce": bool(item.get("holdoutAccessedOnce")),
                "integratesAutomatically": bool(item.get("integratesAutomatically")),
                "activationAllowed": bool(item.get("activationAllowed")),
            }
            for item in experiments[:10]
        ]
        return {
            "corpusKind": "replay",
            "liveSeparate": True,
            "corpora": len(corpora),
            "hypotheses": len(hypotheses),
            "experiments": len(experiments),
            "awaitingAck": len(validated),
            "holdoutAccesses": len(accesses),
            "decisions": {
                "CONFIRMADA": sum(1 for item in experiments if item.get("decision") == "CONFIRMADA"),
                "REFUTADA": sum(1 for item in experiments if item.get("decision") == "REFUTADA"),
                "INCONCLUSA": sum(1 for item in experiments if item.get("decision") == "INCONCLUSA"),
            },
            "proposals": [
                {
                    "hypothesisId": item.get("hypothesisId"),
                    "family": item.get("family"),
                    "status": item.get("status"),
                    "preregistrationHash": item.get("preregistrationHash"),
                    "proposedChangeHash": item.get("proposedChangeHash"),
                    "observedPattern": item.get("observedPattern"),
                    "proposedChange": item.get("proposedChange"),
                }
                for item in hypotheses[:10]
            ],
            "recentExperiments": recent,
            "activationAllowed": False,
            "generatedAt": datetime.now(UTC).isoformat(),
        }
