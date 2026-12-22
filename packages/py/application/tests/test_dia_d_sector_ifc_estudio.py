"""Mapa CNMV IFC de los 33 BME de ESTUDIO: integridad, taxonomía y fail-closed."""

from __future__ import annotations

import pytest

from bolsa_application.dia_d_sector_ifc_estudio import (
    CNMV_IFC_AS_OF,
    CNMV_IFC_PDF_SHA256,
    CNMV_IFC_SOURCE_VERSION,
    EXPECTED_ESTUDIO_BME_COUNT,
    IFC_SECTOR_TAXONOMY,
    IfcEntityMapping,
    UnknownIfcTickerError,
    all_ifc_mappings,
    build_ifc_observation_payload,
    build_ifc_source_reference,
    build_ifc_value_manifest,
    resolve_ifc_mapping,
    validate_ifc_mappings,
    validate_mapping_against_pages,
)

_EXCLUDED_ALREADY_PRESENT = {"ACS", "SAN"}


def test_mapa_tiene_33_entradas_verificables() -> None:
    entries = all_ifc_mappings()
    summary = validate_ifc_mappings(entries)

    assert EXPECTED_ESTUDIO_BME_COUNT == 33
    assert len(entries) == 33
    assert summary["ok"] is True
    assert summary["count"] == 33
    assert summary["pages"] == [9, 10, 11]
    symbols = {entry.symbol for entry in entries}
    assert len(symbols) == 33
    assert symbols.isdisjoint(_EXCLUDED_ALREADY_PRESENT)
    assert {"ITX", "IAG", "FDR", "BBVA", "CABK", "MAP", "TEF"}.issubset(symbols)


def test_todos_los_sectores_pertenecen_a_taxonomia_cnmv() -> None:
    for entry in all_ifc_mappings():
        assert entry.sector in IFC_SECTOR_TAXONOMY
        assert entry.block
        assert entry.cnmv_entity_name == entry.cnmv_entity_name.upper()
        assert entry.page in (9, 10, 11)


def test_ticker_conocido_resuelve_entidad_y_pagina() -> None:
    itx = resolve_ifc_mapping("itx")
    assert itx.symbol == "ITX"
    assert itx.cnmv_entity_name == "INDITEX"
    assert itx.sector == "Industria"
    assert itx.page == 9

    iag = resolve_ifc_mapping("IAG")
    assert iag.cnmv_entity_name == "INTERN. CONS. AIRLINES"
    assert iag.sector == "Comercio y servicios"
    assert iag.page == 10

    with pytest.raises(UnknownIfcTickerError, match="ticker_no_mapeado:SAN"):
        resolve_ifc_mapping("SAN")


def test_ticker_desconocido_se_rechaza() -> None:
    with pytest.raises(UnknownIfcTickerError, match="ticker_no_mapeado:NOEXISTE"):
        resolve_ifc_mapping("NOEXISTE")
    with pytest.raises(UnknownIfcTickerError, match="ticker_no_mapeado"):
        resolve_ifc_mapping("   ")


def test_validacion_detecta_sector_fuera_de_taxonomia_y_duplicados() -> None:
    bad_sector = IfcEntityMapping(
        symbol="BAD",
        cnmv_entity_name="FOO",
        page=9,
        block="ENERGIA",
        sector="Sector inventado",
    )
    with pytest.raises(ValueError, match="sector_fuera_de_taxonom"):
        validate_ifc_mappings([bad_sector], expected_count=1)

    duplicate = IfcEntityMapping(
        symbol="ENG",
        cnmv_entity_name="ENAGAS",
        page=9,
        block="ENERGIA",
        sector="Energía",
    )
    with pytest.raises(ValueError):
        validate_ifc_mappings([duplicate, duplicate], expected_count=2)


def test_validacion_contra_texto_pdf_detecta_entrada_o_bloque_ausente() -> None:
    pages = {
        9: "ENERGIA\nENAGAS AUDAX\nINDUSTRIA\nINDITEX CAF\n",
        10: "CONSTRUCCIÓN E INMOBILIARIO\nACCIONA\n",
        11: "ENTIDAD ES\nFINANCIERAS BANCO SABADELL\nSEGUROS\nMAPFRE\n",
    }
    subset = (
        resolve_ifc_mapping("ENG"),
        resolve_ifc_mapping("ITX"),
        resolve_ifc_mapping("ANA"),
        resolve_ifc_mapping("SAB"),
        resolve_ifc_mapping("MAP"),
    )
    result = validate_mapping_against_pages(pages, subset)
    assert result["ok"] is True
    assert result["entriesVerified"] == 5

    missing = dict(pages)
    missing[9] = "ENERGIA\nENAGAS\n"
    with pytest.raises(ValueError, match="entidad_no_encontrada:ITX:INDITEX:p.9"):
        validate_mapping_against_pages(missing, subset)


def test_payload_33_observaciones_y_referencia_con_sha() -> None:
    entries = all_ifc_mappings()
    ids = {entry.symbol: f"id-{entry.symbol}" for entry in entries}
    payload = build_ifc_observation_payload(
        ids,
        retrieved_at="2026-12-20T13:23:47Z",
    )
    observations = payload["observations"]
    assert len(observations) == 33
    assert {row["instrument_id"] for row in observations} == set(ids.values())
    for row in observations:
        assert row["as_of"] == CNMV_IFC_AS_OF == "2021-11-11"
        assert row["source"] == "cnmv_ifc_sector_classification"
        assert row["source_version"] == CNMV_IFC_SOURCE_VERSION
        assert CNMV_IFC_PDF_SHA256 in row["source_reference"]
        assert "Relación de entidades incluidas" in row["source_reference"]
        assert row["sector"] in IFC_SECTOR_TAXONOMY


def test_payload_falla_si_falta_instrument_id() -> None:
    entries = all_ifc_mappings()
    ids = {entry.symbol: f"id-{entry.symbol}" for entry in entries}
    ids.pop("ITX")
    with pytest.raises(ValueError, match="instrument_id_faltante:ITX"):
        build_ifc_observation_payload(ids, retrieved_at="2026-12-20T13:23:47Z")


def test_manifiesto_por_valor_contiene_trazabilidad_cnmv() -> None:
    mapping = resolve_ifc_mapping("FDR")
    manifest = build_ifc_value_manifest(mapping, instrument_id="iid-fdr")
    assert manifest["symbol"] == "FDR"
    assert manifest["instrumentId"] == "iid-fdr"
    assert manifest["exchange"] == "BME"
    assert manifest["cnmvEntityName"] == "FLUIDRA"
    assert manifest["page"] == 10
    assert manifest["cnmvSectorBlock"] == "COMERCIO Y SERVICIOS"
    assert manifest["sector"] == "Comercio y servicios"
    assert manifest["taxonomyVersion"] == CNMV_IFC_SOURCE_VERSION
    assert manifest["source"]["url"].endswith("IFC_1Semestre2021.pdf")
    assert CNMV_IFC_PDF_SHA256 in manifest["sourceReference"]
    assert build_ifc_source_reference(mapping) == manifest["sourceReference"]
