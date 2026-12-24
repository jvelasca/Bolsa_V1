# Revalidación adicional del cierre — arranque API y ledger — 2026-12-23

Contraste de solo lectura entre el [dictamen recibido](./dictamen-recibido.md), la [referencia de cierre consolidada](../dictamen-consolidado-arranque-api-ledger-2026-12-23/README.md), la [confirmación de las 22:48](../dictamen-final-arranque-api-ledger-2026-12-23/README.md), el [contraste de las 20:43](../dictamen-arranque-api-ledger-2026-12-23/README.md), el expediente original [`arranque-api-ledger-2026-12-23`](../arranque-api-ledger-2026-12-23/README.md) y la base viva `bolsa_v1`.
El dictamen se conserva sin reescribir.
El expediente consolidado permanece la referencia de cierre. El expediente final de las 22:48 permanece la confirmación posterior. El original, el contraste de las 20:43, la consolidación de las 20:47 y el cierre de las 22:48 permanecen intactos. Sus huellas coinciden: [`expedientes-intactos.sha256.txt`](./expedientes-intactos.sha256.txt).

Este ciclo revalidó destino, revisión Alembic, ledger, fichas ADR-058, procesos, log de API y terminales de Vite.
No llamó a `GET` de ficha, outcomes ni diagnosis: esas rutas siguen fichas `in_progress` y reconstruyen el ledger ([`technical_analysis_service.py:147-187`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py) y `:221-244`).
No detuvo ni relanzó API, Vite, launcher, workers ni runner forward.
No alimentó el ledger. No abrió ADR-059.2. ADR-058 permanece congelado. AUTO/PAPER/LIVE siguen apagados.
Este cierre no autoriza detener, reiniciar ni modificar el estado de API o Vite.

## Estado operativo al cierre de esta revalidación

| Estado | Valor |
| --- | --- |
| Persistencia | Aceptada. Alembic `085_analysis_outcome_feed` |
| Ledger vivo | 10 filas. Corte vivo idéntico al cierre del arranque, a las 20:43, a las 20:47 y a las 22:48 |
| Fichas ADR-058 | 10. Identidad y `pub_md5` conservados |
| API | En marcha en `:8000`. PID `27948`, el mismo que a las 22:48 |
| Vite | En marcha en `:5173`. PID `12724`. El PID de las 22:48 era `10800` |
| XTB | Parado. `:3002` libre |
| ADR-059.2 | Cerrado |
| AUTO/PAPER/LIVE | Apagados |

## Constancia de esta revisión

| Comprobación | Resultado |
| --- | --- |
| Dictamen recibido | Conservado en [`dictamen-recibido.md`](./dictamen-recibido.md). No se reescribió |
| Destino y Alembic | [`destino-alembic-vivo.txt`](./destino-alembic-vivo.txt): `bolsa_v1` / usuario `bolsa` / puerto 5432 / `085_analysis_outcome_feed` |
| Recuento vivo | 197 instrumentos. 10 fichas. 10 filas de ledger. 0 propuestas |
| Fichas | [`fichas-vivo.txt`](./fichas-vivo.txt) · [`fichas-vivo.sha-lines.txt`](./fichas-vivo.sha-lines.txt): coinciden con el [cierre del arranque](../arranque-api-ledger-2026-12-23/fichas-cierre.sha-lines.txt), con el [corte de las 20:43](../dictamen-arranque-api-ledger-2026-12-23/fichas-vivo.sha-lines.txt), con el [corte de las 20:47](../dictamen-consolidado-arranque-api-ledger-2026-12-23/fichas-vivo.sha-lines.txt) y con el [corte de las 22:48](../dictamen-final-arranque-api-ledger-2026-12-23/fichas-vivo.sha-lines.txt) |
| Ledger | [`ledger-vivo.sha-lines.txt`](./ledger-vivo.sha-lines.txt): coincide con el [cierre del arranque](../arranque-api-ledger-2026-12-23/ledger-cierre.sha-lines.txt), con el [corte de las 20:43](../dictamen-arranque-api-ledger-2026-12-23/ledger-vivo.sha-lines.txt), con el [corte de las 20:47](../dictamen-consolidado-arranque-api-ledger-2026-12-23/ledger-vivo.sha-lines.txt) y con el [corte de las 22:48](../dictamen-final-arranque-api-ledger-2026-12-23/ledger-vivo.sha-lines.txt) |
| Procesos | [`cierre-procesos.txt`](./cierre-procesos.txt) · [`health-cierre.json`](./health-cierre.json): API y Vite en marcha. `:3002` libre. AUTO `worker_enabled=false`. `PAPER_D_EXECUTE` off. `activationAllowed=false` |
| Vite | [`vite-terminales.txt`](./vite-terminales.txt): incidencia original de las 20:33 explicada. Rebote posterior a las 22:48 documentado |
| Log de API | [`technical-analysis-log.txt`](./technical-analysis-log.txt): 15 llamadas `technical-analysis`, todas del ciclo controlado. Ninguna GET de ficha posterior |
| Expedientes previos | 140 ficheros del cierre de las 22:48 más 11 ficheros de ese expediente; recálculo SHA-256 coincidente |

