# Guía de auditoría externa — evidencia DÍA-D SAN (2026-12-22)

Esta guía permite a un auditor externo verificar desde GitHub la integridad del paquete SAN y contrastar el dictamen económico, sin base de datos, API local ni worker.

El acta y esta guía quedan **fuera** del manifiesto para no alterar los hashes de la evidencia cruda.

## 1. Referencias

- Repositorio: [jvelasca/Bolsa_V1](https://github.com/jvelasca/Bolsa_V1)
- Objeto certificado: tag `v2.88.250-beta` (cuando esté publicado)
- Rama de trabajo: `feat/dia-d-por-valor-simulador`
- PR: [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) OPEN, sin fusionar; `main` permanece en el sello `v2.88.247-beta`
- Acta: [acta-cierre-estudio-dia-d-san-2026-12-21.md](acta-cierre-estudio-dia-d-san-2026-12-21.md)
- Manifiesto: [san-evidence-manifest.json](san-evidence-manifest.json)
- Verificador: `apps/api-python/scripts/dia_d_estudio_evidence_audit.py --package san`

Use siempre un **SHA o tag fijo**, no una rama móvil.

## 2. Descarga y verificación

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.250-beta
python apps/api-python/scripts/dia_d_estudio_evidence_audit.py --package san
```

Salida esperada: código `0` y `"ok": true`. Código `2` lista `failures`.

El verificador normaliza CRLF→LF en texto y hashea PNG/PDF en bytes crudos.

## 3. Qué puede comprobar el auditor

| Afirmación | Dónde |
| --- | --- |
| 38 ficheros del paquete SAN | `san-evidence-manifest.json` → `fileCount` y `files[]` |
| Sector PIT `2021-11-11`, CNMV IFC | `sector-san-pit-2026-12-21/` y PDF `CNMV_IFC_1Semestre2021.pdf` |
| FA v2 FY2020–FY2025 | `fa-san-pit-2026-12-21/` |
| Preflight SAN `ok=true` | `preflight-pit-san-2026-12-21.json` |
| Run económico `20e7643b5785456fa786ce2c8` | `real-study-run-SAN-2026-12-21-economics.json` |
| Dictamen `REFUTED` / `negative_net_return` | `run.result.valueVerdict` |
| Capturas UI | `san-ui-*.png` |

Cifras declaradas por el acta (a contrastar en el JSON): neto `-0,035984 %`, Buy & Hold `269,192458 %`, 1.279 sesiones, `activationAllowed=false`.

## 4. Qué no certifica GitHub

- Estado real de la base de datos local, worker, UI en vivo o datos OHLCV que alimentaron el motor.
- Reproducción completa del backtest sin ese entorno.
- Rentabilidad o autorización de operativa real. El dictamen es **REFUTED**; dinero virtual.

Las actas locales de 2026-12-21 citan algunos SHA-256 de checkout Windows (CRLF). El manifiesto de este sello usa bytes canónicos LF de Git/GitHub. Si un hash del acta no coincide en Linux, recalcule con el verificador de este paquete.
