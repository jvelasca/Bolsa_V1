# Consolidación del cierre — Alembic 085 — 2026-12-23

Contraste de solo lectura entre el [dictamen recibido](./dictamen-recibido.md), la base `bolsa_v1` y el [cierre del dictamen de aplicación](../dictamen-cierre-aplicacion-alembic-085-2026-12-23/).
El dictamen se conserva sin reescribir.
Los expedientes anteriores no se reescribieron. Sus huellas coinciden: [`expedientes-intactos.sha256.txt`](./expedientes-intactos.sha256.txt).

Este ciclo revalidó destino, copia post-freeze, revisión Alembic, ledger, fichas ADR-058 y procesos.
No arrancó API, launcher, workers ni runner forward.
No detuvo Vite. No alimentó el ledger. No abrió ADR-059.2. ADR-058 permanece congelado. AUTO/PAPER/LIVE siguen apagados.
La [solicitud de arranque](../dictamen-aplicacion-alembic-085-2026-12-23/solicitud-autorizacion-arranque.md) no concede el arranque y no sustituye una autorización expresa.

## Estado operativo al cierre

| Estado | Valor |
| --- | --- |
| Persistencia | Aceptada |
| Arranque | Sin permiso concedido |

## Constancia de esta revisión

| Comprobación | Resultado |
| --- | --- |
| Dictamen recibido | Conservado en [`dictamen-recibido.md`](./dictamen-recibido.md). No se reescribió |
| Destino y Alembic | [`destino-alembic-vivo.txt`](./destino-alembic-vivo.txt): `bolsa_v1` / usuario `bolsa` / puerto 5432 / `085_analysis_outcome_feed` |
| Copia post-freeze | [`copia-post-freeze-sha256.txt`](./copia-post-freeze-sha256.txt): SHA-256 `c3ac15178a50479cd37cd7f6d73883d1613a67051562808e1a0363ae1a9aaeee`; 275342590 bytes; sidecar coincide |
| Ledger | [`ledger-estructura-vivo.txt`](./ledger-estructura-vivo.txt): PK, unique, índice `analysis_outcome_feed_instrument_tf_asof_idx` y 2 FKs. 0 filas |
| Fichas | [`fichas-vivo.txt`](./fichas-vivo.txt) · [`fichas-contraste.txt`](./fichas-contraste.txt): el corte vivo coincide con el post-upgrade, con el dictamen de aplicación y con el cierre de las 20:00 |
| Procesos | [`cierre-procesos.txt`](./cierre-procesos.txt): ningún consumidor de `bolsa_v1`. Puertos 8000 y 3002 libres. Vite sigue en 5173 y reintenta `:8000`. `BolsaV1_WindowForward` en Ready |
| Recuentos | 197 instrumentos, 10 fichas, ledger vacío |
| Expedientes previos | 50 ficheros; recálculo SHA-256 coincidente |
| Solicitud de arranque | Sigue sin concesión. Este ciclo no la concede |

Revalidación viva: 2026-12-23T20:05:54+01:00. Rechequeo a las 20:06:12+01:00: consumidores 0, `:8000` y `:3002` libres, ledger 0, 10 fichas, revisión `085_analysis_outcome_feed`. Recaptura a las 20:06:17+01:00: Vite sigue en `SYN_SENT` hacia `:8000`.

## Dictamen contrastado

