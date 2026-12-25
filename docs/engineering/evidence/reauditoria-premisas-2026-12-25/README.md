# Reauditoría de premisas ADR-058/059 — 2026-12-25

Contraste documental y de solo lectura entre el requerimiento original, el
contrato aprobado [ADR-058](../../../adr/058-ficha-analisis-tecnico.md) /
[ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md), el código
sellado por `v2.88.254-beta` y la muestra viva del ledger.

Este ciclo **no** modifica umbrales 60/40, T1/T2, pack v2, goldens v2, estados
ADR-058 ni modos AUTO/PAPER/LIVE. **No** arranca servicios, **no** escribe en
la base y **no** abre ADR-059.2. `activationAllowed=false`.

## Identidad y alcance del árbol

| Comprobación | Resultado |
| --- | --- |
| Tag y código sellado | `v2.88.254-beta` → `6da6897e7238004afa5985f889b4b7127640093b` (paquete `2.11.254-beta`) |
| Commit posterior | `a1dcf7873e852a729e88e1a6084fa31c9309ba8d`, docs-only: 2 ficheros añadidos, 175 inserciones, 0 modificaciones de código (`dictamen-v2.88.254-beta-2026-12-25.md`, `v2.88.254/certificacion-ci-verde.md`) |
| Separación | Todo el código funcional auditado es el árbol del tag `.254`; los documentos posteriores no alteran motor, medición ni contrato |
| Base viva | Alembic `086_analysis_profile_versions`; sin migraciones aplicadas por este ciclo |
| Invariantes | `activationAllowed=false`; AUTO/PAPER/LIVE **OFF**; sin órdenes |

Los expedientes históricos se conservan byte a byte: los anexos de reauditoría
son ficheros nuevos en su mismo directorio y no reescriben el README original.
Las huellas SHA-256 de los 7 README afectados siguen coincidiendo con
[`v2.88.253/inventario-pre-sello.sha256.txt`](../v2.88.253/inventario-pre-sello.sha256.txt)
(comprobación en [`historicos-intactos.txt`](./historicos-intactos.txt)). La
comprobación se reprodujo de forma independiente con
[`verify_historicos_hashes.py`](./verify_historicos_hashes.py), que recalcula
las 7 huellas contra el manifiesto; el resultado quedó registrado en
[`hashes-recalculados-2026-12-25.txt`](./hashes-recalculados-2026-12-25.txt)
con `MATCH` en los 7 README y `differences=0`:

```powershell
.\.venv\Scripts\python.exe docs/engineering/evidence/reauditoria-premisas-2026-12-25/verify_historicos_hashes.py
```

## Matriz requisito → estado → fuente

| Requisito / premisa | Estado 2026-12-25 | Fuente principal |
| --- | --- | --- |
| Contrato de medición ADR-058 v2 | **Cumplido** | [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py), [`sessions_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/sessions_v1.py), [`test_analysis_card_v1.py`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py), [`verify_technical_analysis_measurement.py`](../../../../scripts/verify/verify_technical_analysis_measurement.py) |
| Estados, invalidación direccional, `threshold_pierced`, `inconclusive` | **Cumplido** | [`card_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py), [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) |
| `threshold_first` con barras `1h` | **Cumplido y probado** | [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py), tests de [`test_analysis_card_v1.py`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py), sondas 5/5 |
| Calendario de sesiones y semanas ISO (festivos BME) | **Cumplido** | [`sessions_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/sessions_v1.py), manifiesto de calendario y fallback declarado |
| Análisis IA separado de trading automático | **Cumplido** | Ficha determinista; LLM solo narrativa/noticias; long-only; sin envío de órdenes; AUTO/PAPER/LIVE fuera |
| Autooptimización tras cada análisis (texto original) | **Parcial / no literal** | Bucle B solo tras ficha operable cerrada, sin propuesta abierta y `>=120` barras; candidatos `(65,35)`, `(70,30)`, `(55,45)` en [`improvement_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py) |
| ADR-059.1 ledger y diagnóstico | **Implementado** | [`learning_feed_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/learning_feed_v1.py), migración `085_analysis_outcome_feed` |
| ADR-059.2 hipótesis | **Cerrada / no abierta** | [`puerta-adr059-2-aprendizaje-2026-12-24.md`](../../puerta-adr059-2-aprendizaje-2026-12-24.md); muestra viva de este expediente |
| Perfil inmutable, ACK y rollback multinivel | **Implementado en código y verificado vivo** | Migración [`086_analysis_profile_versions.py`](../../../../packages/py/infrastructure/alembic/versions/086_analysis_profile_versions.py), [`technical_analysis_service.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py), [`test_technical_analysis_profile_versions.py`](../../../../packages/py/application/tests/test_technical_analysis_profile_versions.py) |
| Tasa de éxito frente a rentabilidad | **Cumplido** | Scorecard versionado en [`scorecard_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/scorecard_v1.py): hit rate técnico separado de expectativa de referencia, solape y `-1R` adverso de `INCONCLUSIVE` aparte |
| Pack técnico v2 | **Cumplido, congelado** | 32 goldens v2; `analysis_pack_v2` congelado; backlog BK-PACK-01/02/03 cerrado en contrato aislado `analysis_pack_v3` (11 pruebas nuevas), sin cablear a la ficha |
| Pack v3 aislado | **Implementado y probado, no activado** | [`pack_v3.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/pack_v3.py), [`levels_v3.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v3.py), [`pack-v3-2026-12-25`](../pack-v3-2026-12-25/README.md) |
| Canal de noticias | **Cumplido** | [`technical_analysis_news.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py), contrato `NewsChannelV1`, corte as-of y fallback heurístico declarado |
| Análisis fundamental completo | **Contrato PIT definido y validado en aislamiento** | [`fundamental_pit_contract_v1.py`](../../../../packages/py/application/src/bolsa_application/fundamental_pit_contract_v1.py), anexo de ADR-059 y [`fundamental-pit-2026-12-25`](../fundamental-pit-2026-12-25/README.md); no cableado a la ficha ni a noticias |
| Evidencia de mejora generalizada | **No demostrada** | Dictamen explícito `NO DEMOSTRADA` en [`generalizacion-2026-12-25`](../generalizacion-2026-12-25/README.md); replay BBVA `hitRate 0.9073`, `meanRewardRiskR 0.1769`; SAN `hitRate 0.8583`, `referenceExpectancyR -0.0229` en [`replay-bbva-san.json`](../ficha-analisis-v2-2026-12-23/replay-bbva-san.json) |

