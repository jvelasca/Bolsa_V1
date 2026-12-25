# Contraste del dictamen de aplicación — Alembic 085 — 2026-12-23

Contraste de solo lectura entre el [dictamen recibido](./dictamen-recibido.md), la base `bolsa_v1` y el [expediente de aplicación](../alembic-085-aplicacion-2026-12-23/).
El dictamen se conserva sin reescribir.
El expediente de aplicación no se reescribió.

Este ciclo revalidó destino, copia post-freeze, revisión Alembic, ledger, fichas ADR-058 y procesos.
No arrancó API, launcher, workers ni runner forward.
No alimentó el ledger. No abrió ADR-059.2. ADR-058 permanece congelado. AUTO/PAPER/LIVE siguen apagados.

## Constancia de esta revisión

| Comprobación | Resultado |
| --- | --- |
| Dictamen recibido | Conservado en [`dictamen-recibido.md`](./dictamen-recibido.md). No se reescribió |
| Destino y Alembic | [`destino-alembic-vivo.txt`](./destino-alembic-vivo.txt): `bolsa_v1` / usuario `bolsa` / puerto 5432 / `085_analysis_outcome_feed` |
| Copia post-freeze | [`copia-post-freeze-sha256.txt`](./copia-post-freeze-sha256.txt): SHA-256 `c3ac15178a50479cd37cd7f6d73883d1613a67051562808e1a0363ae1a9aaeee`; 275342590 bytes; sidecar coincide |
| Ledger | [`ledger-estructura-vivo.txt`](./ledger-estructura-vivo.txt): PK, unique, índice `analysis_outcome_feed_instrument_tf_asof_idx` y 2 FKs. 0 filas |
| Fichas | [`fichas-cuatro-cortes.txt`](./fichas-cuatro-cortes.txt) · [`fichas-vivo.txt`](./fichas-vivo.txt) · [`fichas-contraste.txt`](./fichas-contraste.txt): el corte vivo coincide con el post-upgrade del expediente de aplicación |
| Procesos | [`cierre-procesos.txt`](./cierre-procesos.txt): ningún consumidor de `bolsa_v1`. Puertos 8000 y 3002 libres. Vite sigue en 5173 y reintenta `:8000`. `BolsaV1_WindowForward` en Ready |
| Recuentos | 197 instrumentos, 10 fichas, ledger vacío |
| Solicitud de arranque | [`solicitud-autorizacion-arranque.md`](./solicitud-autorizacion-arranque.md). Este ciclo no la concede |

## Dictamen contrastado

| Control | Dictamen | Esta revisión | Veredicto |
| --- | --- | --- | --- |
| Destino | `localhost:5432` / `bolsa_v1` | Contenedor `bolsa-postgres` publica 5432; TCP interno `bolsa_v1` / `bolsa` / 5432 | Cumple |
| Revisión anterior | `084` | Expediente de aplicación: baseline tras restore en `084_tech_analysis_cards` | Cumple |
| Revisión final | `085_analysis_outcome_feed` | `alembic_version` vivo = `085_analysis_outcome_feed` | Cumple |
| Ledger | Existe, 0 filas | Tabla presente, 0 filas | Cumple |
| Clave primaria | Presente | `analysis_outcome_feed_pkey` | Cumple |
| Restricción unique | Presente | `analysis_outcome_feed_card_id_key` | Cumple |
| Índice instrumento/TF/as-of | Presente | `analysis_outcome_feed_instrument_tf_asof_idx` | Cumple |
| Claves foráneas | 2 presentes | `card_id` → `instrument_technical_analyses`; `instrument_id` → `instruments`; ambas `ON DELETE CASCADE` | Cumple |
| Instrumentos | 197 | 197 | Cumple |
| Fichas ADR-058 | 10 | 10; hashes y timestamps coinciden con el post-upgrade | Cumple |
| Identidad y publicación | Conservadas | `id`, `instrument_id`, `timeframe`, `as_of_bar_date`, `engine_version`, `pub_md5` intactos | Cumple |
| Outcome, news y timestamps | Conservados | `status`, `out_md5`, `news_md5`, `created_at`, `updated_at` coinciden con el baseline posterior a la restauración | Cumple |
| API, launcher, workers y runner | Detenidos | 0 coincidencias; 8000 y 3002 libres | Cumple |

