"""Mapa verificable ticker ↔ entidad/sector CNMV IFC (Primer semestre 2021).

Los 33 valores BME de la lista ESTUDIO que no tenían observación sectorial PIT
se mapean de forma explícita contra la tabla «Relación de entidades incluidas»
del informe CNMV IFC 1S2021 (páginas 9-11). El mapa es la única fuente de la
clasificación sectorial de este lote: ningún ticker desconocido se resuelve por
aproximación y ningún sector se deriva del catálogo actual.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

__all__ = [
    "CNMV_IFC_AS_OF",
    "CNMV_IFC_PDF_FILENAME",
    "CNMV_IFC_PDF_SHA256",
    "CNMV_IFC_SOURCE_URL",
    "CNMV_IFC_SOURCE_VERSION",
    "EXPECTED_ESTUDIO_BME_COUNT",
    "IFC_SECTOR_BY_BLOCK",
    "IFC_SECTOR_TAXONOMY",
    "IfcEntityMapping",
    "UnknownIfcTickerError",
    "all_ifc_mappings",
    "build_ifc_observation_payload",
    "build_ifc_source_reference",
    "build_ifc_value_manifest",
    "resolve_ifc_mapping",
    "validate_ifc_mappings",
    "validate_mapping_against_pages",
]

CNMV_IFC_SOURCE_URL = (
    "https://www.cnmv.es/DocPortal/Estadisticas/Cotizadas/IFC_1Semestre2021.pdf"
)
CNMV_IFC_SOURCE_VERSION = "CNMV-IFC-Primer-Semestre-2021"
CNMV_IFC_AS_OF = "2021-11-11"
CNMV_IFC_PDF_FILENAME = "CNMV_IFC_1Semestre2021.pdf"
CNMV_IFC_PDF_SHA256 = (
    "2e945e435ac9a22c631e5718801f3927184b82e3d34cb31cf50a24001ecc58df"
)
EXPECTED_ESTUDIO_BME_COUNT = 33

# Taxonomía de bloques de la tabla «Relación de entidades incluidas» (IFC 1S2021).
IFC_SECTOR_BY_BLOCK: Mapping[str, str] = {
    "ENERGIA": "Energía",
    "INDUSTRIA": "Industria",
    "CONSTRUCCIÓN E INMOBILIARIO": "Construcción e inmobiliario",
    "COMERCIO Y SERVICIOS": "Comercio y servicios",
    "ENTIDADES FINANCIERAS": "Entidades Financieras",
    "SEGUROS": "Seguros",
}
IFC_SECTOR_TAXONOMY: frozenset[str] = frozenset(IFC_SECTOR_BY_BLOCK.values())


class UnknownIfcTickerError(ValueError):
    """El ticker no forma parte del mapa CNMV IFC verificado."""


@dataclass(frozen=True, slots=True)
class IfcEntityMapping:
    symbol: str
    cnmv_entity_name: str
    page: int
    block: str
    sector: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "cnmvEntityName": self.cnmv_entity_name,
            "page": self.page,
            "block": self.block,
            "sector": self.sector,
            "taxonomyVersion": CNMV_IFC_SOURCE_VERSION,
        }


_ENTRIES: tuple[IfcEntityMapping, ...] = (
    # Página 9 — ENERGIA
    IfcEntityMapping("ENG", "ENAGAS", 9, "ENERGIA", "Energía"),
    IfcEntityMapping("ELE", "ENDESA", 9, "ENERGIA", "Energía"),
    IfcEntityMapping("IBE", "IBERDROLA", 9, "ENERGIA", "Energía"),
    IfcEntityMapping("NTGY", "NATURGY", 9, "ENERGIA", "Energía"),
    IfcEntityMapping("RED", "RED ELECTRICA", 9, "ENERGIA", "Energía"),
    IfcEntityMapping("REP", "REPSOL", 9, "ENERGIA", "Energía"),
    # Página 9 — INDUSTRIA
    IfcEntityMapping("ACX", "ACERINOX", 9, "INDUSTRIA", "Industria"),
    IfcEntityMapping("ALM", "ALMIRALL", 9, "INDUSTRIA", "Industria"),
    IfcEntityMapping("GRF", "GRIFOLS", 9, "INDUSTRIA", "Industria"),
    IfcEntityMapping("ITX", "INDITEX", 9, "INDUSTRIA", "Industria"),
    IfcEntityMapping("PHM", "PHARMA MAR", 9, "INDUSTRIA", "Industria"),
    IfcEntityMapping("VIS", "VISCOFAN", 9, "INDUSTRIA", "Industria"),
    IfcEntityMapping("CAF", "CAF", 9, "INDUSTRIA", "Industria"),
    IfcEntityMapping("ROVI", "LABORATORIOS ROVI", 9, "INDUSTRIA", "Industria"),
    # Página 10 — CONSTRUCCIÓN E INMOBILIARIO
    IfcEntityMapping("ANA", "ACCIONA", 10, "CONSTRUCCIÓN E INMOBILIARIO", "Construcción e inmobiliario"),
    IfcEntityMapping("FER", "FERROVIAL", 10, "CONSTRUCCIÓN E INMOBILIARIO", "Construcción e inmobiliario"),
    IfcEntityMapping("COL", "INMOBILIARIA COLONIAL", 10, "CONSTRUCCIÓN E INMOBILIARIO", "Construcción e inmobiliario"),
    IfcEntityMapping("SCYR", "SACYR", 10, "CONSTRUCCIÓN E INMOBILIARIO", "Construcción e inmobiliario"),
    # Página 10 — COMERCIO Y SERVICIOS
    IfcEntityMapping("AENA", "AENA", 10, "COMERCIO Y SERVICIOS", "Comercio y servicios"),
    IfcEntityMapping("AMS", "AMADEUS IT", 10, "COMERCIO Y SERVICIOS", "Comercio y servicios"),
    IfcEntityMapping("CLNX", "CELLNEX TELECOM", 10, "COMERCIO Y SERVICIOS", "Comercio y servicios"),
    IfcEntityMapping("FDR", "FLUIDRA", 10, "COMERCIO Y SERVICIOS", "Comercio y servicios"),
    IfcEntityMapping("IDR", "INDRA SISTEMAS", 10, "COMERCIO Y SERVICIOS", "Comercio y servicios"),
    IfcEntityMapping("IAG", "INTERN. CONS. AIRLINES", 10, "COMERCIO Y SERVICIOS", "Comercio y servicios"),
    IfcEntityMapping("MEL", "MELIA", 10, "COMERCIO Y SERVICIOS", "Comercio y servicios"),
    IfcEntityMapping("TEF", "TELEFÓNICA", 10, "COMERCIO Y SERVICIOS", "Comercio y servicios"),
    IfcEntityMapping("LOG", "LOGISTA", 10, "COMERCIO Y SERVICIOS", "Comercio y servicios"),
    # Página 11 — ENTIDADES FINANCIERAS
    IfcEntityMapping("SAB", "BANCO SABADELL", 11, "ENTIDADES FINANCIERAS", "Entidades Financieras"),
    IfcEntityMapping("BKT", "BANKINTER", 11, "ENTIDADES FINANCIERAS", "Entidades Financieras"),
    IfcEntityMapping("BBVA", "BBVA", 11, "ENTIDADES FINANCIERAS", "Entidades Financieras"),
    IfcEntityMapping("CABK", "CAIXABANK", 11, "ENTIDADES FINANCIERAS", "Entidades Financieras"),
    IfcEntityMapping("UNI", "UNICAJA BANCO", 11, "ENTIDADES FINANCIERAS", "Entidades Financieras"),
    # Página 11 — SEGUROS
    IfcEntityMapping("MAP", "MAPFRE", 11, "SEGUROS", "Seguros"),
)

_BY_SYMBOL: dict[str, IfcEntityMapping] = {entry.symbol: entry for entry in _ENTRIES}


def all_ifc_mappings() -> tuple[IfcEntityMapping, ...]:
    """Devuelve las 33 entradas verificadas en orden de ticker."""

    return tuple(sorted(_ENTRIES, key=lambda entry: entry.symbol))


def resolve_ifc_mapping(symbol: str) -> IfcEntityMapping:
    """Resuelve un ticker exacto; rechaza cualquier ticker no mapeado."""

    normalized = str(symbol or "").strip().upper()
    mapping = _BY_SYMBOL.get(normalized)
    if mapping is None:
        raise UnknownIfcTickerError(f"ticker_no_mapeado:{normalized or '<vacío>'}")
    return mapping


def validate_ifc_mappings(
    mappings: Sequence[IfcEntityMapping] | None = None,
    *,
    expected_count: int = EXPECTED_ESTUDIO_BME_COUNT,
) -> dict[str, Any]:
    """Valida integridad del mapa: recuento, unicidad, páginas y taxonomía."""

    entries = tuple(all_ifc_mappings() if mappings is None else mappings)
    errors: list[str] = []
    if len(entries) != expected_count:
        errors.append(
            f"recuento_inesperado:{len(entries)} (esperado {expected_count})"
        )
    seen_symbols: set[str] = set()
    seen_entities: set[str] = set()
    for entry in entries:
        if entry.symbol != entry.symbol.strip().upper():
            errors.append(f"símbolo_no_canónico:{entry.symbol}")
        if entry.symbol in seen_symbols:
            errors.append(f"símbolo_duplicado:{entry.symbol}")
        seen_symbols.add(entry.symbol)
        entity_key = entry.cnmv_entity_name.strip().upper()
        if not entity_key:
            errors.append(f"entidad_vacía:{entry.symbol}")
        if entity_key in seen_entities:
            errors.append(f"entidad_duplicada:{entry.symbol}:{entity_key}")
        seen_entities.add(entity_key)
        if entry.block not in IFC_SECTOR_BY_BLOCK:
            errors.append(f"bloque_desconocido:{entry.symbol}:{entry.block}")
        expected_sector = IFC_SECTOR_BY_BLOCK.get(entry.block)
        if expected_sector is None or entry.sector != expected_sector:
            errors.append(
                f"sector_fuera_de_taxonomía:{entry.symbol}:{entry.sector}"
            )
        if entry.sector not in IFC_SECTOR_TAXONOMY:
            errors.append(f"sector_no_taxonomía:{entry.symbol}:{entry.sector}")
        if entry.page not in (9, 10, 11):
            errors.append(f"página_fuera_de_relación:{entry.symbol}:{entry.page}")
    if errors:
        raise ValueError("; ".join(errors))
    return {
        "ok": True,
        "count": len(entries),
        "symbols": sorted(seen_symbols),
        "sectors": sorted({entry.sector for entry in entries}),
        "pages": sorted({entry.page for entry in entries}),
    }


def _collapse_spaces(text: str) -> str:
    return " ".join(text.upper().split())


def _contains_entity(page_text: str, entity_name: str) -> bool:
    collapsed_page = _collapse_spaces(page_text)
    collapsed_entity = _collapse_spaces(entity_name)
    pattern = (
        r"(?<![A-Z0-9ÁÉÍÓÚÑ.])"
        + re.escape(collapsed_entity)
        + r"(?![A-Z0-9ÁÉÍÓÚÑ])"
    )
    return re.search(pattern, collapsed_page) is not None


def validate_mapping_against_pages(
    page_texts: Mapping[int, str],
    mappings: Sequence[IfcEntityMapping] | None = None,
) -> dict[str, Any]:
    """Comprueba que cada entrada y bloque aparecen en la página declarada del PDF."""

    entries = tuple(all_ifc_mappings() if mappings is None else mappings)
    errors: list[str] = []
    for entry in entries:
        page_text = page_texts.get(entry.page, "")
        if not page_text.strip():
            errors.append(f"página_sin_texto:{entry.page}")
            continue
        if not _contains_entity(page_text, entry.cnmv_entity_name):
            errors.append(
                f"entidad_no_encontrada:{entry.symbol}:{entry.cnmv_entity_name}:p.{entry.page}"
            )
        collapsed_no_spaces = "".join(page_text.upper().split())
        block_key = "".join(entry.block.upper().split())
        if block_key not in collapsed_no_spaces:
            errors.append(
                f"bloque_no_encontrado:{entry.symbol}:{entry.block}:p.{entry.page}"
            )
    if errors:
        raise ValueError("; ".join(errors))
    return {
        "ok": True,
        "entriesVerified": len(entries),
        "pages": sorted({entry.page for entry in entries}),
    }


def build_ifc_source_reference(mapping: IfcEntityMapping) -> str:
    """Referencia de procedencia con página, bloque, entrada, URL y SHA."""

    return (
        "CNMV, Información económica y financiera de las entidades con valores "
        "admitidos en mercados regulados españoles, Primer semestre 2021, "
        f"p. {mapping.page}, Relación de entidades incluidas > "
        f"{mapping.block} ({mapping.cnmv_entity_name}); "
        f"{CNMV_IFC_SOURCE_URL} ; SHA-256 {CNMV_IFC_PDF_SHA256}"
    )


def build_ifc_observation_payload(
    instrument_ids_by_symbol: Mapping[str, str],
    *,
    retrieved_at: str,
) -> dict[str, Any]:
    """Construye el lote de 33 observaciones PIT de sector listo para importar."""

    entries = all_ifc_mappings()
    validate_ifc_mappings(entries)
    missing = [entry.symbol for entry in entries if not instrument_ids_by_symbol.get(entry.symbol)]
    if missing:
        raise ValueError(f"instrument_id_faltante:{','.join(missing)}")
    try:
        as_of_date = date.fromisoformat(CNMV_IFC_AS_OF)
    except ValueError as exc:  # pragma: no cover - constante de código
        raise ValueError("as_of_invalido") from exc
    if not retrieved_at.strip():
        raise ValueError("retrieved_at_obligatorio")
    observed_at = date.fromisoformat(retrieved_at[:10])
    if as_of_date > observed_at:
        raise ValueError("as_of_posterior_a_retrieved_at")

    observations: list[dict[str, Any]] = []
    for entry in entries:
        observations.append(
            {
                "instrument_id": str(instrument_ids_by_symbol[entry.symbol]).strip(),
                "as_of": CNMV_IFC_AS_OF,
                "sector": entry.sector,
                "source": "cnmv_ifc_sector_classification",
                "source_reference": build_ifc_source_reference(entry),
                "source_version": CNMV_IFC_SOURCE_VERSION,
                "retrieved_at": retrieved_at,
            }
        )
    return {"observations": observations}


def build_ifc_value_manifest(
    mapping: IfcEntityMapping,
    *,
    instrument_id: str,
    exchange: str = "BME",
) -> dict[str, Any]:
    """Manifiesto reproducible por valor con identidad CNMV y localización en el PDF."""

    return {
        "schemaVersion": "dia-d-ifc-sector-mapping-v1",
        "symbol": mapping.symbol,
        "instrumentId": instrument_id,
        "exchange": exchange,
        "cnmvEntityName": mapping.cnmv_entity_name,
        "cnmvSectorBlock": mapping.block,
        "sector": mapping.sector,
        "page": mapping.page,
        "table": "Relación de entidades incluidas",
        "taxonomy": "Clasificación sectorial CNMV de sociedades cotizadas",
        "taxonomyVersion": CNMV_IFC_SOURCE_VERSION,
        "asOf": CNMV_IFC_AS_OF,
        "source": {
            "url": CNMV_IFC_SOURCE_URL,
            "exportedPdfSha256": CNMV_IFC_PDF_SHA256,
            "exportedPdfFilename": CNMV_IFC_PDF_FILENAME,
        },
        "sourceReference": build_ifc_source_reference(mapping),
    }