## Verificación de la muestra viva (solo lectura)

Sonda reproducible: [`check_live_sample.py`](./check_live_sample.py). Artefactos:
[`muestra-viva-2026-12-25.json`](./muestra-viva-2026-12-25.json) y
[`diagnostico-vivo-2026-12-25.json`](./diagnostico-vivo-2026-12-25.json).
Captura: `2026-12-25T19:24:24.382826+00:00`. Transacción `READ ONLY`; ninguna
escritura. `diagnosisAsOf = 2026-12-25`.

| Comprobación | Resultado |
| --- | --- |
| Destino / Alembic | `bolsa_v1`, revisión `086_analysis_profile_versions` |
| Instrumentos | 197 |
| Fichas | 10: 6 `in_progress`, 2 `neutral`, 2 `unmeasured` |
| Ledger `analysis_outcome_feed` | 10 filas, mismos estados que las fichas |
| Propuestas de mejora | 0 |
| Perfil activo | 1 fila `active`; `active_version_id = profile_version_f58841408e364c46ad29d7bc26920070` |
| Versión de perfil | versión 1, `parent_version_id=null`, `activation_reason=base_seed`, `engine_version=analysis_engine_v2`, `indicator_pack=analysis_pack_v2`, umbrales 60/40, `parameter_hash=152428db7859b8726570e174cacd897efbe77fc60f24d5e72ea80c735d480ed4` |
| Diagnóstico `diagnose_feed` | `n=10`, `closedOperable=0`, `targetHit=0`, `thresholdHeld=0`, `invalidated=0`, `hitRate=null` |
| Episodios no solapados | 0 (`independentObservations=true` sin observaciones cerradas) |
| `artifactHash` | `568ece5f633072d90325d96ccce6de43c2ad97fac36d4a4d3d228939140a51fd` |

### Decisión de la puerta ADR-059.2

| Condición | Estado |
| --- | --- |
| `closedOperable >= 20` | **No cumple**: 0 |
| Al menos 2 valores con muestra cerrada suficiente | **No cumple**: 0 valores con `closedOperable > 0` |
| Diagnóstico reproducible con `diagnosisAsOf` | **Cumple**: `diagnose_feed` reproducible, hash registrado |
| Sin cambios pendientes de contrato | **Parcial**: pack v2 con backlog versionado, sin cambios aplicados |
| Autorización expresa del usuario para ADR-059.2 | **No existe** autorización que nombre ADR-059.2, alcance y parada |

**Puerta CERRADA.** La muestra es insuficiente (0 fichas cerradas operables de
20 requeridas) y no hay autorización expresa para abrir ADR-059.2. No se
formulan hipótesis operativas, no se lanzan barridos de optimización y no se
cambian parámetros. Las fases condicionadas 2 y 4 no se ejecutan; la Fase 5 se
limita a un dictamen explícito `NO DEMOSTRADA` sobre la evidencia histórica
existente, sin nueva muestra. El aprendizaje no se declara completo.

