# Solicitud de autorización de arranque — 2026-12-23

Esta solicitud no concede el arranque. API, launcher, workers y runner forward siguen detenidos hasta una autorización expresa.

Estado previo revalidado en este expediente:

- `bolsa_v1` en `085_analysis_outcome_feed`
- ledger `analysis_outcome_feed` vacío
- 10 fichas ADR-058 con identidad, publicación, outcome, news y timestamps conservados
- copia post-freeze SHA-256 `c3ac15178a50479cd37cd7f6d73883d1613a67051562808e1a0363ae1a9aaeee`
- consumidores de `bolsa_v1` detenidos

## Qué cambia al arrancar

`085` ya está aplicada. `database_bootstrap` al arrancar la API sería idempotente respecto al esquema: no volvería a crear el ledger.

El arranque sí puede cambiar datos:

- `GET /instruments/{id}/technical-analysis` llama a `get_or_publish`, sigue fichas `in_progress` y alimenta el ledger vía `_rebuild_feed`.
- Vite sigue en 5173. En el incidente de las 19:40 esa UI llamó a la ficha en cuanto la API volvió a `:8000`. A las 19:56 el mismo cliente seguía en `SYN_SENT` hacia `:8000`.
- `python apps/api-python/run_dev.py` también levanta el mock XTB en `:3002`, salvo `XTB_BRIDGE_AUTOSTART=0`.
- `pnpm dev` / `scripts/run-dev.mjs` ejecuta `db-ensure --migrate` antes de levantar la API.
- El scheduler y el queue worker llaman a `database_bootstrap`.
- `v2_76_forward_market_material.py` llama a `ensure_migrated` y materializa mercado.

Por eso el ledger vacío y los timestamps actuales de las fichas dejan de ser postcondiciones en cuanto un consumidor de la ficha atiende tráfico.

## Decisiones que hay que nombrar

Cada proceso es una autorización distinta:

1. API (`run_dev.py` / `:8000`) y, con ella, el mock XTB si arranca solo.
2. Launcher (`launch.pyw`), que supervisa y puede relanzar `run_dev`.
3. Workers (`scheduler_worker`, `queue_poll_worker`, `arq_worker`).
4. Runner forward (`BolsaV1_WindowForward` / `window-forward-runner.mjs` / `v2_76_forward_market_material.py`).

AUTO/PAPER/LIVE permanecen apagados con cualquiera de esas decisiones. ADR-059.2 sigue sin abrir. El bucle B sigue siendo el único camino de promoción.

## Condición de este ciclo

Hasta una autorización expresa, no se arranca ningún consumidor de `bolsa_v1`.
