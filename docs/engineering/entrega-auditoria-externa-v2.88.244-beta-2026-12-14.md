# Entrega para auditoría externa — `v2.88.244-beta`

> **Objeto entregado:** package `2.11.244-beta` (tag `v2.88.244-beta`).
> Cierra obs del review provisional Mode B lab pool de `v2.88.243-beta`.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa (PASS):** tip `v2.88.243-beta` · Release tag CI
> [49353403496](https://github.com/jvelasca/Bolsa_V1/actions/runs/49353403496).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.244-beta` | `package.json` |
| `labPoolSource` no forgeable (cliente ≠ `research_trials_top_k`) | `normalize_sim_run_payload` + tests |
| Top-K membership por `is_score` SQL as-of t0 | worker `list_trials(sort=is_score)` |
| Honesty: pool fijo t0 + sesgo ledger | `run_mode_b` notes + UI copy |
| Banner N=1 / `executables_fallback` | result + `SimWalkHonestyBanner` |
| Digest con `paramsHash` + version/id | `SimLabCandidate.canonical` |
| Worker Sim Walk **OFF** | default config |
| Alembic head `074` | sin migración |

---

## 1. Índice

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.244/README.md`](./evidence/v2.88.244/README.md) | Qué sella |
| [`evidence/v2.88.243/README.md`](./evidence/v2.88.243/README.md) | Tip PASS previo |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.244` | Declaración |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | S5.2+ anti-spoof |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.244-beta
```

---

## 3. Diff conceptual `.243` → `.244`

1. Anti-spoof `labPoolSource` (espejo `barsSource`).
2. Rank SQL `is_score` (no “K de los N más recientes”).
3. Honesty t0 / selection bias + UI fallback.
4. `paramsHash` en digest; golden regenerado.

---

## 4. Prompt corto

```
Audita v2.88.244-beta (2.11.244-beta). Diff .243→.244:
1) labPoolSource server-only (no forge research_trials_top_k).
2) Top-K por is_score SQL; pool fijo t0; banner N=1.
3) Digest paramsHash; worker OFF; head 074.
Expediente: entrega-auditoria-externa-v2.88.244-beta-2026-12-14.md
Evidence: evidence/v2.88.244/README.md
```
