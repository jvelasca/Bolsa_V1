# Auditoría independiente de la remediación F1–F3 (A-02, A-07, A-09)

**Fecha:** 2026-12-16  
**Naturaleza:** auditoría independiente de solo lectura, con re-ejecución aislada fuera del repositorio.  
**Sujeto exacto:** `HEAD = 5639383fe8cea2b54e6354d9b4df5df2c6a9facc`, rama `feat/dia-d-por-valor-simulador`.  
**Ámbito:** F1/A-02 (contrato de calidad en riesgo y ejecución), F2/A-07 (calendario de mercado versionado), F3/A-09 (pipeline de opinión diaria y UI). A-01 se evalúa como INCONCLUSIVE / NO CERRADO por dependencia de PostgreSQL aislado.  
**Resultado global:** **A-02, A-07 y A-09: PASS técnico independiente, candidatos a cierre, SIN cierre aplicado.** **A-01: INCONCLUSIVE / NO CERRADO.** La gobernanza permanece sin cambios: Gate 0 PIT histórico `BLOCKED`, matriz maestra `0/65`, PR #132 no aprobada, AUTO/PAPER no autorizado, workers `OFF`, dinero real no autorizado.

---

## 1. Sujeto, atribución e integridad de la evidencia

### 1.1 Sujeto auditado

- `HEAD` verificado: `5639383fe8cea2b54e6354d9b4df5df2c6a9facc`.
- Rama verificada: `feat/dia-d-por-valor-simulador`.
- `git diff` y `git diff --cached` vacíos: árbol rastreado limpio.
- Único contenido no rastreado: `validation_campaigns/`, tratado como evidencia excluida del árbol de código, igual que en las campañas previas.
- Ancestros confirmados: `main` (`04796120dc9148faea3963c9b0f295ce0d3a6d8b`), el baseline local previo `08925d4b561902fa7e52eb30a9aeecf5143eebf2`, los 7 commits de la remediación Ola 1 y `5639383fe8cea2b54e6354d9b4df5df2c6a9facc`.
- No ancestro confirmado: PR #132 (`41532bd1d48a99bd4ac3d5a82ebadc8826f12094`). Los resultados no se atribuyen a `main`, a campañas previas ni a PR #132.

### 1.2 Huella de diff

`baseline.json` declara `dirty: false` y `trackedTreeClean: true`, y no publica `dirtyDiffHash`. Al ser el árbol rastreado limpio, no existe diff sucio que recalcular; se deja constancia expresa de la ausencia de `dirtyDiffHash` y no se inventa una huella.

### 1.3 Integridad de campañas

Se recalcularon los SHA-256 de los ficheros listados en `hashes.sha256` de las tres campañas:

| Campaña | Hashes verificados | Resultado |
|---|---:|---|
| `auto-wave1-2026-12-16` (histórica) | 37/37 | OK, sin discrepancias |
| `auto-wave1-remediacion-2026-12-16` (remediación previa) | 19/19 | OK, sin discrepancias |
| `auto-wave1-remediacion-f1f3-2026-12-16` (nueva) | 25/25 | OK, sin discrepancias |

Las dos campañas previas permanecen intactas y la nueva no ha sido modificada por esta auditoría.

### 1.4 Coherencia de la nueva campaña

