# Entrega para auditoría externa — `v2.88.237-beta`

> **Objeto entregado:** package `2.11.237-beta` (tag `v2.88.237-beta` cuando CI
> verde). Corrector pytest Redis `close()` sobre `.236`.
> **Base previa (ROJO citado):** tag `v2.88.236-beta` ·
> [49249874929](https://github.com/jvelasca/Bolsa_V1/actions/runs/49249874929)
> (Ruff/Mypy OK; Pytest rojo). Cadena: `.234` Ruff → `.235` Mypy → `.236` Pytest.

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.237-beta` | `package.json` |
| Mock `close` | `test_scan_job_redis.py` |
| Ruff/Mypy del `.236` verdes | hereda |
| Semántica S5.1 intacta | sin cambio Mode B |
| `.234`–`.236` ROJO citados | no force-move |

---

## 5. Gates locales (pre-tag)

```
pnpm lint:py → All checks passed
pnpm types:py → Success: 643 files
uv run pytest …/test_scan_job_redis.py → 2 passed
```

---

## 6. Prompt corto

```
Audita v2.88.237-beta (2.11.237-beta). Diff .236→.237: mock close() en
test_scan_job_redis. Checklist: Ruff/Mypy/Pytest verdes; S5.1 intacto; Mode A.
Expediente: entrega-auditoria-externa-v2.88.237-beta-2026-12-14.md
Evidence: evidence/v2.88.237/README.md
```

---

## 7. Cita tip (pre-CI)

| Campo | Valor |
| --- | --- |
| Funcional / sello | `a8aa521d` — `fix(ci): sello 2.11.237-beta — pytest scan_job_redis close()` |
| Window pin | `1d66e3b2` |
| Tag `v2.88.237-beta` | (pendiente push + Release tag CI) |
