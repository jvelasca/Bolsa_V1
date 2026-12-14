# Entrega para auditoría externa — `v2.88.238-beta`

> **Objeto entregado:** package `2.11.238-beta` (tag `v2.88.238-beta` cuando CI
> verde). Honesty S5.1 (ranking por score + evidencia acumulada) + Redis
> `aclose` / sin `types-redis`.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa (PASS):** tip `v2.88.237-beta` · Release tag CI
> [49252834826](https://github.com/jvelasca/Bolsa_V1/actions/runs/49252834826).
> Hallazgos 2–3 del veredicto post-`.234`/`.237` motivan este sello.

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.238-beta` | `package.json` |
| Ranking solo por `score` (v2) | `dia_d_sim_lab_reselect.py` |
| Sin `edge`×momentum | mismo + tests S5.1 |
| Evidencia acumulada (1 trip ≠ reweight) | `dia_d_sim_walk.py` + tests |
| Redis `aclose` + sin `types-redis` | health / heartbeat / scan_job + `pyproject.toml` |
| API/UI Mode A only | sin cambio de exposición Mode B |
| Worker Sim Walk **OFF** | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Alembic head `074_dia_d_sim_runs` | sin migración nueva |
| `.237` PASS heredado | tip docs; este sello no es corrector CI |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.238/README.md`](./evidence/v2.88.238/README.md) | Qué sella |
| [`evidence/v2.88.237/README.md`](./evidence/v2.88.237/README.md) | Tip PASS previo |
| [`evidence/v2.88.234/README.md`](./evidence/v2.88.234/README.md) | S5.1 producto (hallazgos 2–3) |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.238` | Declaración |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión + fases |
| Código | `dia_d_sim_lab_reselect.py`, `dia_d_sim_walk.py`, Redis queue/cache/health, tests S5.1 |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.238-beta
```

---

## 5. Gates locales (pre-tag)

```
pnpm lint:py → All checks passed
pnpm types:py → Success: 643 files
uv run pytest …/test_scan_job_redis.py
             …/test_dia_d_sim_mode_b_s51.py
             …/test_dia_d_sim_mode_b_s50.py → 17 passed
```

---

## 6. Prompt corto

```
Audita v2.88.238-beta (2.11.238-beta). Diff .237→.238:
1) ScoreOnPitBarsReselector v2: ranking solo por SimLabCandidate.score
   (fail-closed sin score; edge no rankea; ≠ CPCV).
2) Feedback cerrado: evidence_count acumulado walk-local; 1 trip no reweight
   (_MIN_EVIDENCE=3).
3) Redis: quita types-redis; restaura aclose() asyncio; Redis.from_url tipado.
Checklist: Ruff/Mypy/Pytest; Mode A only; worker OFF; head 074.
Expediente: entrega-auditoria-externa-v2.88.238-beta-2026-12-14.md
Evidence: evidence/v2.88.238/README.md
```

---

## 7. Cita tip (pre-CI)

| Campo | Valor |
| --- | --- |
| Funcional / sello | (rellenar SHA tras commit) — `feat(s5.1): sello 2.11.238-beta — Redis aclose + score/evidence honesty` |
| Tag `v2.88.238-beta` | (pendiente push + Release tag CI) |
