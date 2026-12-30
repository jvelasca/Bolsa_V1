# Matriz derivada Ola 1 — `auto-rebaseline-2026-12-29`

- **Árbol:** `442c6dabe5c6f0d9961d45f14e8174d88ac99dca`; diff canónico `sha256=e481740e…`.
- **Regla:** matriz **derivada nueva**; la histórica `docs/engineering/auditoria-maestra-auto-2026-12-16.md` no se edita y conserva **0/65**.
- **Aplicación de cierre:** la matriz se emitió inicialmente con **`closureApplied=false` en todos**. Tras el dictamen independiente (`validation_campaigns/auto-wave1-cierre-2026-12-29/verificacion-independiente.md`, 2026-12-29) se aplicó `closureApplied=true` **solo a A-02, A-07 y A-09** (cierre parcial **3/7**). `wave1ClosureApplied=false`: Ola 1 **no** cerrada globalmente.
- **Gobernanza invariante:** Gate 0 PIT `BLOCKED` (`t0=2026-11-02`); Ruta B `NO AUTORIZADA`; Ola 2 `NO AUTORIZADA`; `activationAllowed=false`; AUTO/PAPER/LIVE OFF; dinero virtual; PR #132 no aprobada e intacta.

| ID | Requisito | Evidencia re-baseline (2026-12-29) | Estado derivado | Condición incumplida / matiz | `closureApplied` |
| --- | --- | --- | --- | --- | --- |
| A-01 | Identidad canónica transversal fail-closed | 435 focalizados (49 snapshot, 7 PG identidad en total, 28 CLI) + 7 PG audit con `overall=PASS`, bindings durables, binding cruzado/evidencias sin binding FAIL; CLI PASS, `--write` exit 2 | NO CERRADO | Gate 0 G0-PIT-10/11 `BLOCKED`; informe adversarial `H-A01-ISO-01` 2026-12-17 no cierra el requisito ni sustituye dictamen de gobernanza | `false` |
| A-02 | Contrato común de calidad de datos | Python 26 contract + 6 vectors + 7 F1 + 17 daily opinion + 18 opening + 3 DTO + 4 query reads; web 70 + shared 9; CLI `AUTO-DQ-*` PASS; adversaria exit 2 | **CERRADO (derivada)** | Matiz: H-04/H-08 abiertos globalmente; eventos auxiliares del journal sin `dataQuality`; cubre decisiones y su cadena journal/API/UI | **`true`** |
| A-03 | OHLCV íntegro (duplicados/ausentes/futuras/corruptas) | 6 idempotencia + 138 indicadores + 4 golden + 5 no-lookahead + 28 CLI; `AUTO-DI-OHLCV/CAL/LIQ`; corrupción/mutación futura detectadas | NO CERRADO | Gate 0 G0-PIT-06/07/09 `BLOCKED` | `false` |
| A-05 | Liquidez ADV20 PIT y moneda coherente | 16 liquidity_pit + 18 opening_permission + 33 dia_d_sim_runs + 8 freshness; fallback ADV actual retirado; CLI `AUTO-DI-LIQ-*`; <20 sesiones/mixta/desconocida/puerto caído vetan | NO CERRADO | Gate 0 G0-PIT-06/08/09 `BLOCKED`; A-08 FX PIT bloqueado | `false` |
| A-07 | Calendario de sesiones/festivos por mercado | 48 tests (6+13+17+3+9); 8 venues con digest sha256; DST/festivos/cierre parcial/cobertura/venue fail-closed; generador auxiliar `--check` no ejecutable por falta de `exchange_calendars` (documentado, NO PASS) | **CERRADO (derivada)** | Limitación de entorno declarada; tests DST/`inputHash` con manifiesto sintético; catálogo/digest/festivos/cierre parcial con manifiestos reales provisionados | **`true`** |
| A-09 | Frescura y calidad diferenciadas | 8 freshness + 26 contract + 6 vectors + 7 F1 + 17 daily opinion + 18 opening + 3 DTO + 4 query reads; `AUTO-DQ-*`; web 70 + shared 9 | **CERRADO (derivada)** | Matiz: H-04/H-08 abiertos globalmente; cubre política/estados de calidad en UI | **`true`** |
| A-10 | T01–T03 y 4 CLIs de auditoría | 4 CLIs exit 0 `overall=PASS` con schema/evidenceHash; 4 `--write` exit 2 `FAIL`; 28 CLI + 138 indicadores + 4 golden + 5 no-lookahead | NO CERRADO | Dependencia «datos PIT para perfil real» bloqueada por Gate 0; artefactos CLI en fixture `SYNTHETIC_TECHNICAL`, no perfil real | `false` |

## Bloqueados por Gate 0 fuera de Ola 1

`A-04` (fuente sectorial histórica PIT), `A-06` (manifiesto PIT de universo), `A-08` (proveedor FX PIT histórico): **BLOCKED**, sin cambio.

## Base completa

Dos ejecuciones consecutivas `pnpm test:py` en `auto-p0-cierre-2026-12-29`: **8490 passed, 14 skipped** cada una, exit 0, `bolsa_v1 máximo observado=0`, base efímera eliminada en ambas y 0 residuales. Smoke UI: 7 rutas 200, 17/17 Ayuda, 0 errores de consola, invariantes de no activación. P0/smoke: PASS técnico, `p0Certified=false` (reservas documentadas).
