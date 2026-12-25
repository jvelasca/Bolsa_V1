# Contraste del dictamen — arranque API y ledger — 2026-12-23

Contraste independiente entre el [dictamen recibido](./dictamen-recibido.md), el expediente [`arranque-api-ledger-2026-12-23`](../arranque-api-ledger-2026-12-23/README.md), la base viva `bolsa_v1` y el rastro de terminales de Vite.
El dictamen se conserva sin reescribir. Declaró valorar datos comunicados, sin inspección del expediente ni de la base. Esta revisión sí inspecciona ambos.
Los expedientes anteriores no se reescribieron. Sus huellas coinciden: [`expedientes-intactos.sha256.txt`](./expedientes-intactos.sha256.txt).

Este ciclo revalidó destino, revisión Alembic, ledger, fichas ADR-058, procesos y terminales de Vite.
No llamó a `GET` de ficha, outcomes ni diagnosis: esas rutas siguen fichas `in_progress` y reconstruyen el ledger ([`technical_analysis_service.py:147-187`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py) y `:221-244`).
No detuvo ni relanzó API, Vite, launcher, workers ni runner forward.
No alimentó el ledger. No abrió ADR-059.2. ADR-058 permanece congelado. AUTO/PAPER/LIVE siguen apagados.

## Estado operativo al contraste

| Estado | Valor |
| --- | --- |
| Persistencia | Aceptada. Alembic `085_analysis_outcome_feed` |
| Ledger vivo | 10 filas. Corte vivo idéntico al cierre del arranque |
| Fichas ADR-058 | 10. Identidad y `pub_md5` conservados |
| API | En marcha en `:8000` |
| Vite | En marcha en `:5173` |
| XTB | Parado. `:3002` libre |
| ADR-059.2 | Sin abrir |
| AUTO/PAPER/LIVE | Apagados |

## Constancia de esta revisión

| Comprobación | Resultado |
| --- | --- |
| Dictamen recibido | Conservado en [`dictamen-recibido.md`](./dictamen-recibido.md). No se reescribió |
| Destino y Alembic | [`destino-alembic-vivo.txt`](./destino-alembic-vivo.txt): `bolsa_v1` / usuario `bolsa` / puerto 5432 / `085_analysis_outcome_feed` |
| Recuento vivo | 197 instrumentos. 10 fichas. 10 filas de ledger. 0 propuestas |
| Fichas | [`fichas-vivo.txt`](./fichas-vivo.txt) · [`fichas-vivo.sha-lines.txt`](./fichas-vivo.sha-lines.txt): coinciden con [`fichas-cierre.sha-lines.txt`](../arranque-api-ledger-2026-12-23/fichas-cierre.sha-lines.txt) |
| Ledger | [`ledger-vivo.sha-lines.txt`](./ledger-vivo.sha-lines.txt): coincide con [`ledger-cierre.sha-lines.txt`](../arranque-api-ledger-2026-12-23/ledger-cierre.sha-lines.txt) |
| Procesos | [`cierre-procesos.txt`](./cierre-procesos.txt) · [`health-cierre.json`](./health-cierre.json): API y Vite en marcha. `:3002` libre. AUTO `worker_enabled=false`. `PAPER_D_EXECUTE` off. `activationAllowed=false` |
| Vite | [`vite-terminales.txt`](./vite-terminales.txt): parada a las 20:33:18; reaparición concurrente a las 20:33:35; relanzamiento autorizado a las 20:34:04 con puerto ocupado |
| Log de API | 15 llamadas `technical-analysis`, todas del ciclo controlado. Ninguna GET de ficha posterior |
| Expedientes previos | 86 ficheros previos más 33 ficheros del arranque; recálculo SHA-256 coincidente |

Revalidación viva: 2026-12-23T20:43:43+01:00.

## Tres planos

El dictamen pide distinguir tres planos. Esta revisión los deja separados.

1. **Integridad de datos.** Las 10 publicaciones conservan identidad y `pub_md5`. `outcome_md5` no cambió. El corte vivo coincide con el cierre del arranque.
2. **Resultado funcional.** El ledger pasó de 0 a 10 filas. Las 6 fichas `in_progress` se siguieron y siguen abiertas. La segunda pasada fue idempotente.
3. **Estabilidad del entorno.** Vite se detuvo y reapareció durante la ventana. El relanzamiento autorizado encontró el puerto ocupado. El ciclo de supervisión de procesos no quedó aislado.

La explicación de Vite aclara el relanzamiento. El ciclo de supervisión sigue sin considerarse completamente limpio.

## Dictamen contrastado

