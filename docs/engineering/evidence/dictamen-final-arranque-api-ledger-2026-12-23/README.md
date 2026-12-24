# Cierre final del dictamen — arranque API y ledger — 2026-12-23

Contraste de solo lectura entre el [dictamen recibido](./dictamen-recibido.md), la [referencia de cierre consolidada](../dictamen-consolidado-arranque-api-ledger-2026-12-23/README.md), el [contraste de las 20:43](../dictamen-arranque-api-ledger-2026-12-23/README.md), el expediente original [`arranque-api-ledger-2026-12-23`](../arranque-api-ledger-2026-12-23/README.md) y la base viva `bolsa_v1`.
El dictamen se conserva sin reescribir.
El expediente consolidado permanece la referencia de cierre. El expediente original, el contraste de las 20:43 y la consolidación de las 20:47 permanecen intactos. Sus huellas coinciden: [`expedientes-intactos.sha256.txt`](./expedientes-intactos.sha256.txt).

Este ciclo revalidó destino, revisión Alembic, ledger, fichas ADR-058, procesos, log de API y terminales de Vite.
No llamó a `GET` de ficha, outcomes ni diagnosis: esas rutas siguen fichas `in_progress` y reconstruyen el ledger ([`technical_analysis_service.py:147-187`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py) y `:221-244`).
No detuvo ni relanzó API, Vite, launcher, workers ni runner forward.
No alimentó el ledger. No abrió ADR-059.2. ADR-058 permanece congelado. AUTO/PAPER/LIVE siguen apagados.
Este cierre no autoriza detener, reiniciar ni modificar el estado de API o Vite.

## Estado operativo al cierre final

| Estado | Valor |
| --- | --- |
| Persistencia | Aceptada. Alembic `085_analysis_outcome_feed` |
| Ledger vivo | 10 filas. Corte vivo idéntico al cierre del arranque, al contraste de las 20:43 y a la consolidación de las 20:47 |
| Fichas ADR-058 | 10. Identidad y `pub_md5` conservados |
| API | En marcha en `:8000` |
| Vite | En marcha en `:5173` |
| XTB | Parado. `:3002` libre |
| ADR-059.2 | Cerrado |
| AUTO/PAPER/LIVE | Apagados |

## Constancia de esta revisión

| Comprobación | Resultado |
| --- | --- |
| Dictamen recibido | Conservado en [`dictamen-recibido.md`](./dictamen-recibido.md). No se reescribió |
| Destino y Alembic | [`destino-alembic-vivo.txt`](./destino-alembic-vivo.txt): `bolsa_v1` / usuario `bolsa` / puerto 5432 / `085_analysis_outcome_feed` |
| Recuento vivo | 197 instrumentos. 10 fichas. 10 filas de ledger. 0 propuestas |
| Fichas | [`fichas-vivo.txt`](./fichas-vivo.txt) · [`fichas-vivo.sha-lines.txt`](./fichas-vivo.sha-lines.txt): coinciden con el [cierre del arranque](../arranque-api-ledger-2026-12-23/fichas-cierre.sha-lines.txt), con el [corte de las 20:43](../dictamen-arranque-api-ledger-2026-12-23/fichas-vivo.sha-lines.txt) y con el [corte de las 20:47](../dictamen-consolidado-arranque-api-ledger-2026-12-23/fichas-vivo.sha-lines.txt) |
| Ledger | [`ledger-vivo.sha-lines.txt`](./ledger-vivo.sha-lines.txt): coincide con el [cierre del arranque](../arranque-api-ledger-2026-12-23/ledger-cierre.sha-lines.txt), con el [corte de las 20:43](../dictamen-arranque-api-ledger-2026-12-23/ledger-vivo.sha-lines.txt) y con el [corte de las 20:47](../dictamen-consolidado-arranque-api-ledger-2026-12-23/ledger-vivo.sha-lines.txt) |
| Procesos | [`cierre-procesos.txt`](./cierre-procesos.txt) · [`health-cierre.json`](./health-cierre.json): API y Vite en marcha. `:3002` libre. AUTO `worker_enabled=false`. `PAPER_D_EXECUTE` off. `activationAllowed=false` |
| Vite | [`vite-terminales.txt`](./vite-terminales.txt): parada a las 20:33:18; reaparición concurrente a las 20:33:35; relanzamiento autorizado a las 20:34:04 con puerto ocupado |
| Log de API | [`technical-analysis-log.txt`](./technical-analysis-log.txt): 15 llamadas `technical-analysis`, todas del ciclo controlado. Ninguna GET de ficha posterior |
| Expedientes previos | 129 ficheros de la consolidación de las 20:47 más 11 ficheros de ese expediente; recálculo SHA-256 coincidente |

