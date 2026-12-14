# Evidence pack — `v2.88.234-beta` / package `2.11.234-beta`

**Fecha:** 2026-12-14  
**Estado del tag:** **ROJO citado** — Release tag CI
[49243994333](https://github.com/jvelasca/Bolsa_V1/actions/runs/49243994333)
falló en Ruff F401 (`test_dia_d_sim_mode_b_s51.py`); no certificable.
Corrector: [`v2.88.235`](../v2.88.235/README.md).

**Ámbito:** Sim Walk **S5.1** — Modo B headless con LAB PIT semanal + feedback
cerrado mid-walk. Padre **S5.0** [`v2.88.233`](../v2.88.233/README.md).

## Qué cierra

1. **LAB PIT semanal:** `ScoreOnPitBarsReselector` + `apply_weekly_lab_rebind`
   en frontera ISO; barras clampeadas `≤ D`; week key avanza aunque no haya
   elegible; bindings UPPER.
2. **`run_mode_b` nominal:** `lab_candidates` + digest/`reselectorId` en hash y
   notas (sin STUB). Schedule stub solo legacy/tests.
3. **Feedback cerrado:** SELL que cierra round-trip → `REFUTED` /
   `OOS_SUPPORTED` → `apply_feedback_signal_sync` (cero PG); `feedbackActions`
   en el artefacto.
4. **Gate pre-S5.1:** pesos Mode B escalan `queuedFills` (hallazgo 2 del
   veredicto 233).
5. **Producto cerrado:** `normalize`/API/UI siguen Mode A; worker OFF; sin
   migración (head `074`).

## Invariantes

- Dinero VIRTUAL · cero writes a política activa / libro durable / feedback PG.
- LAB del sim = ranking PIT ligero (no CPCV prod completo).
- Alembic head `074_dia_d_sim_runs`.
- Schema `dia-d-sim-walk-v5`.

## Gates locales (pre-sello)

```
pytest tests/test_dia_d_sim_mode_b_s51.py tests/test_dia_d_sim_mode_b_s50.py
     tests/test_dia_d_sim_walk.py
     tests/test_dia_d_sim_runs.py::test_normalize_rejects_mode_b
→ 42 passed
```

## Deuda conocida (S5.2+)

- API+UI `mode=B` + banner walk-forward.
- Worker Mode B / `auto_adopt` durable (mandatos PG).
- CPCV/LAB completo de producción por semana.
- decisionContrast UI, play/pausa, S6.

## Refs

- Padre S5.0 [`v2.88.233`](../v2.88.233/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.234-beta`