| Ámbito | Dictamen | Expediente / base viva | Veredicto de esta revisión |
| --- | --- | --- | --- |
| Persistencia y alimentación | PASS según evidencia comunicada | Ledger 0 → 10. Cierre, repetición y corte vivo con las mismas 10 huellas | Cumple. Esta revisión sí comprobó expediente y base |
| Ledger | 0 a 10 filas | Preflight 0. Cierre 10. Vivo 10 | Cumple |
| Integridad | Identidad y `pub_md5` de las 10 publicaciones | Baseline frente a cierre y frente al vivo: identidad y `pub_md5` intactos | Cumple |
| Seguimiento | GET controladas actualizaron las 6 `in_progress` sin cerrarlas | `updated_at` cambió en esas 6. Estado sigue `in_progress` | Cumple |
| Idempotencia | La segunda pasada no duplicó filas ni alteró publicaciones | [`ledger-post-feed.sha-lines.txt`](../arranque-api-ledger-2026-12-23/ledger-post-feed.sha-lines.txt), [`ledger-post-repeat.sha-lines.txt`](../arranque-api-ledger-2026-12-23/ledger-post-repeat.sha-lines.txt) y cierre coinciden | Cumple |
| Ausencia de cierres | `closedOperable=0` | [`scorecard.txt`](../arranque-api-ledger-2026-12-23/scorecard.txt). Diagnosis BBVA/SAN/AAPL `1d` con `closedOperable=0` | Cumple. Coherente con la falta de vela diaria posterior cerrada |
| Seguridad | `activationAllowed=false`; AUTO/PAPER/LIVE apagados; XTB parado | Health vivo: `worker_enabled=false`, `paperDExecuteEnv=false`, `activationAllowed=false`. `:3002` libre | Cumple |
| Alcance | Sin fichas nuevas ni propuestas de aprendizaje | 10 fichas. 0 propuestas. Diagnosis con `promotesImprovement=false` | Cumple |
| ADR-058 medición | Cerrada, con huecos residuales | Contrato congelado. Este ciclo no lo reabre | Cumple |
| ADR-059.1 | Funcionalidad verificada y primer ledger alimentado | 10 filas vivas, identidad e idempotencia | Cumple |
| Alimentación longitudinal | Iniciada; insuficiente para aprendizaje | 6 `in_progress`, 2 `neutral`, 2 `unmeasured`. Sin desenlaces operables cerrados | Cumple |
| Mejora de la estrategia | No demostrada | 0 propuestas. Diagnosis sin promoción | Cumple |
| ADR-059.2 | Sigue cerrado | Este ciclo no lo abre | Cumple el alcance |
| Promoción o activación | No autorizada | `activationAllowed=false` | Cumple |
| Vite | Incidencia pendiente de explicación | Terminales: reaparición concurrente a las 20:33:35; puerto ocupado a las 20:34:04 | El relanzamiento queda explicado. La supervisión del ciclo no queda limpia |

**Veredicto:** el dictamen acierta en el avance y en el límite. Hay diez registros vivos, con identidad preservada e idempotencia observada, revalidados ahora en la base. Diez filas no son diez observaciones independientes. El seguimiento de fichas abiertas no es aprendizaje. ADR-059.2 permanece cerrado.

## 1. Expediente del arranque

El preflight dejó ledger 0 y 10 fichas. El cierre dejó 10 filas.
Las huellas de ledger tras la primera pasada, la repetición y el cierre son idénticas.
Las 10 fichas conservan `id`, instrumento, timeframe, as-of, motor, estado y `pub_md5`.
Solo cambió `updated_at` de las 6 fichas `in_progress`, por el seguimiento.
Estados al cierre y al vivo: `in_progress` 6 · `neutral` 2 · `unmeasured` 2.

Outcomes documentados: BBVA `1d` n=5 · BBVA `1wk` n=2 · SAN `1d` n=2 · AAPL `1d` n=1.
Las diagnosis guardadas declaran `modifiesPublication=false`, `modifiesThresholds=false`, `promotesImprovement=false` y `activationAllowed=false`.

## 2. Base viva

La consulta de las 20:43 confirma el mismo corte que el cierre del arranque:
`bolsa_v1` / `085` / 10 fichas / 10 filas / 0 propuestas.
Las huellas vivas de fichas y ledger coinciden línea a línea con el cierre.
No hay deriva posterior. No hizo falta alimentar de nuevo.

Hay 5 sesiones idle del pool de la API. Eso es coherente con la API en marcha. Esta captura no abrió ficha.

## 3. Procesos

Al contraste: API en 8000, Vite en 5173, Postgres en 5432, `:3002` libre.
Launcher, workers, runner forward y mock XTB ausentes.
`BolsaV1_WindowForward` en Ready.
La UI, con Vite y API en marcha, sigue llamando a rutas de lectura y a `PUT` de workspace y `core-r`. Esas rutas no reconstruyen el ledger. El log de la API no registra GET de ficha posteriores al ciclo controlado.

## 4. Incidencia de Vite

[`vite-terminales.txt`](./vite-terminales.txt) deja el rastro:

- El Vite original terminó a las `2026-12-23T19:33:18.700Z`.
- Otra sesión del workspace relanzó `pnpm --filter @bolsa/web dev` a las `19:33:35.984Z`, antes de las GET controladas.
- El relanzamiento autorizado a las `19:34:04` falló: `Port 5173 is already in use`.

El dictamen pedía conservar la incidencia y dejarla pendiente de explicación. El relanzamiento concurrente queda identificado. La supervisión de procesos del arranque no quedó aislada: Vite estaba en marcha durante las GET controladas, y la UI llamó a rutas ajenas al ciclo.

Esa aclaración no abre ADR-059.2. El recorte de hipótesis sigue cerrado por falta de desenlaces cerrados suficientes.

## 5. Independencia de las diez filas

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
- Reescribir expedientes previos, incluido el arranque y el dictamen recibido
- Commit

## Gobernanza

- ADR-058: congelado; las 10 publicaciones conservan identidad y contenido
- ADR-059.1: ledger vivo alimentado con 10 filas; diagnosis reproducible; corte vivo revalidado
- Alembic 085: vigente
- Persistencia: aceptada
- API: en marcha
- Vite: en marcha
- XTB: parado
- ADR-059.2: sin abrir
- Bucle B: único camino de promoción
- AUTO/PAPER/LIVE: apagados

## Siguiente

Contraste independiente del dictamen de arranque cerrado.
Alimentación longitudinal viva iniciada. El ledger ya no está vacío.
Las 6 fichas `in_progress` siguen abiertas: aún no hay una población de desenlaces cerrados suficiente para hipótesis.
El siguiente GET de ficha, cuando exista autorización, espera desenlaces reales y temporalmente válidos. No se fuerzan cierres. Seguimiento no es aprendizaje.
ADR-059.2 permanece sin abrir.
No se optimiza.