Revalidación viva: 2026-12-23T22:48:35+01:00. Recaptura de huellas a las 22:48:38+01:00.

## Tres planos

El dictamen pide distinguir tres planos. Esta revisión los deja separados.

1. **Integridad de datos.** PASS. Las 10 publicaciones conservan identidad y `pub_md5`. Las huellas vivas de fichas y ledger coinciden con el cierre del arranque, con las 20:43 y con las 20:47. Las 129 huellas SHA-256 de la consolidación siguen coincidentes; este ciclo añade las 11 del expediente consolidado, también intacto.
2. **Resultado funcional.** PASS. El ledger sigue en 10 filas. Las 6 fichas `in_progress` siguen abiertas. Hay 0 propuestas. El scorecard y las diagnosis ya guardadas dejan `closedOperable=0`.
3. **Entorno operativo.** Incidencia explicada. Vite fue relanzado por otra sesión. La supervisión del ciclo no estuvo aislada. Esa salvedad permanece explícita.

La explicación de Vite aclara el relanzamiento. El ciclo de supervisión sigue sin considerarse completamente aislado. La incidencia no se convierte en un PASS de supervisión.

## Dictamen contrastado

| Ámbito | Dictamen | Expediente / base viva | Veredicto de esta revisión |
| --- | --- | --- | --- |
| Integridad de datos | PASS en tres cortes: cierre, 20:43 y 20:47. 129 huellas SHA-256 | Fichas y ledger vivos coinciden línea a línea con los tres cortes. 129 huellas de la consolidación y 11 del expediente consolidado coinciden | Cumple |
| Resultado funcional | PASS. 10 filas, 6 fichas abiertas, 0 propuestas, `closedOperable=0` | 10 filas. 6 `in_progress`. 0 propuestas. Scorecard y diagnosis guardadas con `closedOperable=0` | Cumple |
| Entorno operativo | Incidencia explicada; aislamiento incompleto por la sesión concurrente que relanzó Vite | Terminales: reaparición concurrente a las 20:33:35; puerto ocupado a las 20:34:04 | Cumple el dictamen. La supervisión sigue sin aislamiento completo |
| Trazabilidad | Exactamente 15 llamadas `technical-analysis` del ciclo controlado; la revalidación no generó GET de ficha | El log actual conserva exactamente esas 15 llamadas. Este cierre no llamó a ficha | Cumple |
| Seguridad | `activationAllowed=false`; AUTO/PAPER/LIVE apagados; XTB parado; `:3002` libre | Health vivo: `worker_enabled=false`, `paperDExecuteEnv=false`, `activationAllowed=false`. `:3002` libre | Cumple |
| ADR-058 medición | Cerrada, con huecos residuales identificados | Contrato congelado. Este ciclo no lo reabre | Cumple |
| ADR-059.1 | Alimentación y diagnóstico funcionando y contrastados | 10 filas vivas, identidad e idempotencia revalidadas | Cumple |
| ADR-059 aprendizaje | No demostrado | 6 `in_progress`. Sin desenlaces operables cerrados | Cumple |
| Mejora de estrategia | No demostrada | 0 propuestas. Diagnosis guardadas con `promotesImprovement=false` | Cumple |
| ADR-059.2 | Cerrado | No hay evidencia suficiente para abrir esa fase | Cumple el alcance |

**Veredicto final:** PASS de persistencia y alimentación; supervisión operativa parcialmente no aislada; aprendizaje y mejora no demostrados.

La distinción importante queda preservada: la persistencia y la alimentación están acreditadas; el aprendizaje y la mejora todavía no.

## Hitos

| Hito | Estado |
| --- | --- |
| ADR-058 — medición | Cerrada, con huecos residuales identificados |
| ADR-059.1 — alimentación y diagnóstico | Funcionando y contrastados |
| ADR-059 — aprendizaje | No demostrado |
| Mejora de estrategia | No demostrada |
| ADR-059.2 | Cerrado |

## 1. Referencia de cierre y expedientes previos

El dictamen nombra el expediente consolidado como referencia de cierre.
El expediente original documentó el arranque autorizado, las GET controladas y el paso del ledger de 0 a 10 filas.
El contraste de las 20:43 revalidó ese corte en solo lectura, sin GET de ficha, y dejó la incidencia de Vite explicada.
La consolidación de las 20:47 contrastó esos dos cortes con la base viva y dejó el ciclo documental cerrado, con la salvedad de supervisión no aislada.
Este cierre no reescribe ninguno de los tres. Conserva el expediente consolidado como referencia y deja este dictamen final como contraste adicional.

