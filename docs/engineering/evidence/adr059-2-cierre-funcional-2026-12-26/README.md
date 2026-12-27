# ADR-059.2 — Evidencia del cierre funcional del autoaprendizaje gobernado

**Fecha:** 2026-12-26  
**Rama:** `feat/adr-059-2-cierre-funcional` (base `v2.88.255-beta`, commit `542501fb51e71fc200fab0859eeeef5af7c46f04`)  
**Estado:** cierre funcional del mecanismo **PASS**; mejora empírica **NO DEMOSTRADA** en el primer ciclo; sin promoción automática; `activationAllowed=false`.

## Contenido

- [`run_research_cycle.py`](run_research_cycle.py): ejecuta de extremo a extremo corpus replay aislado, diagnóstico 059.1, generación determinista de hipótesis, pre-registro, evaluación de desarrollo walk-forward con purga y embargo, hold-out sellado de acceso único y dictamen reproducible.
- [`fetch_replay_bars.py`](fetch_replay_bars.py): congela las barras diarias reales usadas como muestra replay (Yahoo Finance chart API pública), con recorte de sesiones cerradas y hashes SHA-256.
- [`replay_bars/`](replay_bars/): 300 sesiones diarias cerradas por activo, fin común `2026-12-24`, para `AAPL`, `MSFT` y `SPY`.
- [`replay_bars_manifest.json`](replay_bars_manifest.json): procedencia, URL, fecha de descarga y hash por activo. El ciclo verifica cada SHA-256 antes de construir el corpus.
- [`ciclo-investigacion-adr059-2.json`](ciclo-investigacion-adr059-2.json): artefacto completo del ciclo (diagnóstico, hipótesis, experimentos, puertas, motivos y hashes).
- [`dictamen-adr059-2-2026-12-26.md`](dictamen-adr059-2-2026-12-26.md): dictamen legible con el desglose de cierre funcional y mejora empírica.

## Hashes reproducibles

| Elemento | Hash |
| --- | --- |
| `artifactHash` del ciclo | `fda384d7e68651c28419e82e531bbd915a94f24968fef65d24fc21f9854d0fcd` |
| `codeCommit` sellado | `2d412366982a63e72fe852fa9ac5cb49bf243474` |
| `codeTreeHash` | `10aa7eb3e7c90e7c0e23615c839f95a9fabdb26e579d283b71afeca62f2792c3` |
| `corpusId` | `replay:df500b831dcdc773` |
| Corpus `artifactHash` | `455f3ec884b9e0eb0241f662629b2812fbc86255078a072d6585825a892e8e51` |
| `barsHash` | `3d7754aa6c3d4566e0be7dc3c88fa6952635e64756fad2d073cfb871495d9f5d` |
| `calendarHash` | `b709ad2571a1dcaa707119123563abe1cc6cc2f488dec1b6a45eeb36374ca76d` |
| Hold-out `sealHash` | `a6ef14007767c69ab8342321240759db35b74dd209cf090f1c8367e2ace47eaf` |
| Diagnóstico 059.1 `artifactHash` | `c0878c36804178da84735ef1bee35fc27f1837a5d4f4af1a3186f18901f9487d` |
| Experimento 1 `artifactHash` | `1c5702721dc01670d2c324bcfdddb773dd6233e89530ad212018e58f4b621f67` |
| Experimento 2 `artifactHash` | `1baf4928d462f966ac4a4782214093820ff632cd58ac09aac17c01a9fe9020bb` |

El `artifactHash` excluye únicamente `generatedAt`; dos ejecuciones consecutivas sobre el mismo `codeCommit` producen el mismo hash. Las barras congeladas hacen que el ciclo no dependa de red ni de base de datos para repetirse, y `.gitattributes` preserva sus bytes exactos (CRLF incluido) para que los SHA-256 del manifiesto se verifiquen también desde un clon limpio. Esta tabla corresponde a la re-ejecución en árbol limpio sobre el SHA sellado `2d412366982a63e72fe852fa9ac5cb49bf243474`: `barsHash`, `calendarHash` y sello de hold-out son idénticos a las ejecuciones previas; los hashes que dependen de `codeCommit` (corpus, hipótesis, diagnóstico y experimentos) se recalculan de forma determinista. Ver `reauditoria-independiente-2d412366.md`.

## Resultado del primer ciclo real sobre replay

- **Muestra replay:** 3 activos, 300 sesiones cerradas cada uno, corte `2026-12-24`.
  - Desarrollo: `2025-10-16` → `2026-09-01`.
  - Hold-out sellado: `2026-10-01` → `2026-12-24`, embargo de 20 velas y ventana de medición de 20 velas.
- **Aislamiento:** `corpusKind=replay`, `writesLiveLedger=false`, `foreignKeysToLiveTables=false`, sin escrituras en BD ni en el ledger vivo.
- **Diagnóstico 059.1 replay:** N bruto 483, fichas cerradas operables 284, tasa de acierto 0,8627, episodios no solapados 24.
- **Hipótesis pre-registradas:** 2 candidatos declarados de la familia `thresholds`; todos los intentos conservados.
- **Dictamen:** 2 `REFUTADA`, 0 `CONFIRMADA`, 0 `INCONCLUSA`.
- **Hold-out:** ninguna familia lo abrió porque ningún candidato superó las puertas de desarrollo; no hubo segundo acceso ni reutilización.
- **Motivos principales:** abstención artificial con empeoramiento de cobertura y de no concluyentes; falta de mejora conjunta de veracidad y expectancy; no robustez por activo/régimen/pliegue; mejora no significativa tras control de comparaciones múltiples (`alpha` ajustado 0,025).
- **Mejora empírica:** no demostrada; ningún perfil promovido ni ACK emitido. No se rebajó ninguna puerta.
- **Separación:** el cierre funcional del mecanismo no equivale a mejora empírica; este dictamen declara ambos por separado.

## Certificación técnica ejecutada

- `pytest packages/py/analytics/tests -q`: **1682 passed**.
- Certificación específica ADR-059.2 (analytics experimental/congelado, aplicación, API y Alembic): **111 passed**.
- Web: `technical-analysis-card.test.tsx`: **7 passed**.
- Web: `pnpm --filter @bolsa/web run typecheck`: **sin errores**.
- La suite completa de `application`/`infrastructure` quedó detenida en un test dependiente de PostgreSQL porque la base local no estaba levantada; los conjuntos ADR-059.2 afectados se ejecutaron completos y en verde con dobles de prueba.

## Reproducción

```powershell
# 1) Solo si se desea regenerar el dataset congelado (requiere red)
.\.venv\Scripts\python.exe docs\engineering\evidence\adr059-2-cierre-funcional-2026-12-26\fetch_replay_bars.py

# 2) Ciclo reproducible (sin red, sin BD; solo lectura de replay_bars/)
.\.venv\Scripts\python.exe docs\engineering\evidence\adr059-2-cierre-funcional-2026-12-26\run_research_cycle.py
```

## Límites confirmados

- `activationAllowed=false`; AUTO/PAPER/LIVE apagados; sin envío de órdenes.
- `analysis_engine_v2`, `analysis_pack_v2`, goldens v2, umbrales base 60/40, T1/T2, ventana de 20 velas, calendario y los nueve estados permanecen congelados.
- `main`, tags y PR #133/#134 sin tocar.
- El bloque `fundamental_pit_v1` permanece separado de noticias y del contrato técnico; un hueco queda como hueco.
