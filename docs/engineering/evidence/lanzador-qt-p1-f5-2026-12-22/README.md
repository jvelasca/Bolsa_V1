# Prueba operativa P1 — lanzador Qt contra stack F5

**Fecha:** 2026-12-22, 18:35–18:37 (UTC+1)  
**Árbol:** HEAD `c85ff9a13b570d5500d2d59abe22d01a142d47f4` (`v2.88.252-beta`) con
corrección P1 local **sin commit**.  
**Dictamen de entrada:** [`dictamen-p1-lanzador-qt-dia-d-cola-2026-12-22.md`](../../dictamen-p1-lanzador-qt-dia-d-cola-2026-12-22.md)  
**Dictamen posterior:** [`dictamen-p1-lanzador-qt-pass-operativo-2026-12-22.md`](../../dictamen-p1-lanzador-qt-pass-operativo-2026-12-22.md)
— el auditor acepta esta prueba y registra **P1 = PASS operativo**.  
**Dictamen documental:** [`dictamen-p1-lanzador-qt-expediente-documental-2026-12-22.md`](../../dictamen-p1-lanzador-qt-expediente-documental-2026-12-22.md)
— el auditor da por correcta la separación documental de este expediente.

Esta nota registra una prueba contra procesos reales. **No** certifica release,
**no** cierra PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) y **no**
autoriza AUTO, PAPER, LIVE ni el worker DÍA-D.

## Premisa de la prueba

El stack lo había arrancado una sesión ajena al lanzador Qt (F5 / `run-dev`).
Un `Supervisor()` nuevo no poseía proceso (`owned_app_running=False`) y
`stack_already_running(snapshot())` era verdadero.

No se pulsó **Liberar puertos** ni **Detener BD**. No se creó ningún run. No se
escribió en la BD.

## Baseline (18:35:10)

| Sonda | Valor |
| --- | --- |
| `bolsa-postgres` | `Up 28 minutes (healthy)` · `StartedAt=2026-12-22T17:06:56.616986224Z` |
| `:5432` | LISTEN PID 20580 |
| `:8000` | LISTEN PID 21544 |
| `:5173` | LISTEN PID 25236 |
| `:3002` | LISTEN PID 21776 |
| `GET /api/health/ready` | 200 · `status=ready` · Alembic `083_dd_study_fb_uniq` |
| Web `:5173` | 200 |
| Worker DÍA-D | `canProcess=true` · `activationAllowed=false` |
| `owned_app_running` | `False` |
| `stack_already_running` | `True` |

## Arnés Python (`PYTHONPATH=apps/launcher`)

### `restart_app()` — 18:35:41 · 5514 ms

- Resultado: `False`
- Detalle: `Hay una APP en marcha que este lanzador no arrancó. Detén esa sesión (F5 / terminal) o usa Liberar puertos.`
- PostgreSQL: mismo `StartedAt`, sigue `healthy`
- PIDs `:8000` / `:5173` / `:5432`: 21544 / 25236 / 20580
- ready 200 · web 200 · `activationAllowed=false`

### `stop_all()` — 18:35:54 · 5491 ms

- Resultado: `False`
- Detalle: el mismo aviso de APP ajena, más `La BD se deja en marcha porque la APP no se pudo detener de forma segura.`
- PostgreSQL: mismo `StartedAt`, sigue `healthy`
- PIDs intactos · ready 200 · web 200 · `activationAllowed=false`

La duración de ~5,5 s corresponde a las sondas de `stop_app()` (`snapshot()`).
PostgreSQL no cambió de `StartedAt`; no hubo `docker stop`.

## Panel Qt real

Se abrió `apps\launcher\.venv\Scripts\pythonw.exe` + `launch.pyw`. El panel **no**
arrancó APP ni BD. En ESTADO se vio APP LISTA, BD LISTA, API ARRIBA, WEB ARRIBA,
`Proceso propio: no`, AUTO SIM OFF, PAPER OFF y `activationAllowed: false`.

| Acción | Mensaje del panel | Stack después |
| --- | --- | --- |
| **Reiniciar APP** (18:36:28) | Aviso: APP ajena; pide detener F5/terminal o Liberar puertos. Barra: `Operación con error`. Tarjetas siguen LISTA. | PIDs intactos · postgres `StartedAt` igual · ready 200 · web 200 |
| **Detener todo** (18:36:46) | Aviso: APP ajena **y** `La BD se deja en marcha porque la APP no se pudo detener de forma segura.` | PIDs intactos · postgres healthy · ready 200 · web 200 · `activationAllowed=false` |
| Cierre de ventana (18:37:03) | Barra: `Cerrando: se intenta detener la APP propia y la BD…` | Ventana cerrada · PIDs intactos · postgres `StartedAt` igual · ready 200 · web 200 |

Tras el cierre, `http://localhost:5173/auto/sistema?tab=sim-walk` seguía cargando
el run terminado `b60745ff943343cfb0e1f5751`.

## Control unitario

`pytest apps/launcher/tests/test_supervisor_stop_policy.py -q` → **5 passed in 0.03s**.
Ese control no sustituye la prueba F5; la acompaña.

## Criterio

Éxito medido: mismos PIDs de API/Vite, PostgreSQL healthy con el mismo
`StartedAt`, ready 200, web 200, `activationAllowed=false`, y fallo controlado
en `restart_app()`, `stop_all()`, los botones del panel y `closeEvent`.

No hizo falta `docker start bolsa-postgres`.

## Limitaciones que permanecen

1. El banner `queued` **no** se observó en un run real. Los 20 runs recientes
   consultados por GET estaban `completed` o `failed`. No se creó un run para
   forzar la cola.
2. El worker DÍA-D de **esta máquina** estaba `canProcess=true`. Eso es
   configuración local, no el default de producto (`DIA_D_SIM_RUN_WORKER_ENABLED=false`).
3. HEAD sigue en `.252`. Esta prueba no versiona la corrección ni crea un sello
   nuevo.
4. `activationAllowed=false`. AUTO/PAPER OFF en el panel. Esta prueba no autoriza
   activaciones.

## Qué no acredita

- Certificación independiente ni Release.
- Cierre de PR #133 ni fusión a `main`.
- Observación del banner `queued` en ejecución real.
- Que el default de producto tenga el worker DÍA-D encendido.