Las diagnosis guardadas del arranque declaran `modifiesPublication=false`, `modifiesThresholds=false`, `promotesImprovement=false` y `activationAllowed=false`. `closedOperable=0` en BBVA, SAN y AAPL.

## 2. Base viva

La consulta de las 22:48 confirma el mismo corte que el cierre del arranque, las 20:43 y las 20:47:
`bolsa_v1` / `085` / 10 fichas / 10 filas / 0 propuestas.
Las huellas vivas de fichas y ledger coinciden línea a línea con los tres cortes.
No hay deriva posterior. No hizo falta alimentar de nuevo.

Estados al vivo: `in_progress` 6 · `neutral` 2 · `unmeasured` 2.
Hay 5 sesiones del pool de la API: 4 idle y 1 idle in transaction. Eso es coherente con la API en marcha. Esta captura no abrió ficha.

## 3. Procesos

Al cierre final: API en 8000, Vite en 5173, Postgres en 5432, `:3002` libre.
Launcher, workers, runner forward y mock XTB ausentes.
`BolsaV1_WindowForward` en Ready.
La UI, con Vite y API en marcha, sigue llamando a rutas de lectura. El log de la API no registra GET de ficha posteriores al ciclo controlado.

API y Vite siguen en marcha. Este cierre no los detiene, no los reinicia y no modifica su estado.

## 4. Incidencia de Vite

[`vite-terminales.txt`](./vite-terminales.txt) deja el rastro:

- El Vite original terminó a las `2026-12-23T19:33:18.700Z`.
- Otra sesión del workspace relanzó `pnpm --filter @bolsa/web dev` a las `19:33:35.984Z`, antes de las GET controladas.
- El relanzamiento autorizado a las `19:34:04` falló: `Port 5173 is already in use`.

La reaparición concurrente queda identificada. La supervisión de procesos del arranque no quedó aislada: Vite estaba en marcha durante las GET controladas, y la UI llamó a rutas ajenas al ciclo.

Esa aclaración no abre ADR-059.2.

## 5. Log de API

[`technical-analysis-log.txt`](./technical-analysis-log.txt) conserva exactamente 15 llamadas `technical-analysis`:

- 8 GET de ficha
- 4 GET de outcomes
- 3 GET de diagnosis

Todas corresponden a BBVA, SAN y AAPL del ciclo controlado. El contraste de las 20:43, la consolidación de las 20:47 y este cierre no añadieron llamadas a esas rutas.

## 6. Independencia de las diez filas

Las 10 filas cubren 10 fichas, no 10 episodios independientes.
Hay 5 fichas BBVA `1d` `in_progress` y 2 fichas BBVA `1wk` `unmeasured` del mismo valor.
SAN `1d` aporta 2 NEUTRO. AAPL `1d` aporta 1 ventana abierta.
N bruto y observaciones independientes siguen siendo lecturas distintas. El aprendizaje no se evalúa con este primer corte.

## Qué no se hizo

- GET de ficha, outcomes o diagnosis
- Detener o relanzar API, Vite, launcher, workers o runner forward
- Alimentar de nuevo el ledger
- Abrir ADR-059.2, formular hipótesis o cambiar parámetros
- Cambios de ADR-058
- AUTO, PAPER o LIVE
- Reescribir expedientes previos, incluido el arranque, el contraste de las 20:43, la consolidación de las 20:47 y el dictamen anterior
- Commit

## Gobernanza

- ADR-058: congelado; medición cerrada, con huecos residuales; las 10 publicaciones conservan identidad y contenido
- ADR-059.1: alimentación y diagnóstico funcionando; persistencia contrastada
- Alembic 085: vigente
- Persistencia: aceptada
- API: en marcha
- Vite: en marcha
- XTB: parado
- Aprendizaje: no demostrado
- Mejora de estrategia: no demostrada
- ADR-059.2: cerrado
- Bucle B: único camino de promoción
- AUTO/PAPER/LIVE: apagados

## Siguiente

Ciclo de arranque y contraste cerrado documentalmente, con la salvedad de supervisión no aislada.
El expediente consolidado permanece la referencia de cierre.
Alimentar y observar no equivale a aprender. Aprender no equivale a demostrar mejora. Demostrar mejora tampoco autoriza por sí solo la activación.
Las 6 fichas `in_progress` siguen abiertas: aún no hay una población de desenlaces cerrados suficiente para hipótesis.
El siguiente GET de ficha, cuando exista autorización, espera desenlaces reales y temporalmente válidos. No se fuerzan cierres. Seguimiento no es aprendizaje.
ADR-059.2 permanece cerrado.
No se optimiza.
API y Vite permanecen en marcha.
