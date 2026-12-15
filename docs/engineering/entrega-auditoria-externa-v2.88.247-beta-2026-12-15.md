# Entrega para auditoría externa — `v2.88.247-beta`

> **Objeto entregado:** package `2.11.247-beta` (tag `v2.88.247-beta`).
> Corrector **ruff I001** (imports first-party) sobre `.246`.
> **Sin** cambio de semántica Mode B / CPCV / mypy.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa (ROJO citado):** tip `v2.88.246-beta` · python Ruff I001
> (`bolsa_analytics` ↔ `bolsa_application` blank-line/isort).
> **Premisa:** **DINERO VIRTUAL** · Worker Sim Walk **OFF**.

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.247-beta` | `package.json` |
| Ruff I001 fix | `dia_d_sim_lab_score` / `dia_d_sim_walk` / test |
| CPCV Mode B sin Δ | evidencia [`.246`](./evidence/v2.88.246/README.md) |
| Worker Sim Walk **OFF** | default config |
| Alembic head `074` | sin migración |
| DINERO VIRTUAL | PROJECT_PREMISES §7.5 |

---

## 1. Índice

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.247/README.md`](./evidence/v2.88.247/README.md) | Qué sella |
| [`evidence/v2.88.246/README.md`](./evidence/v2.88.246/README.md) | Padre (mypy + CPCV) |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.247` | Declaración |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.247-beta
```

Diff a revisar: `v2.88.246-beta` → `v2.88.247-beta`.

---

## 3. Diff conceptual `.246` → `.247`

1. `ruff --fix` I001 en tres ficheros del tip CPCV (imports only).
2. Bump `2.11.246-beta` → `2.11.247-beta` + docs tip.

---

## 4. Qué no certifica

- No reabre producto Mode B; residual `.246` sigue abierto
  ([`evidence/v2.88.246/residual-out-of-scope.md`](./evidence/v2.88.246/residual-out-of-scope.md)).

---

## 5. Prompt corto

```
Audita v2.88.247-beta (2.11.247-beta). Diff .246→.247:
1) Solo ruff I001 (imports) en dia_d_sim_lab_score / walk / test.
2) Sin Δ semántica CPCV/mypy; worker OFF; DINERO VIRTUAL; head 074.
Expediente: entrega-auditoria-externa-v2.88.247-beta-2026-12-15.md
Evidence: evidence/v2.88.247/README.md (+ contenido CPCV en .246)
```
