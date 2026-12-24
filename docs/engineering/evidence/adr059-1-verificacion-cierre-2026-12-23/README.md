# ADR-059.1 — Verificación independiente y cierre de huecos — 2026-12-23

Contraste del [dictamen recibido](./dictamen-recibido.md) con el código, la batería y el replay.
El expediente previo [`adr059-1-alimentacion-diagnostico-2026-12-23`](../adr059-1-alimentacion-diagnostico-2026-12-23/) no se reescribió.

No se cambiaron umbrales 60/40, T1, pack, fórmulas ni estados de ADR-058. No hay hipótesis ni promoción. AUTO/PAPER/LIVE siguen apagados.
La migración `085_analysis_outcome_feed` no se aplicó en este ciclo. Persistencia local y código siguen siendo estados distintos.

## Constancia

| Comprobación | Resultado |
| --- | --- |
| Batería | [`pytest-results.txt`](./pytest-results.txt): **73 passed** |
| Goldens del pack | incluidos; el fichero de goldens sigue en 32 casos |
| Replay actual BBVA/SAN | [`diagnosis-bbva-san.json`](./diagnosis-bbva-san.json) · [`diagnosis-bbva.json`](./diagnosis-bbva.json) · [`diagnosis-san.json`](./diagnosis-san.json) |
| Reconstrucción temporal | [`reconstruccion-temporal.json`](./reconstruccion-temporal.json) · cortes `2025-04-02` y `2025-04-09` |
| Matriz de cobertura | [`matriz-cobertura-estados.json`](./matriz-cobertura-estados.json) |
| Head Alembic en código | `085_analysis_outcome_feed` |
| Persistencia local de `085` | No aplicada en este ciclo |
| AUTO / PAPER / LIVE | Siguen fuera |

## 1. Reconstrucción temporal

El diagnóstico corta por `diagnosisAsOf` con conocimiento de mercado: `asOfBarDate` y `resolvedBarDate`. No filtra por `updated_at` ni por `fedAt`.

Si una ficha pasó de EN CURSO a un desenlace, un corte anterior a la resolución la cuenta otra vez como EN CURSO y la deja en `openWindows`. `statusHistory` conserva la transición.

Prueba: `test_merge_then_as_of_reconstructs_open_window_without_using_updated_at`.

Replay BBVA: al `2025-04-02` la ficha `BBVA.MC-59-2025-04-02`, hoy OBJETIVO ALCANZADO, vuelve a EN CURSO. Al `2025-04-09`, `BBVA.MC-64-2025-04-09`, hoy INVALIDADO, sigue abierta. En SAN al `2025-04-09` quedan abiertas `SAN.MC-63-2025-04-08` y `SAN.MC-64-2025-04-09`, hoy invalidadas.

## 2. Idempotencia y correcciones

Reprocesar el mismo snapshot no duplica fila, identidad ni episodio.

Una ficha cerrada no se reescribe en silencio. Si cambia el estado o la evidencia de origen, se anexa una corrección con estado anterior, evidencia y la misma `identityKey`. El diagnóstico posterior usa el estado corregido.

Pruebas: `test_reprocess_does_not_duplicate_history_or_episodes`, `test_closed_outcome_correction_keeps_trace_and_identity`, `test_evidence_change_on_closed_card_is_not_dropped`, `test_feed_transition_keeps_history_and_does_not_rewrite_publication`.

El seguimiento de ADR-058 sigue sin reevaluar una ficha ya cerrada. La corrección queda definida en el ledger; no reescribe `publication`.

## 3. Independencia estadística

N bruto y episodios no solapados siguen separados. Cada cubo comparable (activo, horizonte, dirección, régimen y familia) expone ambos recuentos.

| Recuento al 2026-12-23 | BBVA | SAN |
| --- | ---: | ---: |
| Cerradas operables | 248 | 247 |
| Ventanas solapadas | 247 / 248 | 246 / 247 |
| Episodios no solapados | 21 | 21 |
| `independentObservations` | false | false |

N=248 no equivale a 248 observaciones independientes. El hit rate por episodio es un control conservador, no la tasa oficial de ADR-058 §16.

El replay de auditoría no conserva votos de familia ni barras para régimen; esos cubos siguen declarados como hueco. El ledger vivo sí los calcula al alimentar. La batería sintética sí cubre familia, régimen, dirección y horizonte.

## 4. Estados

EN CURSO no entra en la tasa de error. INCONCLUSIVE no se fuerza a acierto ni a fallo.

Una ventana remapeada por corte temporal permanece en `openWindows`. Un cierre sin fecha de resolución queda en `resolutionDateGaps` y no se mezcla con una ventana realmente abierta.

SAN al 2026-12-23 conserva 1 ventana abierta: `SAN.MC-324-2026-04-20`.

## Qué no se hizo

- Aplicar Alembic `085` en la base local
- ADR-059.2: hipótesis, selección de pack o cambio de parámetros
- Cambios de ADR-058
- Worker AUTO, PAPER o LIVE

## Siguiente

ADR-059.2 formulará hipótesis a partir de este diagnóstico. No modificará parámetros. Promoción solo por bucle B y ACK.

Antes de persistir el ledger en la base local: comprobar destino, `alembic_version`, precondiciones, backup y `downgrade` a `084`. Arrancar la API o los workers aplicaría `085` por `database_bootstrap`; ese arranque no forma parte de este cierre.