- `report.json`: `campaignStatus=BLOCKED`, `technicalStatus=INCONCLUSIVE`, `exitCode=2`, `governance.closureApplied=false`, matriz maestra `0/65`, Gate 0 `BLOCKED`, PR #132 `NO APROBADA`, AUTO/PAPER `NO AUTORIZADA`, workers `OFF`, dinero real `NO AUTORIZADO`.
- `REQ-A-01.json`: `INCONCLUSIVE` (hermético PASS; PostgreSQL aislado `NOT_RUN`), sin cierre.
- `REQ-A-02.json`, `REQ-A-07.json`, `REQ-A-09.json`: `checkStatus=PASS`, `technicalStatus=PASS`, `verdict=PENDIENTE_VERIFICADOR_INDEPENDIENTE`, sin `closureApplied` ni cierre.
- Los `logs/` de las CLI contienen los mismos `evidenceHash` que los artefactos JSON correspondientes:
  - `auto_identity_audit`: `sha256:47642317c8ba2853cdd81a41b86f3848675ba210dc8b39a7a0f886e117b4b318`.
  - `auto_data_integrity_audit`: `sha256:fd31e56a9e76a5f50d179a006f03093ab6e652b3bf74f5efb577be6cbc4e9225`.

### 1.5 Hallazgo de trazabilidad de evidencia (no bloqueante funcional)

Los artefactos CLI de la campaña nueva (`artifacts/auto_identity_audit.fixture.json` y `artifacts/auto_data_integrity_audit.fixture.json`) fueron generados antes del commit final y su bloque `report.code.sha` quedó fijado en `08925d4b561902fa7e52eb30a9aeecf5143eebf2`, mientras que `baseline.json` y `report.json` de la campaña declaran como sujeto `5639383fe8cea2b54e6354d9b4df5df2c6a9facc`. La re-ejecución independiente en `HEAD` produce el mismo `overall=PASS`, los mismos checks y los mismos issues, y el `report` es idéntico línea a línea salvo `report.code.sha`; el `evidenceHash` cambia porque incorpora ese SHA de código:

| Auditoría CLI | EvidenceHash campaña | EvidenceHash re-ejecución en HEAD |
|---|---|---|
| `auto_identity_audit` | `sha256:47642317c8ba2853cdd81a41b86f3848675ba210dc8b39a7a0f886e117b4b318` | `sha256:f41cedc6e5d3ef83310d45045b6e760b417d3a2b493c982c3f52dd84ad169bd1` |
| `auto_data_integrity_audit` | `sha256:fd31e56a9e76a5f50d179a006f03093ab6e652b3bf74f5efb577be6cbc4e9225` | `sha256:05dc7b21129f6269291f83f8e1a3ddc4eca3a5d2a92e8d6eb98f0bcda69e9971` |

Además, `report.code.dirty` es `true` tanto en campaña como en la re-ejecución porque el cálculo de metadata de código considera la evidencia no rastreada (`validation_campaigns/`), aunque `baseline.json` define el árbol rastreado como limpio. El informe no modifica las campañas ni regenera artefactos: deja constancia de que la evidencia CLI de la campaña está vinculada al baseline previo `08925d4b` en estado sucio y no al commit final, y de que la re-ejecución de esta auditoría sobre `5639383f` es la evidencia autoritativa para el sujeto final. La remediación funcional no se ve afectada.

---

## 2. Re-ejecución aislada

Todas las pruebas se ejecutaron fuera del repositorio, en `%TEMP%\ola1-f1f3-audit-20261216`, con `PYTHONDONTWRITEBYTECODE=1` y `-p no:cacheprovider`. No se cargó `.env`, no se contactó con PostgreSQL operativo `bolsa_v1` y no se aplicaron migraciones ni cierres. Las variables de PostgreSQL aislado no estaban definidas.

### 2.1 Python / Pytest

| Suite | Resultado observado |
|---|---|
| A-01 hermético (5 ficheros) | `48 passed, 2 skipped` |
| A-01 PostgreSQL aislado | `NOT_RUN` (2 skipped; sin BD aislada declarada) |
| F1/A-02 (7 ficheros) | `72 passed` |
| Suite previa A-02/A-09 (11 ficheros) | `264 passed` |
| F3/A-09 (8 ficheros) | `47 passed` |
| F2/A-07 (14 ficheros) | `198 passed` |

No se convirtió `NOT_RUN` en `PASS` para A-01.

### 2.2 CLI de auditoría (idempotencia y solo lectura)

