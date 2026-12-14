# Entrega para auditoría externa — `v2.88.236-beta`

> **Objeto entregado:** package `2.11.236-beta` (tag `v2.88.236-beta` cuando CI
> verde). Corrector mypy Redis `from_url` (divergencia CI↔local) sobre `.235`.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa (ROJO citado):** tag `v2.88.235-beta` · Release tag CI
> [49246059269](https://github.com/jvelasca/Bolsa_V1/actions/runs/49246059269)
> (Ruff OK; Mypy rojo). Producto S5.1 en `.234` (también ROJO citado por Ruff).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.236-beta` | `package.json` |
| Ignore dual `from_url` | `scan_job_redis` / `redis_feature_cache` |
| Ruff del `.235` ya verde | F401 S5.1 cerrado en `.235` |
| Semántica S5.1 intacta | sin cambio de producto Mode B |
| API/UI Mode A only | sin exposición Mode B |
| `.234`/`.235` ROJO citados | no force-move; supersede `.236` |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.236/README.md`](./evidence/v2.88.236/README.md) | Corrector qué sella |
| [`evidence/v2.88.235/README.md`](./evidence/v2.88.235/README.md) | Corrector F401 (tag rojo) |
| [`evidence/v2.88.234/README.md`](./evidence/v2.88.234/README.md) | S5.1 (tag rojo) |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.236` | Declaración |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.236-beta
```

Diff a revisar: `v2.88.235-beta` → `v2.88.236-beta`.

---

## 3. Qué certifica este acto

1. Mypy del Release tag CI pasa con ignores duales CI↔local en Redis `from_url`.
2. Ruff permanece verde (hereda `.235`).
3. Semántica S5.1 intacta; Mode A only; worker OFF; sin migración.

---

## 4. Qué no certifica

- Hallazgos 2–3 del veredicto `.234` (LAB honesty / evidencia acumulada).
- API/UI `mode=B`.
- Activar workers; LIVE; `TradingCost`.

---

## 5. Gates locales (pre-tag)

```
pnpm lint:py
→ All checks passed

pnpm types:py
→ Success: no issues found in 643 source files
```

---

## 6. Prompt corto para el auditor

```
Audita el tag v2.88.236-beta (package 2.11.236-beta) de Bolsa_V1

Diff: v2.88.235-beta → v2.88.236-beta (mypy Redis from_url CI↔local).

Checklist:
1) type: ignore[no-untyped-call,unused-ignore] en scan_job_redis + redis_feature_cache.
2) Ruff/Import-linter/Mypy verdes; pytest del job python ejecuta.
3) Semántica S5.1 intacta; Mode A only; worker OFF; sin migración.
4) Tags .234 y .235 quedan ROJO citados.

Expediente: docs/engineering/entrega-auditoria-externa-v2.88.236-beta-2026-12-14.md
Evidence: docs/engineering/evidence/v2.88.236/README.md
```

---

## 7. Cita tip (pre-CI)

| Campo | Valor |
| --- | --- |
| Funcional / sello | `a818c0cd` — `fix(ci): sello 2.11.236-beta — mypy Redis from_url CI↔local` |
| Window pin | `69d46f94` |
| Tag `v2.88.236-beta` | (pendiente push + Release tag CI) |

```bash
git checkout v2.88.236-beta
```
