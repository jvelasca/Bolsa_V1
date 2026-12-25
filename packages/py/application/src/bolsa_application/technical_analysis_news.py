"""Bloque de noticias de la ficha. No altera los porcentajes técnicos."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, date, datetime, time
from typing import Any

from bolsa_ai.proxy import get_default_proxy
from bolsa_market.news_snapshot import heuristic_title_sentiment
from bolsa_market.yahoo_client import get_yahoo_finance_client

NEWS_CHANNEL_SCHEMA = "NewsChannelV1"
NEWS_CHANNEL_STANCES = ("bullish", "bearish", "neutral", "unknown")
NEWS_SUMMARY_MAX_LENGTH = 280
NEWS_INVALID_GAP = (
    "La respuesta del canal de noticias no cumple el contrato NewsChannelV1; "
    "se declara no concluyente."
)


def news_available_on_or_before(published_at: Any, as_of: date | None) -> bool:
    """True si el titular ya estaba disponible en el as-of de la ficha."""
    if published_at is None:
        return as_of is None
    if as_of is None:
        return True
    published = _as_datetime(published_at)
    if published is None:
        return False
    cutoff = datetime.combine(as_of, time(23, 59, 59), tzinfo=UTC)
    return published <= cutoff


def validate_news_channel_payload(
    payload: Any,
) -> tuple[dict[str, str] | None, list[str]]:
    """Valida el esquema contractual ``NewsChannelV1`` sin inventar sentimiento."""
    if not isinstance(payload, Mapping):
        return None, ["payload debe ser un objeto JSON"]
    errors: list[str] = []
    stance = payload.get("stance")
    if not isinstance(stance, str) or stance not in NEWS_CHANNEL_STANCES:
        errors.append(
            "stance debe ser uno de: " + ", ".join(NEWS_CHANNEL_STANCES)
        )
    summary_raw = payload.get("summary")
    summary = ""
    if not isinstance(summary_raw, str):
        errors.append("summary debe ser string")
    else:
        summary = summary_raw.strip()
        if not summary:
            errors.append("summary no puede estar vacío")
        elif len(summary) > NEWS_SUMMARY_MAX_LENGTH:
            errors.append(
                f"summary supera la longitud máxima ({NEWS_SUMMARY_MAX_LENGTH})"
            )
    if errors:
        return None, errors
    return {"stance": str(stance), "summary": summary}, []


async def build_news_block(
    yahoo_symbol: str | None,
    *,
    as_of: date | None = None,
    proxy: Any | None = None,
) -> dict[str, Any]:
    """Devuelve titulares y una lectura declarada. Sin canal, declara el hueco."""
    if not yahoo_symbol:
        return {
            "measured": False,
            "method": None,
            "stance": None,
            "summary": None,
            "items": [],
            "gap": "Sin noticias todavía: el instrumento no tiene símbolo de mercado.",
            "frozenAsOf": None if as_of is None else as_of.isoformat(),
        }
    try:
        raw_items = await get_yahoo_finance_client().fetch_news(yahoo_symbol, news_count=6)
    except Exception:  # noqa: BLE001 - el hueco se declara; no se inventa sentimiento
        raw_items = []
    items: list[dict[str, Any]] = []
    for item in raw_items:
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        published_at = item.get("providerPublishTime")
        if not news_available_on_or_before(published_at, as_of):
            continue
        items.append(
            {
                "title": title,
                "publishedAt": published_at,
                "source": str(item.get("publisher") or "yahoo"),
                "heuristicScore": heuristic_title_sentiment(title),
            }
        )
    if not items:
        return {
            "measured": False,
            "method": None,
            "stance": None,
            "summary": None,
            "items": [],
            "gap": "Sin noticias todavía.",
            "frozenAsOf": None if as_of is None else as_of.isoformat(),
        }

    headlines = "\n".join(f"- {item['title']}" for item in items)
    active_proxy = proxy
    if active_proxy is None:
        try:
            active_proxy = get_default_proxy()
        except Exception:  # noqa: BLE001 - sin proxy se usa el fallback declarado
            active_proxy = None
    completion = None
    if active_proxy is not None:
        try:
            completion = active_proxy.complete_structured(
                prompt_template_id="prompt_news_channel_v1",
                variables={"symbol": yahoo_symbol, "headlines": headlines},
                allow_cloud=False,
            )
        except Exception:  # noqa: BLE001 - el canal no puede tumbar la ficha
            completion = None
    if completion is not None:
        payload = getattr(completion, "payload", None)
        valid, errors = validate_news_channel_payload(payload)
        if valid is None:
            return {
                "measured": False,
                "method": "llm",
                "provider": getattr(completion, "provider", None),
                "stance": None,
                "summary": None,
                "items": items,
                "gap": NEWS_INVALID_GAP,
                "validationErrors": errors,
                "frozenAsOf": None if as_of is None else as_of.isoformat(),
            }
        stance = valid["stance"]
        summary = valid["summary"]
        return {
            "measured": stance != "unknown",
            "method": "llm",
            "provider": getattr(completion, "provider", None),
            "stance": stance,
            "summary": summary,
            "items": items,
            "gap": None if stance != "unknown" else "La lectura de noticias no fue concluyente.",
            "frozenAsOf": None if as_of is None else as_of.isoformat(),
        }

    scores = [float(item["heuristicScore"]) for item in items]
    mean = sum(scores) / len(scores)
    if mean > 0.15:
        stance = "bullish"
    elif mean < -0.15:
        stance = "bearish"
    else:
        stance = "neutral"
    return {
        "measured": True,
        "method": "heuristic_title_keywords",
        "stance": stance,
        "summary": "Lectura heurística de titulares. No modifica el porcentaje técnico.",
        "items": items,
        "gap": None,
        "frozenAsOf": None if as_of is None else as_of.isoformat(),
    }


def _as_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=UTC)
    if isinstance(value, str) and value:
        try:
            if value.isdigit():
                return datetime.fromtimestamp(int(value), tz=UTC)
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None