Revalidación viva: 2026-12-23T22:54:04+01:00. Recaptura de huellas a las 22:54:06+01:00.

## Cadena de evidencia

1. Expediente original del arranque: GET controladas y ledger de 0 a 10 filas.
2. Contraste de las 20:43: revalidación de solo lectura.
3. Expediente consolidado de las 20:47: referencia principal de cierre.
4. Expediente final de las 22:48: confirmación posterior, con 140 huellas SHA-256.
5. Esta revalidación: corte adicional, sin reescribir los anteriores.

## Tres planos

El dictamen pide registrar esta revalidación sin cambios de estado técnico ni operativo. Esta revisión separa los tres planos y deja escrita la observación de proceso posterior a las 22:48.

1. **Integridad de datos.** PASS. Las 10 publicaciones conservan identidad y `pub_md5`. Las huellas vivas de fichas y ledger coinciden con el cierre del arranque, con las 20:43, con las 20:47 y con las 22:48. Las 140 huellas SHA-256 del cierre de las 22:48 siguen coincidentes; este ciclo añade las 11 del expediente final, también intacto.
2. **Resultado funcional.** PASS. El ledger sigue en 10 filas. Las 6 fichas `in_progress` siguen abiertas. Hay 0 propuestas. El scorecard y las diagnosis ya guardadas dejan `closedOperable=0`.
3. **Entorno operativo.** API y Vite siguen en marcha. La incidencia original de Vite permanece explicada y la supervisión del arranque sigue sin aislamiento completo. Después de las 22:48 el proceso Vite cambió: el terminal `946575` terminó a las 22:51:49+01:00; `946576` rearrancó y falló; `946577` está vigente desde las 22:52:38+01:00. Esa observación se documenta. No se convierte en PASS de supervisión.

El dictamen declara ausencia de cambios operativos. El corte de datos y el estado de puertos coinciden con esa declaración: API en `:8000`, Vite en `:5173`, `:3002` libre. La identidad del proceso Vite vigente es distinta de la capturada a las 22:48.

## Dictamen contrastado

| Ámbito | Dictamen | Expediente / base viva | Veredicto de esta revisión |
| --- | --- | --- | --- |
| Integridad de datos | 140 huellas SHA-256 coincidentes | Recálculo de esas 140 huellas: 0 diferencias. Se añaden las 11 del expediente de las 22:48, intactas | Cumple |
| Referencia de cierre | Expediente consolidado de las 20:47 | Ese expediente permanece intacto. Este ciclo no lo reescribe | Cumple |
| Confirmación previa | Expediente final de las 22:48, sin reescribir los anteriores | El expediente de las 22:48 permanece intacto | Cumple |
| Resultado funcional | 10 filas, 10 fichas, 6 `in_progress`, 0 propuestas, `closedOperable=0` | 10 filas. 10 fichas. 6 `in_progress`. 0 propuestas. Scorecard y diagnosis guardadas con `closedOperable=0` | Cumple |
| Publicaciones | Identidades y `pub_md5` conservados | Huellas vivas de fichas idénticas a los cuatro cortes | Cumple |
| Trazabilidad | Exactamente 15 llamadas `technical-analysis`; ninguna GET de ficha en la revisión de las 22:48 | El log 215403 conserva exactamente esas 15 llamadas. Esta revalidación no llamó a ficha | Cumple |
| Entorno operativo | Sin cambios de estado técnico ni operativo. Incidencia de Vite explicada; aislamiento incompleto conservado | Datos y puertos coinciden. Vite vigente es otro proceso, rearrancado después de las 22:48 | El corte de datos y de puertos cumple. El rebote de Vite queda documentado. La supervisión sigue sin aislamiento completo |
| Persistencia y alimentación | Acreditadas | Ledger 10 filas. Huellas idénticas a los cuatro cortes | Cumple |
| Aprendizaje | No demostrado | 6 `in_progress`. Sin desenlaces operables cerrados | Cumple |
| Mejora de estrategia | No demostrada | 0 propuestas. Diagnosis guardadas con `promotesImprovement=false` | Cumple |
| ADR-059.2 | Continúa cerrado | No hay evidencia suficiente para abrir esa fase | Cumple el alcance |
| Seguridad | Sin autorización para AUTO/PAPER/LIVE | Health vivo: `worker_enabled=false`, `paperDExecuteEnv=false`, `activationAllowed=false`. `:3002` libre | Cumple |

