# Autorización expresa — arranque de API y alimentación del ledger — 2026-12-23

Texto de la decisión. Se conserva el alcance autorizado.

Arrancar solo la API en `:8000`.
XTB parado. Cero operativa con dinero real, también con XTB.
Detener Vite antes del arranque, hacer llamadas controladas y relanzar Vite al final.

Quedan fuera: launcher, workers, runner forward, ADR-059.2, ACK/veto, AUTO/PAPER/LIVE.

Procesos permitidos:
1. Detener Vite en 5173.
2. API `python apps/api-python/run_dev.py` con `XTB_BRIDGE_AUTOSTART=0`.
3. Relanzar Vite con `pnpm --filter @bolsa/web dev`.

Orden: preflight y copia; detener Vite; arrancar API; GET controlados de BBVA, SAN y AAPL; comprobaciones; relanzar Vite.

Parada: `:3002` en escucha, consumidores no autorizados, Alembic distinto de `085`, cambio de `pub_md5` de las 10 fichas, ficha de otro instrumento, ACK, o cualquier ruta de orden.