- `auto_identity_audit.py` (modo fixture): dos ejecuciones con `--out` temporal → `overall=PASS`, `checks=3`, `issues=[]`, `report` y `evidenceHash` idénticos entre sí (`sha256:f41cedc6…`), cambiando únicamente `generatedAtUtc` en el JSON.
- `auto_data_integrity_audit.py` (modo fixture): dos ejecuciones → `overall=PASS`, `checks=17`, `issues=[]`, `report` y `evidenceHash` idénticos entre sí (`sha256:05dc7b21…`), cambiando únicamente `generatedAtUtc`.
- Rechazo de escritura/migración: `--write` y `--migrate` en ambas CLI terminan con `exitCode=2` y `overall=FAIL`, `issues` con `audit_read_only_violation`; no modifican datos.

### 2.3 Web, shared, typecheck y contratos

| Comprobación | Resultado observado |
|---|---|
| Vitest web dirigido F3 (6 ficheros) | `87 passed` |
| Vitest web completo (414 ficheros) | `3096 passed` |
| Vitest shared completo (108 ficheros) | `1041 passed \| 1 todo` |
| Typecheck `@bolsa/shared` | exit 0 |
| Typecheck `@bolsa/web` | exit 0 |
| Regeneración aislada OpenAPI / `schema.d.ts` | 266 paths, 581 schemas; `openapi.json` y `schema.d.ts` idénticos a los versionados (normalización LF, comparación byte a byte tras normalizar EOL) |

La regeneración de contratos se hizo en temporales para no escribir ficheros versionados.

---

## 3. Verificación adversarial por requisito

### 3.1 F1 / A-02 — Contrato de calidad en riesgo y ejecución

**Veredicto independiente:** **PASS técnico (candidato a cierre). Sin cierre aplicado.** No se detecta ninguna ruta de decisión o persistencia de producción que publique una decisión de riesgo sin un contrato de calidad válido.

**Evidencia verificada**

- `RiskDecision.__post_init__` rechaza `data_quality=None`, contratos ausentes, mal formados o manipulados mediante el validador canónico del contrato de calidad; exige versión/hash/derivados coherentes.
- `RiskDecision.to_dict()` nunca emite `dataQuality: null`; en caso de no haber contrato no se puede construir la decisión.
- `check_opening` y `opening_permission` construyen y adjuntan el contrato medido en todos los retornos allow/deny; ante error de contrato devuelven denegación fail-closed con contrato `decision_quality_missing` válido.
- `execution_router` recorre todas las rutas relevantes con contrato validado:
  - `gate_evaluated` y `riskEngine` en linaje/eventos (`lineage.riskEngine`).
  - Denegaciones `_router_deny` (kill switch, max open, métricas, sanity, recon, etc.).
  - Veto pre-gate y `idempotent_skip` persistidos mediante `_persist_risk_session`.
  - `accepted` con fill: `RiskDecision` ALLOW con `data_quality` derivado del gate (con y sin gate cognitivo).
  - `live_dry_run` pass/veto: contrato en `riskEngine`, linaje, evento de política y sesión persistida cuando corresponde.
- `_persist_risk_session` valida el payload de riesgo con `_validated_risk_engine_payload` **antes** de entrar en el bloque `try`, por lo que un contrato inválido no se silencia ni se convierte en `null`; las rutas de sesión sin `riskDecision` no construyen un dict plano de riesgo alternativo.
- No existen llamadas directas a `check_opening` fuera de las rutas auditadas ni construcciones de `RiskDecision` en `apps/api-python/src`; en `packages/py/application/src` solo aparecen en `risk_engine.py`, `opening_permission.py` y `execution_router.py`.
- El borde API `DataQualityContractDto` valida y recomputa derivados/hash desde entrada cruda; las pruebas F1 (72) y la suite previa A-02/A-09 (264) pasan.

