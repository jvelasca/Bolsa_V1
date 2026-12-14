# Evidence pack — `v2.88.232-beta` / package `2.11.232-beta`

**Fecha:** 2026-12-14  
**Ámbito:** Sim Walk **S4.2** — congelar política activa (y saved) en el POST.
Padre **PASS** [`v2.88.231`](../v2.88.231/README.md) (certify
[49163977236](https://github.com/jvelasca/Bolsa_V1/actions/runs/49163977236)).

## Qué cierra

1. **Freeze-at-POST:** si el cliente no manda `policy` ni `savedPolicyId`,
   `create_dia_d_sim_run` carga la activa, strippea metadatos y persiste
   `policy` en el payload al encolar.
2. **Saved congelado:** con `savedPolicyId` válido, copia `saved.payload`
   (strip meta) al payload; el worker no depende de relectura posterior.
3. **Strip meta completo:** `policy_knobs_from_active` quita `accountId`,
   `isDefault`, `version`, `armedAt`, `updatedAt`, `actor`.
4. **Worker fallback:** `_resolve_pack` sigue inyectando si el payload legado
   no trae `policy`; si ya está congelada, no recarga.

## Invariantes

- Dinero VIRTUAL · cero writes a política activa / libro durable.
- Workers AUTO OFF · Sim Walk worker **OFF**.
- Alembic head `074_dia_d_sim_runs` (**sin** migración nueva).
- Modo A only · no `simulate_saved_policy`.
- Schema `dia-d-sim-walk-v5`.
- Cliente **no** envía copia inline de la política activa.

## Gates locales (pre-sello)

```
pytest test_policy_knobs_from_active_strips_meta
     + test_normalize_allows_missing_policy_for_active_resolve
     + test_dia_d_sim_route_freeze
     + test_resolve_pack_injects_active_policy_when_missing
     + test_resolve_pack_skips_active_load_when_policy_frozen
→ passed
```

## Deuda conocida (no bloquea 232)

- S5.0 Modo B skeleton → cerrado en tip siguiente [`v2.88.233`](../v2.88.233/README.md).
- Poll `running` sin aviso; selector saved sin error de carga.
- Play/pausa, vista `decisionContrast`, fencing, `TradingCost`, S6.

## Refs

- Padre PASS [`v2.88.231`](../v2.88.231/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.232-beta`
