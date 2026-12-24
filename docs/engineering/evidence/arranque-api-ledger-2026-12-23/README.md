# Arranque autorizado de API y alimentación del ledger — 2026-12-23

Ejecución de la [autorización expresa](./autorizacion-expresa.md): solo API en `:8000`, XTB parado, Vite detenido para las llamadas controladas y relanzado al final.
Los expedientes anteriores no se reescribieron. Sus huellas coinciden: [`expedientes-intactos.sha256.txt`](./expedientes-intactos.sha256.txt).
ADR-058 permanece congelado. ADR-059.2 no se abrió. AUTO/PAPER/LIVE siguen apagados. No hubo órdenes ni dinero real.

## Constancia

| Comprobación | Resultado |
| --- | --- |
| Autorización | [`autorizacion-expresa.md`](./autorizacion-expresa.md) |
| Preflight | [`preflight.txt`](./preflight.txt): `bolsa_v1` / `085` / 10 fichas / ledger 0 |
| Copia | [`copia-backup.txt`](./copia-backup.txt): SHA-256 `1d65e2b4343159c6244d8deccb9033c08cc1d318657aa4b2c3fe976036ffb992` |
| Arranque API | [`arranque-api.txt`](./arranque-api.txt): `XTB_BRIDGE_AUTOSTART=0`. `:3002` libre |
| GET controladas | [`get-controlados-log.txt`](./get-controlados-log.txt): BBVA `1d`/`1wk`, SAN `1d`, AAPL `1d`. Sin `reanalyze` |
| Publicaciones | [`fichas-baseline.sha-lines.txt`](./fichas-baseline.sha-lines.txt) · [`fichas-post-feed.sha-lines.txt`](./fichas-post-feed.sha-lines.txt) · [`fichas-cierre.sha-lines.txt`](./fichas-cierre.sha-lines.txt): `pub_md5` intacto |
| Ledger | 0 → 10 filas. Segunda pasada y cierre idempotentes: [`ledger-post-feed.sha-lines.txt`](./ledger-post-feed.sha-lines.txt) · [`ledger-post-repeat.sha-lines.txt`](./ledger-post-repeat.sha-lines.txt) · [`ledger-cierre.sha-lines.txt`](./ledger-cierre.sha-lines.txt) |
| Scorecard | [`scorecard.txt`](./scorecard.txt): `closedOperable=0` en BBVA, SAN y AAPL |
| Diagnosis 059.1 | BBVA/SAN/AAPL `1d`. `isolation.activationAllowed=false` |
| Postcondiciones | [`postcondiciones.txt`](./postcondiciones.txt) · [`cierre-procesos.txt`](./cierre-procesos.txt) · [`health-cierre.json`](./health-cierre.json) |
| Expedientes previos | 77 ficheros del contraste anterior, 0 diferencias; más los 9 ficheros de ese contraste |

## Resultado

Las 6 fichas `in_progress` se siguieron. Sin vela diaria posterior cerrada, permanecen `in_progress`. No se publicaron fichas nuevas. El ledger vivo ya no está vacío: hay una fila por cada una de las 10 fichas.

Las publicaciones ADR-058 no se reescribieron. El seguimiento actualizó `updated_at` de las 6 fichas `in_progress`. La repetición de GET volvió a actualizar ese sello. `pub_md5` y `outcome_md5` no cambiaron. El bucle B no creó propuestas.

La diagnosis viva de BBVA `1d` deja 5 ventanas abiertas. SAN `1d` deja 2 fichas NEUTRO. AAPL `1d` deja 1 ventana abierta. El scorecard de esos cortes deja `closedOperable=0` y `hitRate` vacío. Eso alimenta el ledger; no demuestra aprendizaje ni mejora.

## Vite

Vite se detuvo a las 20:33:18. Reapareció a las 20:33:35 con `pnpm --filter @bolsa/web dev`, unos segundos antes de las GET controladas. El relanzamiento posterior de este ciclo encontró el puerto ocupado. Al cierre Vite sigue en 5173, la API en 8000 y XTB parado. Tras esa reaparición, el recuento siguió en 10 fichas y 10 filas de ledger, con `pub_md5` intacto. El log de la API solo registra GET de ficha de BBVA, SAN y AAPL.

La UI, con Vite y API en marcha, llamó a otras rutas de lectura y a `PUT` de workspace y `core-r`. `GET/POST` de `strategy-top` devolvieron 500. Esas rutas quedan fuera de este ciclo. No cambiaron el recuento de fichas ni el ledger.

## Qué no se hizo

- Arrancar XTB, launcher, workers o runner forward
- `pnpm dev`
- Órdenes, AUTO, PAPER o LIVE
- ACK o veto
- Abrir ADR-059.2, formular hipótesis o cambiar parámetros
- Llamar a la ficha de instrumentos distintos de BBVA, SAN y AAPL
- Reescribir expedientes previos
- Commit

## Gobernanza

- ADR-058: congelado; las 10 publicaciones conservan identidad y contenido
- ADR-059.1: ledger vivo alimentado con 10 filas; diagnosis reproducible
- Alembic 085: vigente
- API: en marcha
- Vite: en marcha
- XTB: parado
- ADR-059.2: sin abrir
- AUTO/PAPER/LIVE: apagados

## Siguiente

Alimentación longitudinal viva iniciada. El ledger ya no está vacío.
Las 6 fichas `in_progress` siguen abiertas: aún no hay una población de desenlaces cerrados suficiente para hipótesis.
ADR-059.2 permanece sin abrir.
No se optimiza.