**Observaciones residuales de endurecimiento (no bloqueantes)**

1. **Copia superficial en `RiskDecision` (baja).** `validate_data_quality_contract` devuelve un diccionario nuevo superficial y `RiskDecision` almacena ese resultado; si un llamador externo mutara el diccionario original anidado después de construir la decisión, podría alterar el objeto interno. Se comprobó adversarialmente: la mutación se refleja en el atributo almacenado, pero cualquier serialización/validación posterior falla cerrada con `data_quality_contract_hash_mismatch`. Ninguna ruta de producción conserva ni muta el contrato tras crear la decisión. Recomendación: `copy.deepcopy` defensivo en `__post_init__` y `to_dict()`.
2. **Atajo para `DataQualityContractDto` preconstruido (baja).** `validated_data_quality_or_missing` devuelve la instancia sin recomputar si ya es un `DataQualityContractDto`; una instancia preconstruida y mutada en memoria en el mismo proceso podría serializar valores alterados. No es alcanzable desde HTTP ni desde las rutas reales, que construyen el DTO desde diccionarios de BD o desde el servicio; las pruebas con contratos manipulados pasan. Recomendación: revalidar también instancias DTO en el validador o en `model_dump`.
3. **Forma de `_persist_gate_memory` (baja/informativa).** Cuando existe `guard` cognitivo, la sesión persistida por esa vía guarda `policyGate` con la forma de `CognitiveGuardResult.to_dict()` (sin `riskEngine` anidado), mientras el contrato de riesgo queda en `lineage.riskEngine` y en `gate_evaluated`. No hay sesión sin contrato publicado, pero un consumidor que solo lea `policyGate.riskEngine` no lo encontrará en esa ruta; conviene homogeneizar la forma o documentar el contrato de lectura.

### 3.2 F2 / A-07 — Calendario de mercado versionado

**Veredicto independiente:** **PASS técnico (candidato a cierre). Sin cierre aplicado.**

**Evidencia verificada**

- `run_mode_a` y `run_mode_b` en `dia_d_sim_walk.py` tienen `allow_legacy_calendar: bool = False` por defecto; sin manifiesto versionado válido fallan cerrado con `CalendarError("calendar_manifest_required")` (también `_collect_trading_days` y utilidades asociadas).
- `execute_sim_walk_pack`, `dia_d_sim_runs`, el worker `dia_d_sim_run_worker.py`, el CLI `v2_219_dia_d_sim_walk_s21.py`, `dependencies.py`, `scans.py`, `operational_context.py` y `get_instrument_data_status.py` resuelven el calendario mediante `MarketCalendarCatalog`/resolver de manifiestos y no propagan `allow_legacy_calendar=True` en producción.
- Búsqueda global de `allow_legacy_calendar`: el único uso no-test con `True` está en `packages/py/application/src/bolsa_application/dia_d_sim_causality_audit.py`, arnés acotado de auditoría de causalidad usado por `scripts/sim_walk_causality_audit.py`. No es un punto de entrada de operación, ejecución de simulador, worker ni API; se documenta como excepción explícita y acotada de auditoría.
- Los tests que usan opt-in legacy son herméticos y sintéticos; no existen manifiestos de producción inventados en `config/market-calendars/` (solo `.gitkeep`).
- Suite A-07/F2: `198 passed` (superset de los 154 previos).

**Límite operativo**

La ausencia de manifiestos reales en `config/market-calendars/` implica que los flujos de producción que dependan de calendario fallan cerrado hasta que se provisione el manifiesto versionado correspondiente. Esto es el comportamiento requerido por A-07 y no autoriza operación real; Gate 0 continúa `BLOCKED`.

### 3.3 F3 / A-09 — Opinión diaria, persistencia, DTO, contrato y cockpit

**Veredicto independiente:** **PASS técnico (candidato a cierre). Sin cierre aplicado.**

**Cadena verificada extremo a extremo**

