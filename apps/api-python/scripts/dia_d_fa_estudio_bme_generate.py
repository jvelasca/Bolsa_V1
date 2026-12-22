#!/usr/bin/env python3
"""Genera los lotes FA PIT (``fa_statement_pack_v2``) de los 33 BME de ESTUDIO.

Fuentes oficiales (fail-closed):
- Estados financieros consolidados auditados en formato ESEF XBRL-JSON de
  ``filings.xbrl.org`` (ficheros en caché local ``data/pit-cache/esef-filings``,
  ignorada por git).
- Fechas de publicación oficiales del registro público CNMV IFA
  (``cnmv-ifa-publications.json``) para fijar ``availableAt``.
- Casos FY2020 sin ESEF disponible (SAB inline XBRL; LOG y SCYR PDF CNMV
  AUDITA) extraídos de los artefactos oficiales ya descargados en caché.

Cada ejercicio se extrae de forma determinista; si falta un campo contable
nuclear o la fecha oficial de publicación, el ejercicio no se emite y se
reporta como hueco. Los PDFs/JSON masivos nunca se copian al repo: solo
manifiestos, hashes, extractos y valores.

Uso::

    python apps/api-python/scripts/dia_d_fa_estudio_bme_generate.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
_CACHE = _REPO_ROOT / "data" / "pit-cache"
_ESEF_DIR = _CACHE / "esef-filings"
_EVIDENCE_ROOT = (
    _REPO_ROOT / "docs" / "engineering" / "evidence" / "dia-d-estudio-2026-12-19"
)
_DEFAULT_OUT = _EVIDENCE_ROOT / "fa-estudio-bme-pit-2026-12-21"
_SECTOR_EVIDENCE = _EVIDENCE_ROOT / "sector-estudio-bme-pit-2026-12-21" / "por-valor"

_BME_ESTUDIO = [
    "ACX",
    "AENA",
    "ALM",
    "AMS",
    "ANA",
    "BBVA",
    "BKT",
    "CABK",
    "CAF",
    "CLNX",
    "COL",
    "ELE",
    "ENG",
    "FDR",
    "FER",
    "GRF",
    "IAG",
    "IBE",
    "IDR",
    "ITX",
    "LOG",
    "MAP",
    "MEL",
    "NTGY",
    "PHM",
    "RED",
    "REP",
    "ROVI",
    "SAB",
    "SCYR",
    "TEF",
    "UNI",
    "VIS",
]
_FINANCIALS = {"BBVA", "CABK", "SAB", "BKT", "UNI", "MAP"}
_TAG_RE = re.compile(r"<[^>]+>")
_NUM_RE = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+|\d{4,})(?![\d.,])")

# Casos FY2020 sin ESEF: valores auditados (euros) de los estados publicados en
# los artefactos oficiales ya descargados. Las claves de página remiten a los
# extractos en data/pit-cache (LOG/SCYR) y al informe inline XBRL (SAB).
_SPECIAL_FY2020: dict[str, dict[str, Any]] = {
    "LOG": {
        "endDate": "2020-09-30",
        "sourceArtifact": "log-fy2020-pages.txt",
        "pages": "11-15",
        "totalAssets": 7_846_940_000.0,
        "totalStockholderEquity": 514_164_000.0,
        "totalRevenue": 10_559_080_000.0,
        "netIncome": 157_184_000.0,
        "operatingIncome": 206_436_000.0,
        "totalCashFromOperatingActivities": 830_104_000.0,
        "capitalExpenditures": -37_725_000.0,
        "formulas": {
            "totalRevenue": "Estados de Resultados consolidados: 'Ingresos ordinarios' 10.559.080 miles EUR",
            "capitalExpenditures": "-(Inmovilizado material 25.409 + Inmovilizado intangible 12.316) miles EUR",
            "totalStockholderEquity": "Balance: 'Patrimonio neto atribuible a los accionistas de la Sociedad Dominante' 514.164 miles EUR",
        },
    },
    "SCYR": {
        "endDate": "2020-12-31",
        "sourceArtifact": "scry-fy2020-pages.txt",
        "pages": "15-22",
        "totalAssets": 14_391_657_000.0,
        "totalStockholderEquity": 557_307_000.0,
        "totalRevenue": 4_547_878_000.0,
        "netIncome": 35_697_000.0,
        "operatingIncome": 467_126_000.0,
        "totalCashFromOperatingActivities": 545_230_000.0,
        "capitalExpenditures": -135_013_000.0,
        "formulas": {
            "totalRevenue": "Cuenta de Resultados: 'Cifra de negocios' 4.547.878 miles EUR",
            "operatingIncome": "Cuenta de Resultados: 'RESULTADO DE EXPLOTACION' 467.126 miles EUR",
            "capitalExpenditures": "-(Inmovilizado material, intangible, proyecto concesional e inversiones inmobiliarias 135.013) miles EUR",
            "totalStockholderEquity": "Balance: 'PATRIMONIO NETO DE LA SOCIEDAD DOMINANTE' 557.307 miles EUR",
        },
    },
    "SAB": {
        "endDate": "2020-12-31",
        "sourceArtifact": "sab-fy2020-inline-facts.json",
        "pages": "inline XBRL FY2020",
        "formulas": {
            "totalRevenue": "Inline XBRL sab:MargenBruto (margen bruto de la cuenta de resultados consolidada)",
            "capitalExpenditures": "-(PurchaseOfPropertyPlantAndEquipment 394.647M + PurchaseOfIntangibleAssets 288.371M)",
        },
    },
}

_FIELD_LABELS = {
    "totalAssets": "Total activo",
    "totalStockholderEquity": "Patrimonio neto atribuible a la dominante",
    "ordinarySharesNumber": "Número de acciones ordinarias",
    "totalRevenue": "Ingresos totales",
    "netIncome": "Resultado neto atribuible",
    "operatingIncome": "Resultado de explotación",
    "totalCashFromOperatingActivities": "Flujo de caja de explotación",
    "capitalExpenditures": "Capex (pagos de inversión en inmovilizado)",
}


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genera paquetes FA PIT v2 de los 33 BME de ESTUDIO"
    )
    parser.add_argument("--esef-dir", type=Path, default=_ESEF_DIR)
    parser.add_argument("--out-dir", type=Path, default=_DEFAULT_OUT)
    parser.add_argument(
        "--tickers",
        default="",
        help="Lista separada por comas (por defecto los 33 BME completos)",
    )
    parser.add_argument(
        "--keep-existing",
        action="store_true",
        help="No sobrescribe paquetes ya generados",
    )
    return parser.parse_args(argv)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _iso_utc_from_mtime(path: Path) -> str:
    ts = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).replace(microsecond=0)
    return ts.isoformat().replace("+00:00", "Z")


def _target_ends(ticker: str) -> list[str]:
    if ticker == "ITX":
        return [f"{y}-01-31" for y in range(2021, 2027)]
    if ticker == "LOG":
        return [f"{y}-09-30" for y in range(2020, 2026)]
    return [f"{y}-12-31" for y in range(2020, 2026)]


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _cnmv_records_by_ticker() -> dict[str, list[dict[str, Any]]]:
    raw = _load_json(_CACHE / "cnmv-ifa-publications.json")
    result: dict[str, list[dict[str, Any]]] = {}
    for ticker, by_nif in raw.items():
        records = []
        for nif, info in by_nif.items():
            for rec in info.get("consolidated", []):
                item = dict(rec)
                item["nif"] = nif
                item["listingUrl"] = info.get("url")
                item["title"] = info.get("title")
                records.append(item)
        result[ticker] = records
    return result


def _esef_official_publications() -> dict[tuple[str, str], dict[str, Any]]:
    """Publication dates from the official ESEF filing metadata for Ferrovial
    SE (Dutch domicile since 2023; AFM/ESEF register, also mirrored in CNMV).

    CNMV IFA under the Spanish NIF only lists Ferrovial, S.A. FY2020-FY2022.
    For FY2023-FY2025 we record the ESEF register publication (``published``)
    or, when that field is empty, the AFM acceptance timestamp (``date_added``)
    which is conservatively later than the board approval date.
    """
    out: dict[tuple[str, str], dict[str, Any]] = {}
    lei = "72450022R2ZFL41Y6I04"
    for year in (2023, 2024, 2025, 2026):
        fp = _CACHE / f"filings-{year}.json"
        if not fp.exists():
            continue
        raw = json.loads(fp.read_text(encoding="utf-8"))
        entities = {
            item.get("id"): item.get("attributes", {})
            for item in raw.get("included", [])
            if item.get("type") == "entity"
        }
        for filing in raw.get("data", []):
            attrs = filing.get("attributes", {})
            rel = filing.get("relationships", {}).get("entity", {}).get("data", {})
            entity = entities.get(rel.get("id"), {})
            if entity.get("identifier") != lei:
                continue
            if attrs.get("country") != "NL":
                continue
            period_end = str(attrs.get("period_end") or "")[:10]
            published = str(attrs.get("published") or "").strip()
            added = str(attrs.get("date_added") or "").strip()
            chosen = published[:10] if published else added[:10]
            if not period_end or not chosen:
                continue
            out[("FER", period_end)] = {
                "availableAt": chosen,
                "published": published[:10] if published else None,
                "dateAdded": added[:10] if added else None,
                "filingId": filing.get("id"),
                "fxoId": attrs.get("fxo_id"),
                "jsonUrl": "https://filings.xbrl.org" + str(attrs.get("json_url")),
                "source": "afm_esef_nl_official_publication",
                "basis": (
                    "filings.xbrl.org published date"
                    if published
                    else "filings.xbrl.org date_added (AFM ESEF acceptance; published field empty)"
                ),
            }
    return out


_FER_ESEF_PUBLICATIONS: dict[tuple[str, str], dict[str, Any]] | None = None


def _fer_publication(ticker: str, end: str) -> dict[str, Any] | None:
    global _FER_ESEF_PUBLICATIONS
    if ticker != "FER":
        return None
    if _FER_ESEF_PUBLICATIONS is None:
        _FER_ESEF_PUBLICATIONS = _esef_official_publications()
    return _FER_ESEF_PUBLICATIONS.get((ticker, end))


def _find_cnmv_record(
    records: list[dict[str, Any]], end: str
) -> dict[str, Any] | None:
    matches = [
        rec
        for rec in records
        if str(rec.get("fiscalClose") or "")[:10] == end
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        # Prefer the one with non-empty official publication date and registry.
        matches.sort(key=lambda r: (not r.get("publicationDate"), str(r.get("registry"))))
        return matches[0]
    return None


def _resolve_official_publication(
    ticker: str,
    end: str,
    records: list[dict[str, Any]],
) -> tuple[str | None, str | None, dict[str, Any] | None]:
    """Returns ``(publicationDate, availableAtSource, officialRecord)``.

    Missing values are returned as ``None`` so callers fail closed. Ambiguous
    non-ISO labels (e.g. ``05/04/2021``) are rejected later by ISO validation.
    """
    rec = _find_cnmv_record(records, end)
    if rec is not None and rec.get("publicationDate"):
        return (
            str(rec["publicationDate"])[:10],
            "cnmv_ifa_official_publication",
            rec,
        )
    # Ferrovial SE (Dutch domicile since 2023): CNMV IFA under the Spanish
    # NIF ends in FY2022; use official AFM/ESEF publication metadata.
    fer_pub = _fer_publication(ticker, end)
    if fer_pub is not None and fer_pub.get("availableAt"):
        return (
            str(fer_pub["availableAt"])[:10],
            str(fer_pub["source"]),
            fer_pub,
        )
    return None, None, None


def _validate_publication_date(end: str, pub: str) -> str | None:
    """Fail-closed ISO validation: must be a real ISO date strictly > ``end``."""
    try:
        pub_d = date.fromisoformat(pub)
        end_d = date.fromisoformat(end)
    except ValueError:
        return f"cnmv_publication_invalid:{end}:{pub}"
    if pub_d <= end_d:
        return f"cnmv_publication_not_after_close:{end}:{pub}"
    return None


def _clean_html(raw: str) -> str:
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    raw = _TAG_RE.sub(" ", raw)
    raw = unescape(raw).replace("\xa0", " ")
    return re.sub(r"\s+", " ", raw)


def load_report_facts(
    fp: Path, report_end: str
) -> tuple[dict[str, dict[str, set[float]]], list[str]]:
    data = _load_json(fp)
    facts = data.get("facts", {})
    report_end_d = date.fromisoformat(report_end)
    exclusive = False
    for fact in facts.values():
        dims = fact.get("dimensions") or {}
        if len(dims) != 4:
            continue
        if dims.get("concept") == "ifrs-full:Assets":
            period = dims.get("period", "")
            if "/" not in period and period[:10] == (
                report_end_d + timedelta(days=1)
            ).isoformat():
                exclusive = True
                break
    out: dict[str, dict[str, set[float]]] = defaultdict(lambda: defaultdict(set))
    pcache: dict[str, tuple[str, str]] = {}
    share_texts: list[str] = []
    for fact in facts.values():
        dims = fact.get("dimensions") or {}
        if len(dims) != 4:
            continue
        concept = str(dims.get("concept") or "")
        period = str(dims.get("period") or "")
        if not concept or not period:
            continue
        raw_value = fact.get("value")
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            if (
                isinstance(raw_value, str)
                and len(raw_value) >= 40
                and any(
                    token in concept
                    for token in (
                        "ShareCapital",
                        "IssuedCapital",
                        "EarningsPerShare",
                        "Treasury",
                        "ShareBasedPayment",
                        "Equity",
                    )
                )
            ):
                cleaned = _clean_html(raw_value)
                if len(cleaned) > 300_000:
                    cleaned = cleaned[:300_000]
                if re.search(r"accion|share|t[íi]tulo", cleaned, re.I):
                    share_texts.append(cleaned)
            continue
        if period not in pcache:
            if "/" in period:
                _start, end_s = period.split("/", 1)
                end_d = date.fromisoformat(end_s[:10])
                if exclusive:
                    end_d -= timedelta(days=1)
                pcache[period] = ("duration", end_d.isoformat())
            else:
                inst = date.fromisoformat(period[:10])
                if exclusive:
                    inst -= timedelta(days=1)
                pcache[period] = ("instant", inst.isoformat())
        kind, end = pcache[period]
        out[concept][f"{kind}:{end}"].add(value)
    return out, share_texts


def load_sab_inline_facts(fp: Path) -> dict[str, dict[str, set[float]]]:
    raw = _load_json(fp)
    out: dict[str, dict[str, set[float]]] = defaultdict(lambda: defaultdict(set))
    for key, values in raw.items():
        parts = key.split("|")
        if len(parts) != 4:
            continue
        concept, kind, period, _unit = parts
        if kind not in ("instant", "duration"):
            continue
        if not isinstance(values, list):
            continue
        for value in values:
            try:
                v = float(value)
            except (TypeError, ValueError):
                continue
            out[concept][f"{kind}:{period}"].add(v)
    return out


def _get(
    data: dict[str, dict[str, set[float]]],
    concept: str,
    kind: str,
    end: str,
) -> float | None:
    values = data.get(concept, {}).get(f"{kind}:{end}")
    if not values or len(values) != 1:
        return None
    return next(iter(values))


def _find_custom_value(
    data: dict[str, dict[str, set[float]]],
    end: str,
    *,
    kind: str,
    suffixes: tuple[str, ...],
) -> tuple[str, float] | None:
    for concept, periods in sorted(data.items()):
        values = periods.get(f"{kind}:{end}")
        if not values or len(values) != 1:
            continue
        if any(concept.endswith(sfx) or concept.split(":")[-1] == sfx for sfx in suffixes):
            return concept, next(iter(values))
    return None


def _extract_shares_eps(
    data: dict[str, dict[str, set[float]]], end: str, net_income: float | None
) -> tuple[float | None, str | None]:
    eps = _get(data, "ifrs-full:BasicEarningsLossPerShare", "duration", end)
    if eps is None or net_income is None or eps == 0:
        return None, None
    # Con EPS redondeado a 2 decimales, |EPS|>=0.08 acota el error relativo de
    # las acciones medias ponderadas por debajo del ~6%.
    if abs(eps) < 0.08:
        return None, None
    shares = round(abs(net_income / eps))
    if not (1_000_000 <= shares <= 25_000_000_000):
        return None, None
    return float(shares), "derived_net_income_attr_over_basic_eps_weighted_average"


def _to_share_int(token: str) -> int | None:
    digits = re.sub(r"[.,\s]", "", token)
    if not digits.isdigit():
        return None
    value = int(digits)
    return value if 1_000_000 <= value <= 25_000_000_000 else None


def _extract_shares_prose(
    share_texts: list[str], end: str
) -> tuple[float | None, str | None]:
    """Extrae acciones ordinarias emitidas/en circulación de las notas ESEF.

    Determinista y fail-closed: solo acepta importes junto a términos de
    acciones/shares, prioriza frases de capital social y desempata con el año de
    cierre; en frases con varios ejercicios empareja el año objetivo con el
    importe en el mismo orden (p. ej. "2024 and 2023 ... divided into X and Y
    shares").
    """
    if not share_texts:
        return None, None
    text = " || ".join(share_texts)
    target_year = end[:4]
    candidates: list[tuple[int, int, int, str]] = []
    for match in _NUM_RE.finditer(text):
        value = _to_share_int(match.group(1))
        if value is None:
            continue
        before = text[max(0, match.start() - 100) : match.start()].lower()
        after = text[match.end() : match.end() + 100].lower()
        near = before + " " + after
        if not re.search(r"accion|share|t[íi]tulo", near):
            continue
        after_short = after[:35]
        if re.match(r"\s*(?:euros?|€)", after_short) and not re.match(
            r"\s*(?:acciones|shares|t[íi]tulos|ordinarias)", after_short
        ):
            continue
        context = text[max(0, match.start() - 300) : match.end() + 300]
        context_l = context.lower()
        score = 0
        if re.search(
            r"(consta de|compuesto por|compuesta por|representado por|dividido en|"
            r"integrado por|consists? of|composed of|represented by|divided into|"
            r"amounted to)[^.]{0,90}$",
            before[-110:],
        ):
            score += 5
        if re.search(
            r"\s*(?:acciones|shares|t[íi]tulos|ordinarias)\b", after_short
        ):
            score += 4
        if re.search(
            r"acciones ordinarias|ordinary shares|acciones emitidas|issued shares|"
            r"acciones en circulaci[óo]n|outstanding shares|acciones representativas",
            context_l,
        ):
            score += 3
        if target_year in context:
            score += 3
        if re.search(
            r"al cierre|fecha de cierre|as of december 31|at 31|31 january|30 september",
            context_l,
        ):
            score += 1
        if re.search(r"acciones propias|autocartera|treasury|own shares", context_l):
            score -= 4
        if re.search(
            r"potencial|dilu|dilut|convertible|opci|options|warrants|incentive|plan de",
            context_l,
        ):
            score -= 4
        if re.search(r"valor nominal|nominal value", before[-80:]) and not re.search(
            r"acciones|shares", after_short
        ):
            score -= 2

        # Emparejamiento ordenado año -> importe en frases con varios ejercicios.
        sentence_start = max(
            text.rfind(".", 0, match.start()), text.rfind("||", 0, match.start())
        )
        sentence_end = min(
            len(text),
            min(
                (pos for pos in (text.find(".", match.end()), text.find("||", match.end())) if pos != -1),
                default=len(text),
            ),
        )
        sentence = text[max(0, sentence_start + 1) : sentence_end]
        years_in_order = list(dict.fromkeys(re.findall(r"20[12]\d", sentence)))
        if target_year in years_in_order and len(years_in_order) >= 2:
            numbers_in_order = []
            for num_match in _NUM_RE.finditer(sentence):
                num_value = _to_share_int(num_match.group(1))
                if num_value is None:
                    continue
                num_after = sentence[num_match.end() : num_match.end() + 40].lower()
                num_before = sentence[max(0, num_match.start() - 40) : num_match.start()].lower()
                if re.search(r"accion|share|t[íi]tulo", num_before + num_after):
                    numbers_in_order.append(num_value)
            if len(numbers_in_order) == len(years_in_order):
                expected = numbers_in_order[years_in_order.index(target_year)]
                if expected == value:
                    score += 10
                else:
                    score -= 5
        candidates.append((score, match.start(), value, context))

    if not candidates:
        return None, None
    candidates.sort(key=lambda item: (-item[0], item[1]))
    best_score, _pos, best_value, best_context = candidates[0]
    if best_score <= 0:
        return None, None
    snippet = re.sub(r"\s+", " ", best_context)[:240]
    return float(best_value), f"esef_notes_share_count (score={best_score}): {snippet}"


def _extract_revenue(
    ticker: str, data: dict[str, dict[str, set[float]]], end: str
) -> tuple[float | None, str | None]:
    if ticker == "MAP":
        value = _get(data, "ifrs-full:IncomeArisingFromInsuranceContracts", "duration", end)
        if value is not None:
            return value, "ifrs-full:IncomeArisingFromInsuranceContracts"
        custom = _find_custom_value(
            data,
            end,
            kind="duration",
            suffixes=("IncomeArisingFromInsuranceContracts",),
        )
        if custom is not None:
            return custom[1], custom[0]
        return None, None
    if ticker in _FINANCIALS:
        value = _get(data, "ifrs-full:GrossProfit", "duration", end)
        if value is not None:
            return value, "ifrs-full:GrossProfit"
        custom = _find_custom_value(
            data,
            end,
            kind="duration",
            suffixes=("MargenBruto", "MarginBruto", "GrossProfit", "IngresosTotales"),
        )
        if custom is not None:
            return custom[1], custom[0]
        return None, None
    if ticker == "REP":
        concepts = (
            "ifrs-full:RevenueFromSaleOfGoods",
            "ifrs-full:RevenueFromRenderingOfServices",
            "ifrs-full:RevenueFromInterest",
            "ifrs-full:RevenueFromConstructionContracts",
            "ifrs-full:RevenueFromRoyalties",
            "ifrs-full:RevenueFromDividends",
        )
        present: list[tuple[str, float | None]] = [
            (c, _get(data, c, "duration", end))
            for c in concepts
        ]
        parts: list[tuple[str, float]] = [
            (c, v) for c, v in present if v is not None
        ]
        if parts:
            return sum(v for _, v in parts), "sum(" + "+".join(c for c, _ in parts) + ")"
        return None, None
    if ticker == "COL":
        value = _get(data, "ifrs-full:Revenue", "duration", end)
        if value is not None:
            return value, "ifrs-full:Revenue"
        col_concepts = ("ifrs-full:RentalIncome", "ifrs-full:RevenueFromSaleOfGoods")
        col_present: list[tuple[str, float | None]] = [
            (c, _get(data, c, "duration", end)) for c in col_concepts
        ]
        col_parts: list[tuple[str, float]] = [
            (c, v) for c, v in col_present if v is not None
        ]
        if col_parts:
            return (
                sum(v for _, v in col_parts),
                "sum(" + "+".join(c for c, _ in col_parts) + ")",
            )
        return None, None
    if ticker == "CLNX":
        for concept in (
            "ifrs-full:Revenue",
            "ifrs-full:RevenueAndOperatingIncome",
            "ifrs-full:RevenueFromRenderingOfServices",
            "ifrs-full:GrossProfit",
        ):
            value = _get(data, concept, "duration", end)
            if value is not None:
                return value, concept
        return None, None
    for concept in (
        "ifrs-full:Revenue",
        "ifrs-full:RevenueAndOperatingIncome",
        "ifrs-full:GrossProfit",
    ):
        value = _get(data, concept, "duration", end)
        if value is not None:
            return value, concept
    return None, None


def _extract_capex(
    ticker: str, data: dict[str, dict[str, set[float]]], end: str
) -> tuple[float | None, str | None]:
    ppe = _get(
        data,
        "ifrs-full:PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
        "duration",
        end,
    )
    intang = _get(
        data,
        "ifrs-full:PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities",
        "duration",
        end,
    )
    if ppe is not None or intang is not None:
        total = abs(ppe or 0.0) + abs(intang or 0.0)
        if total > 0:
            formula = (
                "-abs(PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"
                "+PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities)"
            )
            return -total, formula
    combined = _get(
        data,
        "ifrs-full:PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwillInvestmentPropertyAndOtherNoncurrentAssets",
        "duration",
        end,
    )
    if combined is not None and combined != 0:
        return -abs(combined), "-abs(" + "ifrs-full:PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwillInvestmentPropertyAndOtherNoncurrentAssets" + ")"
    if ticker == "ENG":
        for concept in (
            "ena:PurchaseOfPropertyPlantAndEquipmentAndPurchaseOfInvestmentProperty",
        ):
            value = _get(data, concept, "duration", end)
            if value is not None and value != 0:
                return -abs(value), "-abs(" + concept + ")"
    if ticker == "SCYR":
        # Sacyr tags its cash-flow investing outflows (PP&E, intangibles,
        # concession projects and real estate) with a company extension.
        for concept in (
            "sacyr:InmovilizadoInversionMaterialIntangibleProyectoConcesionalEInversionesInmobiliarias",
            "sacyr:PagosPorInversiones",
        ):
            value = _get(data, concept, "duration", end)
            if value is not None and value != 0:
                return -abs(value), "-abs(" + concept + ")"
    if ticker == "TEF":
        # Telefonica presents a single audited cash-flow line "Net investments
        # in property, plant and equipment and intangible assets" (net of
        # disposals) tagged with company extensions (English/Spanish labels).
        for concept in (
            "tef:PaymentsOnInvestmentsProceedsFromTheSaleInPropertyPlantAndEquipmentAndIntangibleAssetsNet",
            "tef:ProductoDeCompraPropiedadPlantaYEquipoYActivosIntangiblesClasificadosComoActividadesDeInversion",
        ):
            value = _get(data, concept, "duration", end)
            if value is not None and value != 0:
                return -abs(value), "-abs(net_investments_net_of_disposals:" + concept + ")"
    if ticker == "FER":
        for concept in (
            "ferr:InvestmentsInPropertyPlantAndEquipmentAndIntangibleAssets",
            "fer:InvestmentsInPropertyPlantAndEquipmentAndIntangibleAssets",
        ):
            value = _get(data, concept, "duration", end)
            if value is not None and value != 0:
                return -abs(value), "-abs(" + concept + ")"
    custom = _find_custom_value(
        data,
        end,
        kind="duration",
        suffixes=(
            "InvestmentsInPropertyPlantAndEquipmentAndIntangibleAssets",
            "PurchaseOfPropertyPlantAndEquipmentAndPurchaseOfInvestmentProperty",
            "PurchaseOfPropertyPlantAndEquipment",
            "PurchaseOfIntangibleAssets",
        ),
    )
    if custom is not None and custom[1] != 0:
        return -abs(custom[1]), "-abs(" + custom[0] + ")"
    return None, None


def _extract_year(
    ticker: str,
    end: str,
    data: dict[str, dict[str, set[float]]],
    *,
    report_period: str,
    source_kind: str,
    share_texts: list[str] | None = None,
) -> dict[str, Any]:
    total_assets = _get(data, "ifrs-full:Assets", "instant", end)
    equity_attr = _get(
        data, "ifrs-full:EquityAttributableToOwnersOfParent", "instant", end
    )
    equity_all = _get(data, "ifrs-full:Equity", "instant", end)
    minority = _get(data, "ifrs-full:NoncontrollingInterests", "instant", end)
    equity = equity_attr
    equity_concept = "ifrs-full:EquityAttributableToOwnersOfParent"
    if equity is None and equity_all is not None and minority is not None:
        equity = equity_all - minority
        equity_concept = "ifrs-full:Equity-ifrs-full:NoncontrollingInterests"
    elif equity is None and equity_all is not None:
        equity = equity_all
        equity_concept = "ifrs-full:Equity"
    net_income_attr = _get(
        data, "ifrs-full:ProfitLossAttributableToOwnersOfParent", "duration", end
    )
    net_income_all = _get(data, "ifrs-full:ProfitLoss", "duration", end)
    net_income = net_income_attr if net_income_attr is not None else net_income_all
    net_income_concept = (
        "ifrs-full:ProfitLossAttributableToOwnersOfParent"
        if net_income_attr is not None
        else "ifrs-full:ProfitLoss"
    )
    revenue, revenue_formula = _extract_revenue(ticker, data, end)
    operating_income = None
    if ticker not in _FINANCIALS:
        operating_income = _get(
            data, "ifrs-full:ProfitLossFromOperatingActivities", "duration", end
        )
    cfo = _get(
        data, "ifrs-full:CashFlowsFromUsedInOperatingActivities", "duration", end
    )
    if cfo is None:
        cfo = _get(data, "ifrs-full:CashFlowsFromUsedInOperations", "duration", end)
    if cfo is None:
        custom_cfo = _find_custom_value(
            data,
            end,
            kind="duration",
            suffixes=("FlujoDeCajaActividadAseguradora", "CashFlowsFromUsedInOperations"),
        )
        if custom_cfo is not None:
            cfo = custom_cfo[1]
    capex, capex_formula = _extract_capex(ticker, data, end)
    shares_prose, shares_prose_formula = _extract_shares_prose(
        share_texts or [], end
    )
    shares_eps, shares_eps_formula = _extract_shares_eps(data, end, net_income)
    shares: float | None
    shares_formula: str | None
    if shares_prose is not None and shares_eps is not None:
        if abs(shares_prose - shares_eps) / shares_eps <= 0.25:
            shares, shares_formula = shares_prose, shares_prose_formula
        else:
            shares, shares_formula = shares_eps, shares_eps_formula
    elif shares_prose is not None:
        shares, shares_formula = shares_prose, shares_prose_formula
    else:
        shares, shares_formula = shares_eps, shares_eps_formula

    missing = []
    if total_assets is None:
        missing.append("totalAssets")
    if equity is None:
        missing.append("totalStockholderEquity")
    if revenue is None:
        missing.append("totalRevenue")
    if net_income is None:
        missing.append("netIncome")
    if cfo is None:
        missing.append("totalCashFromOperatingActivities")
    if capex is None:
        missing.append("capitalExpenditures")
    if ticker not in _FINANCIALS and operating_income is None:
        missing.append("operatingIncome")
    return {
        "ticker": ticker,
        "endDate": end,
        "reportPeriod": report_period,
        "sourceKind": source_kind,
        "totalAssets": total_assets,
        "totalStockholderEquity": equity,
        "equityFormula": equity_concept,
        "totalRevenue": revenue,
        "revenueFormula": revenue_formula,
        "netIncome": net_income,
        "netIncomeFormula": net_income_concept,
        "operatingIncome": operating_income,
        "totalCashFromOperatingActivities": cfo,
        "capitalExpenditures": capex,
        "capexFormula": capex_formula,
        "ordinarySharesNumber": shares,
        "sharesFormula": shares_formula,
        "missingCoreFields": missing,
    }


def _extract_special_year(ticker: str, special: dict[str, Any]) -> dict[str, Any]:
    data: dict[str, dict[str, set[float]]] = defaultdict(lambda: defaultdict(set))
    end = special["endDate"]
    if ticker == "SAB":
        inline = load_sab_inline_facts(_CACHE / special["sourceArtifact"])
        for concept, periods in inline.items():
            for key, values in periods.items():
                data[concept][key] = values
        total_assets = _get(data, "ifrs-full:Assets", "instant", end)
        equity = _get(
            data, "ifrs-full:EquityAttributableToOwnersOfParent", "instant", end
        )
        revenue = _get(data, "sab:MargenBruto", "duration", end)
        net_income = _get(
            data, "ifrs-full:ProfitLossAttributableToOwnersOfParent", "duration", end
        )
        operating_income = None
        cfo = _get(
            data, "ifrs-full:CashFlowsFromUsedInOperatingActivities", "duration", end
        )
        ppe = _get(
            data,
            "ifrs-full:PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
            "duration",
            end,
        )
        intang = _get(
            data,
            "ifrs-full:PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities",
            "duration",
            end,
        )
        capex = (
            -(abs(ppe or 0.0) + abs(intang or 0.0))
            if ppe is not None or intang is not None
            else None
        )
        shares, shares_formula = _extract_shares_eps(data, end, net_income)
        missing_fields = []
        for field, value in (
            ("totalAssets", total_assets),
            ("totalStockholderEquity", equity),
            ("totalRevenue", revenue),
            ("netIncome", net_income),
            ("totalCashFromOperatingActivities", cfo),
            ("capitalExpenditures", capex),
        ):
            if value is None:
                missing_fields.append(field)
        return {
            "ticker": ticker,
            "endDate": end,
            "reportPeriod": end,
            "sourceKind": "inline_xbrl_fy2020",
            "totalAssets": total_assets,
            "totalStockholderEquity": equity,
            "equityFormula": "ifrs-full:EquityAttributableToOwnersOfParent",
            "totalRevenue": revenue,
            "revenueFormula": "sab:MargenBruto",
            "netIncome": net_income,
            "netIncomeFormula": "ifrs-full:ProfitLossAttributableToOwnersOfParent",
            "operatingIncome": operating_income,
            "totalCashFromOperatingActivities": cfo,
            "capitalExpenditures": capex,
            "capexFormula": "-(PurchaseOfPropertyPlantAndEquipment+PurchaseOfIntangibleAssets)",
            "ordinarySharesNumber": shares,
            "sharesFormula": shares_formula,
            "missingCoreFields": missing_fields,
        }
    return {
        "ticker": ticker,
        "endDate": end,
        "reportPeriod": end,
        "sourceKind": "cnmv_audita_pdf_fy2020_extract",
        "totalAssets": special["totalAssets"],
        "totalStockholderEquity": special["totalStockholderEquity"],
        "equityFormula": "Balance consolidado: patrimonio atribuible a la dominante",
        "totalRevenue": special["totalRevenue"],
        "revenueFormula": special["formulas"]["totalRevenue"],
        "netIncome": special["netIncome"],
        "netIncomeFormula": "Cuenta de resultados: resultado atribuible a la dominante",
        "operatingIncome": special["operatingIncome"],
        "totalCashFromOperatingActivities": special["totalCashFromOperatingActivities"],
        "capitalExpenditures": special["capitalExpenditures"],
        "capexFormula": special["formulas"]["capitalExpenditures"],
        "ordinarySharesNumber": None,
        "sharesFormula": None,
        "missingCoreFields": [],
    }


def _share_prose_candidate(
    report_facts: dict[str, Any], target_year: int
) -> tuple[float | None, str | None]:
    """Best-effort deterministic candidate from notes prose for low-EPS years."""
    return None, None


def _build_years_for_ticker(
    ticker: str,
    *,
    esef_dir: Path,
    esef_map: dict[str, Any],
    cnmv_records: dict[str, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    target_ends = _target_ends(ticker)
    entry = esef_map.get(ticker, {})
    reports = entry.get("reports", {})
    extract: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    gaps: list[str] = []
    records = cnmv_records.get(ticker, [])

    available_reports = {}
    for period, rep in reports.items():
        fp = esef_dir / f"{ticker}-{period}.json"
        if not fp.exists() or fp.stat().st_size < 1000:
            gaps.append(f"esef_missing_cache:{period}")
            continue
        available_reports[period] = (rep, fp)

    # Load each needed report once and extract all wanted comparative/current ends.
    loaded: dict[str, tuple[dict[str, Any], list[str]]] = {}
    for end in target_ends:
        if ticker in _SPECIAL_FY2020 and _SPECIAL_FY2020[ticker]["endDate"] == end:
            year = _extract_special_year(ticker, _SPECIAL_FY2020[ticker])
            extract.append(year)
            art = _CACHE / _SPECIAL_FY2020[ticker]["sourceArtifact"]
            if art.exists():
                sources.append(
                    {
                        "ticker": ticker,
                        "targetEnd": end,
                        "kind": year["sourceKind"],
                        "cachedPath": str(art.relative_to(_REPO_ROOT)).replace("\\", "/"),
                        "bytes": art.stat().st_size,
                        "sha256": _sha256_file(art),
                        "retrievedAt": _iso_utc_from_mtime(art),
                        "pages": _SPECIAL_FY2020[ticker]["pages"],
                    }
                )
            continue
        ordered_candidates = sorted(
            (p for p in available_reports if p >= end),
            key=lambda p: (p != end, p),
        )
        if not ordered_candidates:
            gaps.append(f"esef_report_not_found:{end}")
            continue
        accepted_year: dict[str, Any] | None = None
        accepted_source: dict[str, Any] | None = None
        last_missing: list[str] = []
        for report_period in ordered_candidates:
            rep, fp = available_reports[report_period]
            if report_period not in loaded:
                try:
                    loaded[report_period] = load_report_facts(fp, report_period)
                except Exception as exc:  # noqa: BLE001
                    gaps.append(f"esef_parse_error:{report_period}:{exc}")
                    continue
            data, share_texts = loaded[report_period]
            year = _extract_year(
                ticker,
                end,
                data,
                report_period=report_period,
                source_kind="esef_xbrl_json",
                share_texts=share_texts,
            )
            if year["missingCoreFields"]:
                last_missing = list(year["missingCoreFields"])
                continue
            if end != report_period:
                year["comparativeFromReport"] = report_period
            accepted_year = year
            accepted_source = {
                "ticker": ticker,
                "targetEnd": end,
                "reportPeriod": report_period,
                "kind": "esef_xbrl_json",
                "lei": rep.get("lei"),
                "entityName": rep.get("entityName"),
                "jsonUrl": "https://filings.xbrl.org" + str(rep.get("jsonUrl")),
                "dateAddedFilingsXbrlOrg": rep.get("dateAdded"),
                "cachedPath": str(fp.relative_to(_REPO_ROOT)).replace("\\", "/"),
                "bytes": fp.stat().st_size,
                "sha256": _sha256_file(fp),
                "retrievedAt": _iso_utc_from_mtime(fp),
            }
            break
        if accepted_year is None:
            gaps.append(
                f"core_fields_missing:{end}:" + ",".join(last_missing or ["sin_informe_valido"])
            )
            continue
        extract.append(accepted_year)
        if accepted_source is not None:
            sources.append(accepted_source)

    # Deduplicate sources (a comparative and current may share report file).
    dedup_sources: dict[tuple[str, str], dict[str, Any]] = {}
    for src in sources:
        key = (str(src.get("cachedPath")), str(src.get("targetEnd", "")))
        dedup_sources[key] = src
    sources = list(dedup_sources.values())

    # Attach official CNMV publication date; fail-closed if absent/invalid.
    final_years: list[dict[str, Any]] = []
    for year in extract:
        end = year["endDate"]
        pub, availability_source, official_rec = _resolve_official_publication(
            ticker, end, records
        )
        if pub is None or availability_source is None or official_rec is None:
            gaps.append(f"cnmv_publication_missing:{end}")
            continue
        invalid_reason = _validate_publication_date(end, pub)
        if invalid_reason:
            gaps.append(invalid_reason)
            continue
        if year.get("missingCoreFields"):
            gaps.append(
                f"core_fields_missing:{end}:" + ",".join(year["missingCoreFields"])
            )
            continue
        year["availableAt"] = pub
        year["availableAtSource"] = availability_source
        if availability_source != "cnmv_ifa_official_publication":
            year["cnmv"] = {
                "registry": str(official_rec.get("fxoId") or ""),
                "fiscalClose": end,
                "publicationDate": pub,
                "auditor": None,
                "opinion": None,
                "isConsolidated": True,
                "nif": "72450022R2ZFL41Y6I04",
                "listingUrl": official_rec.get("jsonUrl"),
                "publicationSource": availability_source,
                "publicationBasis": official_rec.get("basis"),
                "published": official_rec.get("published"),
                "dateAdded": official_rec.get("dateAdded"),
                "filingId": official_rec.get("filingId"),
            }
        else:
            year["cnmv"] = {
                "registry": official_rec.get("registry"),
                "fiscalClose": official_rec.get("fiscalClose"),
                "publicationDate": pub,
                "auditor": official_rec.get("auditor"),
                "opinion": official_rec.get("opinion"),
                "isConsolidated": official_rec.get("isConsolidated"),
                "nif": official_rec.get("nif"),
                "listingUrl": official_rec.get("listingUrl"),
            }
        final_years.append(year)

    # Shares: fill low-EPS/PDF years from nearest resolved audited year (same
    # company), recording the derivation honestly; never fabricate a period.
    resolved = [
        y for y in final_years if y.get("ordinarySharesNumber") is not None
    ]
    if resolved:
        def _end_d(y: dict[str, Any]) -> date:
            return date.fromisoformat(y["endDate"])

        for year in final_years:
            if year.get("ordinarySharesNumber") is not None:
                continue
            nearest = min(resolved, key=lambda r: abs((_end_d(r) - _end_d(year)).days))
            year["ordinarySharesNumber"] = nearest["ordinarySharesNumber"]
            year["sharesFormula"] = (
                "carry_nearest_audited_weighted_average_shares:"
                f"{nearest['endDate']}"
            )
            year["sharesCarriedFrom"] = nearest["endDate"]
    return final_years, sources, gaps


def _row_common(year: dict[str, Any]) -> dict[str, Any]:
    return {
        "endDate": year["endDate"],
        "availableAt": year["availableAt"],
        "availableAtSource": year.get(
            "availableAtSource", "cnmv_ifa_official_publication"
        ),
    }


def _build_payload(
    ticker: str,
    instrument_id: str,
    years: list[dict[str, Any]],
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    balance = []
    income = []
    cashflow = []
    for year in sorted(years, key=lambda y: y["endDate"]):
        bal: dict[str, Any] = {
            **_row_common(year),
            "totalAssets": year["totalAssets"],
            "totalStockholderEquity": year["totalStockholderEquity"],
        }
        if year.get("ordinarySharesNumber") is not None:
            bal["ordinarySharesNumber"] = year["ordinarySharesNumber"]
        inc: dict[str, Any] = {
            **_row_common(year),
            "totalRevenue": year["totalRevenue"],
            "netIncome": year["netIncome"],
        }
        if year.get("operatingIncome") is not None:
            inc["operatingIncome"] = year["operatingIncome"]
        cf: dict[str, Any] = {
            **_row_common(year),
            "totalCashFromOperatingActivities": year[
                "totalCashFromOperatingActivities"
            ],
            "capitalExpenditures": year["capitalExpenditures"],
        }
        balance.append(bal)
        income.append(inc)
        cashflow.append(cf)

    retrieved = max((s["retrievedAt"] for s in sources), default="")
    if not retrieved:
        retrieved = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    registries = [
        str(y["cnmv"]["registry"])
        for y in sorted(years, key=lambda y: y["endDate"])
        if y.get("cnmv", {}).get("registry")
    ]
    entity_names = sorted({str(s.get("entityName")) for s in sources if s.get("entityName")})
    entity_label = entity_names[0] if entity_names else ticker
    availability_sources = sorted(
        {y.get("availableAtSource", "cnmv_ifa_official_publication") for y in years}
    )
    source_reference = (
        f"ESEF XBRL-JSON filings.xbrl.org ({entity_label}) + registros oficiales "
        f"{', '.join(registries)} - Cuentas Anuales Consolidadas auditadas "
        f"{ticker} {min(y['endDate'] for y in years)}..{max(y['endDate'] for y in years)} "
        f"(availableAt = fecha oficial de publicacion; fuentes: {', '.join(availability_sources)})"
    )
    pack = {
        "schemaVersion": "fa_statement_pack_v2",
        "capturedAt": retrieved,
        "sector": None,
        "balanceSheetHistory": balance,
        "incomeStatementHistory": income,
        "cashflowStatementHistory": cashflow,
    }
    return {
        "instrumentId": instrument_id,
        "source": "cnmv_ifa_esef_audited_accounts",
        "sourceReference": source_reference,
        "sourceVersion": "ESEF-XBRL-JSON+CNMV-IFA-official-publications-2026-12-21",
        "retrievedAt": retrieved,
        "pack": pack,
    }


def _extract_text_for_year(year: dict[str, Any]) -> str:
    lines = [
        f"Ejercicio {year['endDate']} (informe {year['reportPeriod']}, fuente {year['sourceKind']})",
        f"availableAt ({year.get('availableAtSource', 'cnmv_ifa_official_publication')}): {year['availableAt']}",
        f"registro CNMV: {year.get('cnmv')}",
        "",
    ]
    for key in (
        "totalAssets",
        "totalStockholderEquity",
        "ordinarySharesNumber",
        "totalRevenue",
        "netIncome",
        "operatingIncome",
        "totalCashFromOperatingActivities",
        "capitalExpenditures",
    ):
        value = year.get(key)
        lines.append(f"{key} [{_FIELD_LABELS.get(key, key)}] = {value}")
        formula = (
            year.get("revenueFormula")
            if key == "totalRevenue"
            else year.get("capexFormula")
            if key == "capitalExpenditures"
            else year.get("sharesFormula")
            if key == "ordinarySharesNumber"
            else year.get("equityFormula")
            if key == "totalStockholderEquity"
            else year.get("netIncomeFormula")
        )
        if formula:
            lines.append(f"  formula/concepto: {formula}")
    if year.get("comparativeFromReport"):
        lines.append(
            f"  nota: cifra comparativa extraida del informe oficial {year['comparativeFromReport']}"
        )
    return "\n".join(lines) + "\n"


def _generate_ticker(
    ticker: str,
    *,
    esef_dir: Path,
    out_dir: Path,
    esef_map: dict[str, Any],
    cnmv_records: dict[str, list[dict[str, Any]]],
    instrument_ids: dict[str, str],
) -> dict[str, Any]:
    years, sources, gaps = _build_years_for_ticker(
        ticker,
        esef_dir=esef_dir,
        esef_map=esef_map,
        cnmv_records=cnmv_records,
    )
    ticker_dir = out_dir / ticker
    ticker_dir.mkdir(parents=True, exist_ok=True)
    if gaps or len(years) != 6:
        return {"ticker": ticker, "ok": False, "gaps": gaps, "years": len(years)}
    payload = _build_payload(ticker, instrument_ids[ticker], years, sources)
    lower = ticker.lower()
    payload_path = ticker_dir / f"fa-{lower}-pit-import.json"
    payload_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    availability_sources = sorted(
        {y.get("availableAtSource", "cnmv_ifa_official_publication") for y in years}
    )
    values = {
        "schemaVersion": "dia-d-fa-pit-values-v1",
        "ticker": ticker,
        "instrumentId": instrument_ids[ticker],
        "generatedAt": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "source": payload["source"],
        "sourceReference": payload["sourceReference"],
        "sourceVersion": payload["sourceVersion"],
        "retrievedAt": payload["retrievedAt"],
        "availableAtSource": (
            availability_sources[0]
            if len(availability_sources) == 1
            else "mixed_official_publication_sources"
        ),
        "availableAtSources": availability_sources,
        "rows": sorted(years, key=lambda y: y["endDate"]),
        "sharesDefinition": (
            "ordinarySharesNumber derivado como |resultado atribuible / beneficio basico por accion| "
            "(acciones medias ponderadas auditadas) cuando |EPS|>=0.08; en ejercicios de EPS minimo "
            "se arrastra el valor auditado resuelto mas cercano de la misma compania, indicado en sharesFormula."
        ),
    }
    values_path = ticker_dir / f"valores-extraidos-{lower}-fa-pit.json"
    values_path.write_text(
        json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    obt_log = {
        "schemaVersion": "dia-d-fa-pit-acquisition-v1",
        "ticker": ticker,
        "instrumentId": instrument_ids[ticker],
        "generatedAt": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "sources": sorted(sources, key=lambda s: (s["targetEnd"], s.get("cachedPath", ""))),
        "cnmvRecords": [y["cnmv"] for y in sorted(years, key=lambda y: y["endDate"])],
        "cachedArtifactsNote": (
            "Los JSON ESEF y PDFs/artefactos CNMV residen solo en data/pit-cache/ "
            "(ignorado por git); el repo conserva manifiestos, hashes y extractos."
        ),
    }
    (ticker_dir / "obtencion-log.json").write_text(
        json.dumps(obt_log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    extracts = "\n".join(
        _extract_text_for_year(y) for y in sorted(years, key=lambda y: y["endDate"])
    )
    (ticker_dir / f"extracto-fa-{lower}.txt").write_text(extracts, encoding="utf-8")
    return {
        "ticker": ticker,
        "ok": True,
        "years": len(years),
        "payloadPath": str(payload_path.relative_to(_REPO_ROOT)).replace("\\", "/"),
        "payloadSha256": _sha256_file(payload_path),
        "valuesPath": str(values_path.relative_to(_REPO_ROOT)).replace("\\", "/"),
        "availableAt": [y["availableAt"] for y in sorted(years, key=lambda y: y["endDate"])],
    }


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    tickers = _BME_ESTUDIO
    if args.tickers.strip():
        tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
        unknown = [t for t in tickers if t not in _BME_ESTUDIO]
        if unknown:
            raise SystemExit(f"tickers fuera de los 33 BME de ESTUDIO: {unknown}")
    esef_map = _load_json(_CACHE / "esef-final-map-with-map2022.json")
    cnmv_records = _cnmv_records_by_ticker()
    instrument_ids: dict[str, str] = {}
    for ticker in _BME_ESTUDIO:
        sector_path = _SECTOR_EVIDENCE / f"{ticker}.json"
        if sector_path.exists():
            instrument_ids[ticker] = str(_load_json(sector_path).get("instrumentId") or "")
    missing_ids = [t for t in tickers if not instrument_ids.get(t)]
    if missing_ids:
        raise SystemExit(f"instrumentId no resuelto para: {missing_ids}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for ticker in tickers:
        if args.keep_existing:
            existing = args.out_dir / ticker / f"fa-{ticker.lower()}-pit-import.json"
            if existing.exists():
                results.append({"ticker": ticker, "ok": True, "skippedExisting": True})
                continue
        result = _generate_ticker(
            ticker,
            esef_dir=args.esef_dir,
            out_dir=args.out_dir,
            esef_map=esef_map,
            cnmv_records=cnmv_records,
            instrument_ids=instrument_ids,
        )
        results.append(result)
        status = "OK" if result["ok"] else "GAP"
        print(f"{status} {ticker} years={result.get('years')} gaps={result.get('gaps', [])}", flush=True)

    manifest = {
        "schemaVersion": "dia-d-fa-estudio-bme-batch-manifest-v1",
        "generatedAt": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "universe": "estudio-bme-33",
        "tickers": tickers,
        "okCount": sum(1 for r in results if r.get("ok")),
        "gapCount": sum(1 for r in results if not r.get("ok")),
        "results": results,
    }
    manifest_path = args.out_dir / "manifiesto-lote-fa-estudio-bme-2026-12-21.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"manifest: {manifest_path}")
    return 0 if manifest["gapCount"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
