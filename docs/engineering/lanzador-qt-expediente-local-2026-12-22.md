# Expediente del lanzador Qt — estado local al 2026-12-22

> **Para:** auditor externo que pidió el código y el comando exacto del lanzador.
> **Objeto del sello `.250`:** tag `v2.88.250-beta` / `444760fa`. **Ese tag no contiene este lanzador.**
> **Este documento describe el árbol local *antes* del sello corrector.** Los huecos se declaran. El corrector posterior versionará el lanzador ya endurecido.
> **Premisa:** DINERO VIRTUAL. `activationAllowed=false`. AUTO/PAPER OFF. Worker DÍA-D OFF por defecto de producto.

---

## 1. Qué hay en disco y qué no está en GitHub `.250`

| Pieza | Estado local | En tag `.250` |
| --- | --- | --- |
| `apps/launcher/` (PySide6) | presente, untracked | no |
| `scripts/launch-bolsa.mjs` / `.cmd` | presentes, untracked | no |
| `scripts/build-launcher-icon.py` | presente, untracked | no |
| `scripts/create-launcher-shortcut.ps1` | presente, untracked | no |
| `package.json` script `launcher` | **ausente** (docs locales dicen `pnpm launcher`) | ausente |
| `docker-compose.yml` `restart: "no"` | cambio local | tag: `unless-stopped` |
| `apps/launcher/.venv` | local, no versionable | no |
| `.env` | local, no versionable | no |
| Acceso directo del escritorio | máquina del operador | no |

El auditor no debe clonar `.250` esperando encontrar el Qt.

## 2. Cómo se abre el panel

El panel **no** arranca APP ni BD al abrirse.

Caminos equivalentes:

```text
node scripts/launch-bolsa.mjs
scripts\launch-bolsa.cmd
pythonw apps\launcher\launch.pyw
```

`launch-bolsa.mjs`:

1. Crea `apps/launcher/.venv` si falta.
2. Instala `apps/launcher/requirements.txt` (`PySide6>=6.7,<7`).
3. Ejecuta `python -m bolsa_launcher` con `cwd=apps/launcher` y `PYTHONPATH=apps/launcher`.

El acceso directo local apunta a:

```text
apps\launcher\.venv\Scripts\pythonw.exe  "apps\launcher\launch.pyw"
WorkingDirectory: apps\launcher
```

`pnpm launcher` **no existe** en `package.json` a esta fecha. Las docs locales que lo mencionan están desalineadas.

## 3. Comando exacto de **Iniciar APP**

[`apps/launcher/bolsa_launcher/supervisor.py`](../../apps/launcher/bolsa_launcher/supervisor.py) `start_app`:

```text
node  <REPO>/scripts/run-dev.mjs
```

- No llama a `pnpm`.
- No llama a `pnpm dev:auto`.
- `popen_logged` no pasa `env=`; el hijo hereda `os.environ` del proceso Qt.
- `run-dev.mjs` carga después el `.env` raíz **sin pisar** variables ya presentes.

**Iniciar BD** ejecuta `node scripts/db-ensure.mjs`.

## 4. Cadena de procesos

```text
Lanzador Qt
  └─ node scripts/run-dev.mjs
        ├─ db-ensure (Docker / PostgreSQL / Alembic)
        ├─ API Python :8000
        ├─ Vite :5173
        ├─ scheduler_worker
        ├─ queue_poll_worker  (o arq si SCAN_QUEUE_BACKEND=arq)
        └─ mock XTB :3002 (por defecto)
```

Dentro de `scheduler_worker` los crons se auto-gatean:

- `DIA_D_SIM_RUN_WORKER_ENABLED` default **false** → el worker DÍA-D no arranca.
- `AUTO_SIMULATION_WORKER_ENABLED` default **false** → AUTO SIM no arranca.

El Qt **no** escribe esos flags. Si el `.env` local pone `DIA_D_SIM_RUN_WORKER_ENABLED=true`, `run-dev` lo aplica porque no estaba ya en el entorno. Eso es configuración de máquina, no del sello `.250`.

## 5. Readiness actual (huecos declarados)

| Capa | Qué espera hoy | Qué no comprueba |
| --- | --- | --- |
| Node `run-dev.mjs` | `GET /api/health` HTTP 200; luego Vite «ready» | `/api/health/ready`; JSON `status=ready`; workers vivos |
| Qt `wait_until_ready` | `GET /api/health/ready` HTTP 200 **y** web HTTP &lt; 500 | scheduler, cola, worker DÍA-D, AUTO |

`/api/health` puede devolver 200 con `status=degraded` si falla la BD. `/api/health/ready` exige PostgreSQL y Alembic head; 503 si no está listo. El Qt usa `/ready`. Node no.

Por tanto el panel puede mostrar APP lista con workers muertos. El Node puede declarar ready con API degradada.

## 6. Variables

| Variable | Quién la fija al pulsar Iniciar APP | Default de producto |
| --- | --- | --- |
| `DIA_D_SIM_RUN_WORKER_ENABLED` | nadie en Qt/Node; `.env` o entorno previo | `false` |
| `AUTO_SIMULATION_WORKER_ENABLED` | nadie en Qt; `dev:auto` sí, pero el Qt no usa `dev:auto` | OFF |
| `AUTO_ENGINE_SIM_V2` / `REAL_PRICE` | nadie en Qt | defaults del motor |
| `DATABASE_URL` | `.env` / entorno | local típico |

`activationAllowed=false` es una premisa de operativa real. No equivale a «worker DÍA-D encendido» ni a «AUTO encendido».

## 7. Apagado actual

- **Detener APP:** `kill_tree` del PID de `run-dev`. Windows: `taskkill /PID … /T /F`. Unix: señal 15; `stop_app` reintenta a los 15 s.
- **Cerrar el panel:** `closeEvent` llama `stop_all`: detiene APP y `docker stop bolsa-postgres` (y Ollama si estaba arriba).
- Si el stack lo arrancó otra sesión (F5 / terminal), el Qt **no** lo mata como propio; pide detener esa sesión o liberar puertos.
- `freePort` de Node, usado por `run-dev`, mata cualquier listener de 8000/5173/3002 sin comprobar que sea Bolsa.

## 8. Compose local

El árbol local cambia `restart: unless-stopped` → `restart: "no"` en `bolsa-postgres` y `bolsa-ollama`, para que Docker no relance la BD al arrancar el PC. Ese cambio **no** está en `.250`.

## 9. Qué no acredita este expediente

- No certifica `v2.88.250-beta`.
- No afirma que el Qt esté versionado.
- No afirma supervisión de workers.
- No afirma que el worker DÍA-D esté ON.
- No incluye `.venv`, `.env`, ni el `.lnk` del escritorio.
- No ejecuta limpieza BBVA `--apply`.

## 10. Siguiente dueño

El sello corrector posterior debe versionar el lanzador **después** de endurecer readiness, supervisión y visibilidad de workers, y declarar el comando `node scripts/run-dev.mjs` como camino real de **Iniciar APP**.