- **Migración:** `079_opinion_data_quality.py` tiene `down_revision="078_sector_obs_provenance"`, añade columna JSONB nullable `data_quality` a `instrument_daily_opinions` y define `downgrade` coherente; no rompe migraciones previas.
- **Modelo y repositorio:** `instrument_daily_opinion_repository.py` mapea el JSONB a diccionario o `None`; `upsert` incluye `data_quality` tanto en el `INSERT` como en el `ON CONFLICT DO UPDATE`, por lo que las actualizaciones no dejan valores obsoletos.
- **Servicio:** `DailyOpinionService` construye el contrato medido (`eod_bar`, `top`, `io_score`, `fa_score`, `ta_score`, `position_open`) o un contrato fail-closed explícito si falta medición; no inventa valores ni emite `null`.
- **DTO y rutas:** `InstrumentDailyOpinionDto.data_quality` es no nulo y pasa por `validated_data_quality_or_missing`; una fila histórica con `data_quality NULL` se publica como ausencia explícita `decision_quality_missing` (con bloqueo de nueva entrada), nunca como `null` ni con valores fabricados. Todas las rutas de `instrument_daily_opinions` (GET/POST/listado y consultas batch) construyen la respuesta mediante `to_instrument_daily_opinion_dto`; no hay otro serializador que exponga `data_quality` crudo.
- **Contrato publicado:** OpenAPI y `schema.d.ts` regenerados en temporal coinciden byte a byte (LF normalizado) con los versionados; `InstrumentDailyOpinionDto` y `DecisionExplainView` transportan el contrato.
- **Shared, cockpit y panel:** `packages/shared/src/instrument-daily-opinion.ts` y `decision-explain-view.ts` propagan `dataQuality`; `operativa-cockpit-card.tsx` pasa `opinion?.dataQuality` al panel; `decision-explain-panel.tsx` valida el contrato con `qualityContractSummary`/`presentQualityField` y un contrato manipulado se degrada a mensaje de contrato inválido sin mostrar valores falsos. Un contrato ausente se representa como ausencia explícita, no como `0`/vacío/unknown inventado.
- **Pruebas:** F3 Python `47 passed`; web dirigido `87 passed`; web completo `3096 passed`; shared `1041 passed | 1 todo`; typecheck shared y web en exit 0; contract check equivalente en temporal OK. Las pruebas cubren filas históricas NULL, contratos manipulados con recomputación de hash, consistencia de severidades/blocking, degradación fail-closed y propagación UI.

**Observaciones residuales**

- El tipo compartido admite `dataQuality?: … | null` por robustez defensiva, mientras el API siempre publica un objeto válido (ausente o medido); la UI maneja ambos casos fail-closed. No es defecto funcional.
- El atajo del validador para instancias `DataQualityContractDto` preconstruidas ya recogido en F1 aplica también al borde API, sin ruta alcanzable desde peticiones reales.

### 3.4 A-01 — Identidad y trazabilidad

**Veredicto independiente:** **INCONCLUSIVE / NO CERRADO.**

Las pruebas herméticas de A-01 pasan (`48 passed, 2 skipped`), pero la suite PostgreSQL aislada quedó `NOT_RUN` por ausencia de `AUTO_AUDIT_PG_DATABASE_URL`/`AUDIT_PG_DATABASE_URL`. No se convirtió `NOT_RUN` en `PASS` y no se usó la base operativa `bolsa_v1`. A-01 no es objeto de cierre en esta auditoría.

---

## 4. Hallazgos consolidados

