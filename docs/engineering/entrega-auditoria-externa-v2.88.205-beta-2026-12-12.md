# Entrega para auditoría externa — `v2.88.205-beta`

> **Objeto entregado:** tag anotado `v2.88.205-beta` sobre `main` (package `2.11.205-beta`).
> **Naturaleza:** sello **Fase 2b** ADR-054 — productores automáticos (vigilancia / DÍA-D / self-eval → apply).
> **Para quién:** auditor externo desde GitHub sin historia de chat.

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.205-beta` | `package.json` |
| Alembic head `071_feedback_state` | migración + bump guard |
| Productores 2b cableados | ADR-054 §3e · evidence `v2.88.205` |
| Workers AUTO OFF · DINERO VIRTUAL | PROJECT_PREMISES §7.5 |
| Base remota previa publicada | último release GH anterior a este tag (p.ej. `v2.88.199-beta` si 200–204 no se etiquetaron) |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.205/README.md`](./evidence/v2.88.205/README.md) | Qué sella / fuera de alcance / gates |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.205-beta` | Declaración del acto |
| [`CURRENT_SYSTEM.md`](../CURRENT_SYSTEM.md) AsOf tip | Estado vivo |
| [`adr/054-portfolio-auto-self-feeding.md`](../adr/054-portfolio-auto-self-feeding.md) §3e | Decisión 2b |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.205-beta
```

---

## 3. Qué certifica este acto

1. **Self-eval** emite `self_eval_negative` / `self_eval_recovered` desde el worker SIM (transición; predicados Adaptive).
2. **Vigilancia** emite `vigilance_degraded` desde el orchestrator (idempotente vía `pending_relab`; rotate solo con TOP).
3. **DÍA-D** puede emitir `dia_d_refuted` / `dia_d_confirmed` tras escribir el artefacto `v2_90` (opt-out `--no-portfolio-feedback`).
4. Helper `emit_feedback_for_account` + predicados anti-spam; advisory anota `pending_relab` sin mutar freeze/pesos de señales auto (`applied` solo governed).

---

## 4. Qué no certifica

- Workers ON por defecto (siguen OFF).
- Consumidor LAB de `pending_relab` (deuda 2b residual → tip posterior).
- Fase 1 (presupuesto/pesos/rebalanceo) ni Fase 3 (simulador).
- P2/P3/N6/N7, G1 stops, productores cash/gross freeze.
- Rentabilidad ni LIVE.

---

## 5. Gates locales (pre-tag)

```
pytest test_portfolio_auto_feedback.py + worker_m2 + v2_90 seam + orchestrator_worker + bump_guard
→ 147 passed
pytest test_portfolio_auto_feedback_motor_wire.py → 9 passed
Total pre-tag: 156 passed
```

---

## 6. Publicación (rellenar POST-TAG)

| Paso | Valor |
| --- | --- |
| Tag anotado | `v2.88.205-beta` |
| Commit | `d4e88509` (pin) / funcional `64790dc1` |
| GitHub Release | https://github.com/jvelasca/Bolsa_V1/releases/tag/v2.88.205-beta |
| Release tag CI | _(citar run POST-TAG cuando GREEN)_ |
