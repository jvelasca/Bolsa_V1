# Evidence pack — `v2.88.231-beta` / package `2.11.231-beta`

**Fecha:** 2026-12-13  
**Ámbito:** Sim Walk **S4.1** — política activa en servidor, selector saved,
tope de polling y cancel con error. Padre **PASS**
[`v2.88.230`](../v2.88.230/README.md) (certify
[49144819441](https://github.com/jvelasca/Bolsa_V1/actions/runs/49144819441)).

## Qué cierra

1. **Política activa en servidor:** POST sin `policy` ni `savedPolicyId` es
   válido; `_resolve_pack` carga la activa de la cuenta al ejecutar.
2. **Selector saved:** `<select>` desde `GET /api/portfolio-auto-policy/saved`;
   ID desconocido → **404** `saved_policy_not_found` antes de enqueue.
3. **Polling acotado:** `queued` 5 min · `running` 60 min; aviso
   `sim-walk-poll-paused` si el run sigue en cola.
4. **Cancel:** `useMutation` con error visible y botón deshabilitado en pending.

## Invariantes

- Dinero VIRTUAL · cero writes a política activa / libro durable.
- Workers AUTO OFF · Sim Walk worker **OFF**.
- Alembic head `074_dia_d_sim_runs` (**sin** migración nueva).
- Modo A only · no `simulate_saved_policy`.
- Schema `dia-d-sim-walk-v5`.
- Cliente **no** envía copia inline de la política activa.

## Gates locales (pre-sello)

```
pnpm --filter @bolsa/web exec vitest run src/features/auto-sim-walk src/features/auto/auto-sistema-page.test.tsx
→ 20 passed

pytest test_normalize_allows_missing_policy_for_active_resolve
     + test_resolve_pack_injects_active_policy_when_missing
→ 2 passed
```

## CI del tag (certify)

Release tag CI
[run 49163977236](https://github.com/jvelasca/Bolsa_V1/actions/runs/49163977236)
(`push` `da5c6a6e`, tag `v2.88.231-beta`): **Success**.

- **frontend** + **certify**: PASS.

## Deuda conocida (no bloquea 231)

- Play/pausa automático del reproductor.
- Vista de `decisionContrast` (S5/S6).
- Fencing de `set_progress` / `touch_heartbeat`; `expected_attempt` opcional.
- `edge` constante, sin `TradingCost`.
- S5 Modo B · S6 compare.

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.231-beta-2026-12-13.md)
- Padre PASS [`v2.88.230`](../v2.88.230/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.231-beta`
