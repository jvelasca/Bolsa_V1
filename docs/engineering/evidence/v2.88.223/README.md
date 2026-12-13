# Evidence pack — `v2.88.223-beta` / package `2.11.223-beta`

**Fecha:** 2026-12-13  
**Ámbito:** Sim Walk pre-S3 (deuda 219 puntos 3+6) + **S3** API async (ADR-056).

## Qué cierra

1. **Punto 3 (edge):** artefacto declara `edge_basis=constant_binding` (binding /
   default 0.5; no ranking). Honestidad Modo A.
2. **Punto 6 (fallos):** `FrozenExecutableSimSignalProvider.eval_stats` →
   `signal_eval_stats` en artefacto (`evaluation_failed`, warmup, `no_binding`, …).
3. **Schema** `dia-d-sim-walk-v5` (+ `aborted`, `should_abort` cooperativo).
4. **S3:** migración `074_dia_d_sim_runs`; ORM alineado; API
   `POST/GET /dia-d-sim/runs`, `GET …/{id}`, `POST …/{id}/cancel`; worker
   `DIA_D_SIM_RUN_WORKER_ENABLED=false` por defecto.

## Invariantes

- Dinero VIRTUAL · cero writes a política activa / libro durable.
- Workers AUTO OFF · Sim Walk worker OFF.
- Alembic head `074_dia_d_sim_runs`.
- Modo A only (Modo B = S5).

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.223-beta-2026-12-13.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.223-beta`
- Padre S2.1 [`v2.88.219`](../v2.88.219/README.md) · correctores `.220`–`.222` · base auditada `.222`