**Veredicto de esta revalidación:** PASS de persistencia y alimentación; supervisión operativa parcialmente no aislada; aprendizaje y mejora no demostrados.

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

El dictamen nombra el expediente consolidado de las 20:47 como referencia principal de cierre y el expediente final de las 22:48 como confirmación posterior.
Este ciclo no reescribe ninguno de los cortes anteriores. Deja esta revalidación como evidencia adicional.

Las diagnosis guardadas del arranque declaran `modifiesPublication=false`, `modifiesThresholds=false`, `promotesImprovement=false` y `activationAllowed=false`. `closedOperable=0` en BBVA, SAN y AAPL.

## 2. Base viva

La consulta de las 22:54 confirma el mismo corte que el cierre del arranque, las 20:43, las 20:47 y las 22:48:
`bolsa_v1` / `085` / 10 fichas / 10 filas / 0 propuestas.
Las huellas vivas de fichas y ledger coinciden línea a línea con los cuatro cortes.
No hay deriva de datos posterior. No hizo falta alimentar de nuevo.

Estados al vivo: `in_progress` 6 · `neutral` 2 · `unmeasured` 2.
Hay 5 sesiones idle del pool de la API. Eso es coherente con la API en marcha. Esta captura no abrió ficha.

## 3. Procesos

Al cierre de esta revalidación: API en 8000 (PID 27948), Vite en 5173 (PID 12724), Postgres en 5432, `:3002` libre.
Launcher, workers, runner forward y mock XTB ausentes.
`BolsaV1_WindowForward` en Ready.
La UI, con Vite y API en marcha, sigue llamando a rutas de lectura. El log de la API autorizada no registra GET de ficha posteriores al ciclo controlado.

API y Vite siguen en marcha. Este ciclo no los detiene, no los reinicia y no modifica su estado.

## 4. Incidencia de Vite

[`vite-terminales.txt`](./vite-terminales.txt) deja el rastro:

- El Vite original terminó a las `2026-12-23T19:33:18.700Z`.
- Otra sesión del workspace relanzó `pnpm --filter @bolsa/web dev` a las `19:33:35.984Z`, antes de las GET controladas.
- El relanzamiento autorizado a las `19:34:04` falló: `Port 5173 is already in use`.
- El Vite concurrente de las 20:33:35 terminó a las `21:51:49.196Z`, después del cierre de las 22:48.
- Un rearranque a las `21:52:03.040Z` llegó a `ready` y terminó a las `21:52:25.891Z`.
- El rearranque vigente empezó a las `21:52:38.441Z` y figura `running`. Vite responde `200` en `:5173`.

La reaparición concurrente de las 20:33 queda identificada. El rebote posterior a las 22:48 también queda identificado. La supervisión de procesos sigue sin aislamiento completo.

Esa aclaración no abre ADR-059.2.

## 5. Log de API

[`technical-analysis-log.txt`](./technical-analysis-log.txt) conserva exactamente 15 llamadas `technical-analysis` en el terminal 215403:

- 8 GET de ficha
- 4 GET de outcomes
- 3 GET de diagnosis

Todas corresponden a BBVA, SAN y AAPL del ciclo controlado. El contraste de las 20:43, la consolidación de las 20:47, el cierre de las 22:48 y esta revalidación no añadieron llamadas a esas rutas.

El terminal 2 conserva una traza histórica `GET .../technical-analysis?timeframe=1d` con `404`, junto a recargas de Vite a las 13:29. Esa traza no figura en el log 215403. El corte vivo de fichas y ledger coincide con las 22:48.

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
- Reescribir expedientes previos, incluido el arranque, el contraste de las 20:43, la consolidación de las 20:47, el cierre de las 22:48 y el dictamen recibido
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

Revalidación adicional del cierre documental, con la salvedad de supervisión no aislada.
El expediente consolidado de las 20:47 permanece la referencia de cierre.
El expediente de las 22:48 permanece la confirmación posterior.
Alimentar y observar no equivale a aprender. Aprender no equivale a demostrar mejora. Demostrar mejora tampoco autoriza por sí solo la activación.
Las 6 fichas `in_progress` siguen abiertas: aún no hay una población de desenlaces cerrados suficiente para hipótesis.
El siguiente GET de ficha, cuando exista autorización, espera desenlaces reales y temporalmente válidos. No se fuerzan cierres. Seguimiento no es aprendizaje.
ADR-059.2 permanece cerrado.
No se optimiza.
API y Vite permanecen en marcha.
