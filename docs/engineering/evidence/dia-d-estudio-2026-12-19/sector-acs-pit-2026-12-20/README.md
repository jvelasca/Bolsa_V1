# Paquete de evidencia sectorial PIT — ACS (2026-12-20)

## Objeto

Acreditar con un documento oficial gratuito fechado `<= 2021-12-18` la clasificación sectorial de ACS para el estudio DÍA-D por valor (`instrument_id` canónico `cmvqgdwd80007xn4gqshq1me7`, `symbol=ACS`, `exchange=BME`), conforme a la política [`decision-politica-evidencia-pit-estudio-2026-12-20.md`](../../../../decision-politica-evidencia-pit-estudio-2026-12-20.md).

## Fuente oficial localizada

- **Organismo:** CNMV (Comisión Nacional del Mercado de Valores).
- **Documento:** *Información económica y financiera de las entidades con valores admitidos en mercados regulados españoles. Primer semestre 2021*.
- **URL oficial:** <https://www.cnmv.es/DocPortal/Estadisticas/Cotizadas/IFC_1Semestre2021.pdf>
- **Original descargado:** `CNMV_IFC_1Semestre2021.pdf` (4.649.858 bytes).
- **SHA-256:** `2e945e435ac9a22c631e5718801f3927184b82e3d34cb31cf50a24001ecc58df`.
- **Fecha oficial verificable:** cabecera HTTP `Last-Modified: Thu, 11 Nov 2021 16:35:35 GMT`; metadatos PDF `CreationDate D:20211111093219+01'00'` / `ModDate D:20211111114107+01'00'`. El informe declara datos recibidos por la CNMV hasta el **19 de octubre de 2021** y tiene periodo de referencia **30-06-2021**.
- **Ubicación de la clasificación:** página **10**, tabla *Relación de entidades incluidas*, sector **CONSTRUCCIÓN E INMOBILIARIO**, donde figura expresamente `ACS` (junto a ACCIONA, FERROVIAL, etc.). Extracto literal en `extracto-clasificacion-sectorial-acs.txt`.
- **Taxonomía y versión:** clasificación sectorial CNMV de sociedades cotizadas (5 sectores); versión `CNMV-IFC-Primer-Semestre-2021`.

## Política temporal aplicada

| Campo | Valor | Justificación |
| --- | --- | --- |
| `as_of` | `2021-11-11` | Fecha de publicación oficial verificable del informe CNMV (HTTP `Last-Modified` y metadatos PDF), anterior a `t0=2021-12-18`. |
| `sector` | `Construcción e inmobiliario` | Sector asignado a ACS en la tabla de la página 10 (normalizado de la etiqueta `CONSTRUCCIÓN E INMOBILIARIO`). |
| `source` | `cnmv_ifc_sector_classification` | Fuente externa oficial no prohibida (no es `instruments.sector` ni equivalente). |
| `source_version` | `CNMV-IFC-Primer-Semestre-2021` | Versión/edición del documento oficial. |
| `retrieved_at` | `2026-12-20T13:23:47Z` | Fecha/hora UTC real de descarga en 2026; **no retrofechada**. |

## Archivos

- `CNMV_IFC_1Semestre2021.pdf`: original íntegro descargado de cnmv.es.
- `cnmv-ifc-1s2021-headers.txt`: cabeceras HTTP de la descarga (incluye `Last-Modified`).
- `obtencion-log.json`: log de obtención con fecha UTC real, estado HTTP, tamaño, SHA-256, metadatos PDF, página/tabla de referencia y mapping al `instrument_id`.
- `extracto-clasificacion-sectorial-acs.txt`: extracción textual reproducible de las páginas 1, 6 (nota de fecha de datos) y 10 (tabla con ACS).
- `observacion-sector-acs-pit.json`: lote de entrada para `apps/api-python/scripts/dia_d_sector_pit_import.py`.

## Reproducción

```bash
curl.exe -sSL -A "Mozilla/5.0" -o CNMV_IFC_1Semestre2021.pdf \
  https://www.cnmv.es/DocPortal/Estadisticas/Cotizadas/IFC_1Semestre2021.pdf
certutil -hashfile CNMV_IFC_1Semestre2021.pdf SHA256
uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_import.py \
  --input docs/engineering/evidence/dia-d-estudio-2026-12-19/sector-acs-pit-2026-12-20/observacion-sector-acs-pit.json \
  --dry-run
```

## Notas de descarte y límites

- Se descartó el catálogo actual (`instruments.sector`), Yahoo/XTB live, backups locales y capturas sin fecha verificable.
- La *Clasificación sectorial bursátil BME* descargada de bolsasymercados.es está fechada en **abril de 2024**, por lo que no se usa como ancla PIT anterior a 2021-12-18; se conserva solo como contexto taxonómico externo y no forma parte de este paquete.
- Esta evidencia no reabre Gate 0 (`t0=2026-11-02`, Ruta A); se limita al contrato de certificación del estudio ACS.