## Incidente de la primera ventana

La primera ventana no cuenta como aplicación controlada. Queda documentada como incidente operativo, separado de la operación final.

Secuencia:

1. Otra sesión de Cursor relanzó la API (`python apps/api-python/run_dev.py`, terminal «Restart API and XTB mock for local UI», 19:40:35).
2. `database_bootstrap` / `ensure_migrated` aplicó `085` fuera de la secuencia autorizada.
3. Cinco fichas modificaron `updated_at` a `2026-12-23 18:40:50+00`. El ledger recibió 5 filas. Detalle en [`aborto-api-reaparecida.txt`](../alembic-085-aplicacion-2026-12-23/aborto-api-reaparecida.txt) y [`cards-live-after-abort.txt`](../alembic-085-aplicacion-2026-12-23/cards-live-after-abort.txt).
4. Se detuvo la API, incluido un segundo rearranque a las 19:45:16.
5. Se restauró `bolsa_v1` desde la copia post-freeze SHA-256 `c3ac15178a50479cd37cd7f6d73883d1613a67051562808e1a0363ae1a9aaeee`, con `--no-alembic`. Tras el restore: `084`, 197 instrumentos, 10 fichas, ledger ausente. [`restore-bolsa_v1-recuperacion.txt`](../alembic-085-aplicacion-2026-12-23/restore-bolsa_v1-recuperacion.txt).
6. Se ejecutó explícitamente `alembic upgrade 085_analysis_outcome_feed`. [`alembic-upgrade-085.txt`](../alembic-085-aplicacion-2026-12-23/alembic-upgrade-085.txt).
7. Se comprobaron las postcondiciones. [`postcondiciones-bolsa_v1.txt`](../alembic-085-aplicacion-2026-12-23/postcondiciones-bolsa_v1.txt).

La restauración evita dar por buena una base que pudiera contener efectos residuales de la primera aplicación. La persistencia válida es esa restauración más el upgrade explícito.

Cortes de las 10 fichas:

- Dump post-freeze: [`cards-scratch-post-freeze.txt`](../alembic-085-aplicacion-2026-12-23/cards-scratch-post-freeze.txt)
- Tras el aborto: 5 `updated_at` distintos; publication, outcome, news, status e identidad iguales
- Tras la restauración: [`baseline-fichas.txt`](../alembic-085-aplicacion-2026-12-23/baseline-fichas.txt)
- Tras el upgrade explícito: [`post-fichas.txt`](../alembic-085-aplicacion-2026-12-23/post-fichas.txt)
- Corte vivo de este contraste: coincide con el post-upgrade

## Cinco evidencias previas a la solicitud de arranque

1. SHA-256 de la copia post-freeze: `c3ac15178a50479cd37cd7f6d73883d1613a67051562808e1a0363ae1a9aaeee`
2. Revisión Alembic final: `085_analysis_outcome_feed`
3. Las 10 fichas antes y después de la restauración y de la migración, más el corte vivo
4. Inventario de procesos detenidos
5. Comprobaciones estructurales del ledger

## Qué no se hizo

- Arrancar API, launcher, workers o runner forward
- Alimentar el ledger vivo
- Abrir ADR-059.2, formular hipótesis o cambiar parámetros
- Cambios de ADR-058
- AUTO, PAPER o LIVE
- Commit

## Gobernanza

- ADR-058: congelado; las 10 publicaciones conservan identidad y contenido
- ADR-059.1: funcionalmente verificado; persistencia preparada
- Alembic 085: aplicada en la base de trabajo
- Ledger: vacío; todavía no hay desenlaces materializados
- ADR-059.2: sin abrir
- Bucle B: único camino de promoción
- AUTO/PAPER/LIVE: apagados

## Siguiente

El hito de persistencia de `085` queda aceptado. El incidente de secuencia queda separado y documentado.
El siguiente paso es una decisión explícita de autorización de arranque, no una continuación automática del despliegue.
La solicitud está en [`solicitud-autorizacion-arranque.md`](./solicitud-autorizacion-arranque.md). Este ciclo no la concede.
