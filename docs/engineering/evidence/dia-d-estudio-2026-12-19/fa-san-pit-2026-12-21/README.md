# SAN — evidencia PIT de sector y FA (2026-12-21)

Instrumento: **Banco Santander, S.A.** (`SAN`, `cmvqgdwcp0000xn4gvuf7pqvl`, BME, ISIN `ES0113900J37`).

## 1. Clasificación sectorial PIT

Directorio: `../sector-san-pit-2026-12-21/`.

- Fuente: CNMV, *Información económica y financiera de las entidades con valores admitidos en mercados regulados españoles. Primer semestre 2021*, **p. 11**, bloque **ENTIDADES FINANCIERAS**, entrada **BANCO SANTANDER**.
- URL: https://www.cnmv.es/DocPortal/Estadisticas/Cotizadas/IFC_1Semestre2021.pdf
- SHA-256: `2e945e435ac9a22c631e5718801f3927184b82e3d34cb31cf50a24001ecc58df`.
- Fecha de publicación verificable: `2021-11-11` (HTTP `Last-Modified` + metadatos PDF), anterior al `t0` solicitado `2021-12-21`.
- Observación importada: `as_of=2021-11-11`, `sector="Entidades Financieras"`, `source="cnmv_ifc_sector_classification"`.
- `retrieved_at` conserva la fecha real de descarga del PDF oficial (`2026-12-20T13:23:47Z`); no se fabrica ninguna fecha.

## 2. Estados financieros PIT (`fa_statement_pack_v2`)

Fuente: **Cuentas Anuales Consolidadas auditadas** de Banco Santander (Informes Anuales 2021–2025) y fechas oficiales de publicación del registro público **CNMV IFA** (`NIF A39000013`):

https://www.cnmv.es/portal/consultas/ifa/listadoifa?id=0&lang=es&nif=A39000013

| Ejercicio | Registro CNMV | Fecha oficial de publicación | `availableAt` | PDF de evidencia |
|---|---|---|---|---|
| FY2020 | 18744 | 2021-02-23 | 2021-02-23 | `cuentas-consolidadas-2021.pdf` (comparativa 2020) |
| FY2021 | 19240 | 2022-02-25 | 2022-02-25 | `cuentas-consolidadas-2021.pdf` |
| FY2022 | 19679 | 2023-02-28 | 2023-02-28 | `cuentas-consolidadas-2022.pdf` |
| FY2023 | 20044 | 2024-02-19 | 2024-02-19 | `cuentas-consolidadas-2023.pdf` |
| FY2024 | 20509 | 2025-02-28 | 2025-02-28 | `cuentas-consolidadas-2024.pdf` |
| FY2025 | 20875 | 2026-02-25 | 2026-02-25 | `cuentas-consolidadas-2025.pdf` |

Todos los ejercicios tienen opinión de auditoría favorable/limpia de PwC (consolidada). El `availableAt` nunca se infiere de la fecha de captura ni del cierre del periodo: es la fecha oficial de publicación de la CNMV.

### Definiciones de campos (sin ratios inventados)

- `totalRevenue` = **Margen bruto** de la cuenta de pérdidas y ganancias consolidada.
- `netIncome` = **Resultado atribuible a los propietarios de la dominante**.
- `totalStockholderEquity` = **PATRIMONIO NETO − INTERESES MINORITARIOS**.
- `ordinarySharesNumber` = **acciones emitidas − acciones propias al cierre** (Notas 31 y 34).
- `totalCashFromOperatingActivities` = **A. FLUJOS DE EFECTIVO DE LAS ACTIVIDADES DE EXPLOTACIÓN**.
- `capitalExpenditures` = **−(Pagos por Activos tangibles + Pagos por Activos intangibles)** de actividades de inversión.
- `operatingIncome` se omite: la cuenta de un banco no presenta un subtotal de resultado de explotación homogéneo (mismo criterio que el pack legacy y que ACS cuando no aplica).
- No se rellenan `totalDebt`, `totalCash`, `totalCurrentAssets` ni `totalCurrentLiabilities`: el balance de un banco no está clasificado en corriente/no corriente y usarlos produciría ratios engañosos. Por ello `altmanZ`/`beneishM` quedan nulos y `distress=false` en todo el rango (verificado).

### Notas de vintage

- **FY2020**: los valores 2020 se extraen de la comparativa oficial del Informe Anual 2021 (páginas indicadas en `obtencion-log.json`), porque el PDF original del Informe 2020 no está copiado en este directorio. La fecha `availableAt=2021-02-23` es la publicación original de las cuentas FY2020 en CNMV IFA (registro 18744).
- **FY2024**: se conserva la cifra publicada originalmente en el Informe Anual 2024 (`Margen bruto=61.876M`). El Informe Anual 2025 presenta una comparativa reexpresada `2024A` (`58.380M`); no se retrofecha esa reexpresión en el vintage FY2024.

### Verificación

- `verify_fa_coverage_san.py` evaluó `evaluate_fa_as_of` en las **1317 sesiones** con barra de SAN (`2021-10-27` a `2026-12-18`): `missing=0`, `distress=0`, `ok=1317`.
- `distinctStatementAvailableAt` = `2021-02-23`, `2022-02-25`, `2023-02-28`, `2024-02-19`, `2025-02-28`, `2026-02-25`.
- Preflight PIT (`dia_d_sim_pit_preflight.py --t0 2021-12-21 --value-symbol SAN`) devuelve `ok=true`, sector PIT `2021-11-11`, 40 sesiones válidas y ADV20 de 160,37 M€.
- La importación fusionó 18 filas v2 (6 balance, 6 income, 6 cashflow) con el pack legacy preservando el resto de `profile_snapshot`; 0 conflictos y 0 rechazos.

## 3. Archivos

- `fa-san-pit-import.json` — lote de importación (18 filas v2).
- `valores-extraidos-san-fa-pit.json` — valores, páginas, SHA-256 y fórmulas.
- `obtencion-log.json` — procedencia, fechas CNMV, hashes y metadatos PDF.
- `extracto-estados-primarios-YYYY.txt` y `extracto-nota-patrimonio-YYYY.txt` — extractos literales de las páginas citadas.
- `import-fa-san-dry-run.json` / `import-fa-san-applied.json` — informes del importador.
- `cobertura-fa-san-2026-12-21.json` — cobertura diaria FA PIT.