| ID | Severidad | Ámbito | Descripción | Efecto en el dictamen |
|---|---|---|---|---|
| H-T1 | Media (trazabilidad de evidencia) | Campaña nueva | Los artefactos CLI embeben `code.sha=08925d4b` (pre-commit) y `dirty=true`; `baseline.json` declara `5639383f` limpio y no publica `dirtyDiffHash`. La re-ejecución en HEAD reproduce checks/report salvo `code.sha`; cambia el `evidenceHash`. | No bloquea funcionalmente A-02/A-07/A-09; la evidencia autoritativa es la re-ejecución independiente de esta auditoría. Recomendación: capturar artefactos post-commit o registrar huella de estado sucio en futuras campañas. |
| H-F1-01 | Baja (endurecimiento) | F1/A-02 | Copia superficial del contrato en `RiskDecision`; mutación externa posterior detectable y rechazada al validar, sin ruta de producción que la explote. | No bloquea; recomendación `deepcopy`. |
| H-F1-02 | Baja (endurecimiento) | F1/A-02 / F3/A-09 | Validador DTO devuelve instancia `DataQualityContractDto` preconstruida sin recomputar; no alcanzable por HTTP/BD reales. | No bloquea; recomendación revalidar siempre. |
| H-F1-03 | Baja/informativa | F1/A-02 | `_persist_gate_memory` guarda `policyGate` sin `riskEngine` anidado; el contrato sí está en `lineage.riskEngine` y `gate_evaluated`. | No bloquea; homogeneizar forma o documentar. |
| H-F2-01 | Informativa (excepción acotada) | F2/A-07 | Único `allow_legacy_calendar=True` no-test en `dia_d_sim_causality_audit.py` (arnés de auditoría). | No bloquea; no es entrada de producción. |
| H-A01 | Bloqueante solo para A-01 | A-01 | PostgreSQL aislado no disponible: `NOT_RUN`. | A-01 permanece INCONCLUSIVE / NO CERRADO. |

---

## 5. Veredicto independiente y gobernanza

| Requisito | Veredicto técnico independiente | Cierre formal |
|---|---|---|
| A-01 | INCONCLUSIVE / NO CERRADO | No aplicado |
| A-02 (F1) | PASS técnico independiente, candidato a cierre | No aplicado |
| A-07 (F2) | PASS técnico independiente, candidato a cierre | No aplicado |
| A-09 (F3) | PASS técnico independiente, candidato a cierre | No aplicado |

**Estado de gobernanza que se mantiene explícitamente sin cambios**

- Matriz maestra: `0/65` (ningún cierre aplicado).
- Gate 0 PIT histórico: `BLOCKED`.
- PR #132: no aprobada.
- Ruta A: aprobada; Ruta B: no autorizada.
- AUTO/PAPER: no autorizado; workers: `OFF`.
- Dinero real: no autorizado.
- A-01: sin cierre; PostgreSQL aislado sigue pendiente.
- Campañas previas y nueva: intactas; no se modificó la matriz maestra, el protocolo ni el plan.
- Único fichero creado en el repositorio: este informe.

---

## 6. Límites de la auditoría

- La auditoría es estática y de re-ejecución hermética sobre fixtures sintéticos (`SYNTHETIC_TECHNICAL`); no valida historia PIT real ni resultados económicos.
- No se ejecutó PostgreSQL aislado ni migraciones sobre base real; la cadena de migración 079 se verificó por inspección y por la suite de integración existente del repositorio.
- No se levantó la API ni el worker en un entorno real; se verificaron rutas, inyección de dependencias, contratos y pruebas unitarias/integración herméticas.
- La evidencia CLI de campaña está vinculada al baseline sucio `08925d4b` (ver H-T1); la re-ejecución independiente en `5639383f` confirma los mismos resultados funcionales y deja constancia de los hashes observados.

**Conclusión:** sobre el sujeto exacto `5639383fe8cea2b54e6354d9b4df5df2c6a9facc`, F1/F2/F3 superan la verificación independiente sin hallazgos bloqueantes. Se emite dictamen favorable a que A-02, A-07 y A-09 sean considerados candidatos a cierre por el verificador humano, sin que esta auditoría aplique cierre alguno ni altere la gobernanza vigente.