## Deuda documental corregida

Se añadieron anexos fechados (`ANEXO-REAUDITORIA-2026-12-25.md`) al final de
cada expediente histórico, sin editar su README ni invalidar sus huellas:

- [inventario-premisas-restantes-post-085-2026-12-23](../inventario-premisas-restantes-post-085-2026-12-23/ANEXO-REAUDITORIA-2026-12-25.md)
- [revision-premisas-ficha-adr058-2026-12-23](../revision-premisas-ficha-adr058-2026-12-23/ANEXO-REAUDITORIA-2026-12-25.md)
- [dictamen-inventario-premisas-restantes-2026-12-23](../dictamen-inventario-premisas-restantes-2026-12-23/ANEXO-REAUDITORIA-2026-12-25.md)
- [dictamen-inventario-premisas-actualizado-2026-12-23](../dictamen-inventario-premisas-actualizado-2026-12-23/ANEXO-REAUDITORIA-2026-12-25.md)
- [dictamen-aprendizaje-ficha-adr058-2026-12-23](../dictamen-aprendizaje-ficha-adr058-2026-12-23/ANEXO-REAUDITORIA-2026-12-25.md)
- [auditoria-multindicador-p2b-2026-12-23](../auditoria-multindicador-p2b-2026-12-23/ANEXO-REAUDITORIA-2026-12-25.md)
- [auditoria-ficha-v2-2026-12-23](../auditoria-ficha-v2-2026-12-23/ANEXO-REAUDITORIA-2026-12-25.md)

Afirmaciones superadas: ausencia de `threshold_first`/test, calendario sin
festivos BME, perfil sin `profileVersion`, rollback de un solo nivel,
`-1R` adverso no informado aparte, simulación sin corte as-of/calendario/`1h`,
y cita desfasada de goldens incompletos (reconciliada con 32 passed en el
expediente de goldens del pack).

También se actualizaron:

- [ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md): regla 8,
  punto 5 del programa y anexo fechado con la redacción histórica conservada.
- [PROJECT_STATE](../../PROJECT_STATE.md), [CURRENT_SYSTEM](../../../CURRENT_SYSTEM.md)
  y [backlog vivo](../../backlog-trabajo-2026-08-20.md): entrada de
  reauditoría con la muestra viva y la puerta cerrada.

## Cierre de fases no condicionadas (2026-12-25)

- **Fase 3 — Pack v3:** contrato aislado `analysis_pack_v3` en
  [`pack_v3.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/pack_v3.py)
  y [`levels_v3.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v3.py);
  11 pruebas v3 nuevas y 32 goldens v2 intactos (**43 passed**); suite analytics
  **1660 passed**. Expediente:
  [`pack-v3-2026-12-25`](../pack-v3-2026-12-25/README.md). No está cableado a la
  ficha; su uso exige autorización.
- **Fase 5 — Generalización:** dictamen explícito **`NO DEMOSTRADA`** derivado
  del replay existente (candidato 55/45 idéntico al baseline 60/40; SAN con
  expectancy negativa; walk-forward no sostenido; 0 cerradas operables en vivo).
  Expediente y artefacto reproducible:
  [`generalizacion-2026-12-25`](../generalizacion-2026-12-25/README.md).
- **Fase 6 — Contrato fundamental PIT:** `fundamental_pit_v1` definido en
  [anexo de ADR-059](../../../adr/059-anexo-contrato-fundamental-pit-2026-12-25.md),
  implementado en
  [`fundamental_pit_contract_v1.py`](../../../../packages/py/application/src/bolsa_application/fundamental_pit_contract_v1.py)
  y validado con **59 passed** y sonda viva de solo lectura (181 packs;
  BBVA/ACS, **14/14 checks**). Expediente:
  [`fundamental-pit-2026-12-25`](../fundamental-pit-2026-12-25/README.md).
  `NewsChannelV1` y `analysis_engine_v2` siguen intactos.

## Límites de este cierre

- No se reabre ADR-058 ni se cambian umbrales, T1/T2, pack v2 ni goldens v2.
- No se modifica el código sellado por `v2.88.254-beta` en medición,
  optimización ni AUTO/PAPER/LIVE.
- No se arrancan API, launcher, workers ni runner forward; no se detiene Vite.
- No se alimenta el ledger, no se escriben perfiles ni propuestas, no se
  aplican migraciones.
- El tag `v2.88.254-beta` y el commit `6da6897e` no se mueven.
- Documentar y diagnosticar no es aprender: el aprendizaje sigue incompleto
  mientras no haya hipótesis validadas y generalización demostrada.