| Control | Dictamen | Esta revisión | Veredicto |
| --- | --- | --- | --- |
| Base `bolsa_v1` | `085_analysis_outcome_feed` | `alembic_version` vivo = `085_analysis_outcome_feed` | Cumple |
| Ledger | Estructura completa, 0 filas | PK, unique, índice y 2 FKs; 0 filas | Cumple |
| Instrumentos | 197 | 197 | Cumple |
| Fichas ADR-058 | 10 | 10; hashes y timestamps coinciden con el post-upgrade | Cumple |
| Corte vivo frente a post-upgrade | Coincidente | `match_post_upgrade=True`; también coincide con el cierre de las 20:00 | Cumple |
| Backup post-freeze | SHA-256 coincidente | Recalculado: `c3ac15178a50479cd37cd7f6d73883d1613a67051562808e1a0363ae1a9aaeee` | Cumple |
| API / launcher / workers / runner | Detenidos | 0 coincidencias | Cumple |
| Puertos 8000 / 3002 | Libres | Ninguno en LISTENING | Cumple |
| Vite | Activo en 5173, reintentando API | 5173 en LISTENING; reintentos `SYN_SENT` hacia `:8000` observados | Cumple; riesgo residual abierto |
| Expedientes anteriores | Permanecen intactos | 50 huellas SHA-256 coincidentes | Cumple |

## Gobernanza consolidada

1. La persistencia válida procede de la restauración post-freeze y de la aplicación explícita de `085`.
2. La primera ventana queda registrada como incidente operativo, no como aplicación autorizada.
3. Los expedientes anteriores permanecen intactos.
4. ADR-059.1 conserva su verificación funcional.
5. ADR-059.2 continúa sin abrir.
6. AUTO/PAPER/LIVE permanecen apagados.

La persistencia válida procede exclusivamente de:

1. Restauración de la copia post-freeze SHA-256 `c3ac15178a50479cd37cd7f6d73883d1613a67051562808e1a0363ae1a9aaeee`. [`restore-bolsa_v1-recuperacion.txt`](../alembic-085-aplicacion-2026-12-23/restore-bolsa_v1-recuperacion.txt).
2. Aplicación explícita de `alembic upgrade 085_analysis_outcome_feed`. [`alembic-upgrade-085.txt`](../alembic-085-aplicacion-2026-12-23/alembic-upgrade-085.txt).
3. Revalidación de esquema, datos e identidad de las fichas, repetida en este cierre.

El detalle del incidente permanece en [`aborto-api-reaparecida.txt`](../alembic-085-aplicacion-2026-12-23/aborto-api-reaparecida.txt), en el [contraste de aplicación](../dictamen-aplicacion-alembic-085-2026-12-23/README.md) y en el [cierre de las 20:00](../dictamen-cierre-aplicacion-alembic-085-2026-12-23/README.md).

## Riesgo residual: Vite

Vite sigue activo en 5173. Aunque la API esté detenida, la interfaz reintenta `:8000`. Si la API vuelve a estar disponible, puede alimentar el ledger y continuar el seguimiento de fichas `in_progress`.

El estado actual deja el entorno sin aislamiento completo. Este ciclo no detiene Vite: el dictamen lo declara riesgo residual.

Hasta que exista autorización:

- No arrancar API ni launcher
- No arrancar workers ni runner forward
- No activar procesos mediante otra sesión de Cursor
- No ejecutar operaciones de alimentación o seguimiento del ledger
- No abrir ADR-059.2

## Qué no se hizo

- Arrancar API, launcher, workers o runner forward
- Detener o relanzar Vite
- Alimentar el ledger vivo
- Abrir ADR-059.2, formular hipótesis o cambiar parámetros
- Cambios de ADR-058
- AUTO, PAPER o LIVE
- Conceder la solicitud de arranque
- Reescribir expedientes previos
- Commit

## Gobernanza

- ADR-058: congelado; las 10 publicaciones conservan identidad y contenido
- ADR-059.1: funcionalmente verificado; persistencia preparada
- Alembic 085: aplicada en la base de trabajo; cierre documental consolidado
- Persistencia: aceptada
- Arranque: sin permiso concedido
- Ledger: vacío; todavía no hay desenlaces materializados
- ADR-059.2: sin abrir
- Bucle B: único camino de promoción
- AUTO/PAPER/LIVE: apagados

## Siguiente

Cierre documental de la aplicación 085 consolidado. Persistencia aceptada. Ningún permiso de arranque concedido.
La solicitud de autorización no sustituye una decisión expresa.
El siguiente cambio operativo exige una autorización expresa que identifique los procesos permitidos, su orden de arranque y sus condiciones de parada.
