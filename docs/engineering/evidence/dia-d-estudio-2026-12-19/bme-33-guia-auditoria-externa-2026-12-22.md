# Guía de auditoría externa — evidencia ESTUDIO DÍA-D BME-33 (2026-12-22)

Esta guía permite verificar desde GitHub la integridad del cierre BME-33: preflight genérico, sector/FA PIT de 33 valores, warmup OHLCV, smokes ITX/BBVA y capturas de UI.

El acta y esta guía quedan **fuera** del manifiesto.

## 1. Referencias

- Repositorio: [jvelasca/Bolsa_V1](https://github.com/jvelasca/Bolsa_V1)
- Objeto certificado: tag `v2.88.250-beta` (cuando esté publicado)
- Acta: [acta-cierre-estudio-dia-d-bme-33-2026-12-21.md](acta-cierre-estudio-dia-d-bme-33-2026-12-21.md)
- Manifiesto: [bme-33-evidence-manifest.json](bme-33-evidence-manifest.json)
- Verificador: `apps/api-python/scripts/dia_d_estudio_evidence_audit.py --package bme-33`
- PDF CNMV IFC reutilizado: `sector-san-pit-2026-12-21/CNMV_IFC_1Semestre2021.pdf` (paquete SAN)

## 2. Verificación

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.250-beta
python apps/api-python/scripts/dia_d_estudio_evidence_audit.py --package bme-33
```

También puede ejecutarse `--package all` para SAN y BME-33 juntos.

## 3. Qué puede comprobar el auditor

| Afirmación | Dónde |
| --- | --- |
| 247 ficheros del lote | `bme-33-evidence-manifest.json` |
| Preflight ESTUDIO 80 / 35 listos / 45 bloqueados | `preflight-estudio-2026-12-21.json` → `summary` |
| 35 = 33 del lote + ACS + SAN | `summary.readySymbols` y acta §8.2 |
| Cobertura FA 33 tickers, 1.279 sesiones | `fa-estudio-bme-pit-2026-12-21/cobertura-fa-estudio-bme-2026-12-21.json` |
| Warmup OHLCV 33/33 | `ohlcv-warmup-bme-2026-12-21.json` |
| Smoke ITX `REFUTED` / `negative_net_return` | `smoke-estudio-ITX-2026-12-21.json` run `063c149a12c6416eae1ea8b6b` |
| Smoke BBVA `REFUTED` / `lags_buy_and_hold` | `smoke-estudio-BBVA-2026-12-21.json` run `fcdf7e0d9964441496027d81d` |
| UI: ITX listo, selector, OR bloqueado | `estudio-bme-ui-*.png`, `estudio-ui-OR-bloqueado-2026-12-21.png` |

Los 45 no-BME deben seguir bloqueados con «Sin dato todavía». Un `ok=false` global del preflight ESTUDIO es el resultado fail-closed esperado.

## 4. Conciliación 1.278 / 1.279 y 35 / 33

- `1.279` sesiones = calendario BME `2021-12-21 → 2026-12-21`. `1.278` omite la sesión `2026-12-21`.
- `35` listos = 33 importaciones nuevas + ACS + SAN.
- En `2026-12-21`, 31 tickers del lote aún no tenían barra OHLCV; la cobertura FA los evalúa igual con `close_price=None`.

## 5. Límites

GitHub no contiene la base de datos local ni permite reejecutar el motor. Los smokes son dinero virtual y **REFUTED**. No hay promoción ni `activationAllowed=true`.

Las actas de 2026-12-21 citan algunos SHA-256 de checkout Windows. El manifiesto de este sello usa LF canónico. Use el verificador, no el hash CRLF del acta, al auditar desde GitHub.
