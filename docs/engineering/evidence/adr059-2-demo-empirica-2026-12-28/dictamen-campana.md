# ADR-059.2 — Dictamen de la campaña empírica de veracidad

- Fecha de ejecución: 2026-12-28T08:40:10.441250+00:00
- Versión de campaña: `adr059_2_demo_empirical_v1`
- Hash del artefacto de campaña: `1877dba77befba785dc2e09120fc80cad934213fc47a474cea11cf7ce9c28c83`
- Veredicto: **MEJORA_EMPIRICA_NO_DEMOSTRADA**
- Mejora empírica demostrada: `False`
- Regla preregistrada: DEMOSTRADA solo si la misma candidateConfigHash obtiene CONFIRMADA en al menos dos ciclos independientes y no es REFUTADA en ningún ciclo donde se preregistró y evaluó.
- Motivo: Ninguna configuración cumple la regla preregistrada de mejora generalizable; todos los intentos quedan archivados.

## Ciclos independientes

| Ciclo | Corte | Corpus | Experimentos | CONFIRMADA | REFUTADA | INCONCLUSA | Hold-out abierto |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2022-09-30 | `replay:a998e66d02a45992` | 3 | 0 | 3 | 0 | ninguna |
| 2 | 2024-09-30 | `replay:89b6cb64c6b46c35` | 3 | 0 | 3 | 0 | ninguna |
| 3 | 2026-12-24 | `replay:5f6c87b8c3268ffa` | 2 | 0 | 2 | 0 | ninguna |

## Experimentos

| Ciclo | Experimento | Familia | Dictamen | Estado | Hold-out |
| --- | --- | --- | --- | --- | --- |
| 1 | `exp-6e5d0c3549734bec` | family_weights | REFUTADA | `rejected_by_development_gate` | no |
| 1 | `exp-709d7dcde21314f6` | indicator_periods | REFUTADA | `rejected_by_development_gate` | no |
| 1 | `exp-506ae9287ab53d75` | thresholds | REFUTADA | `rejected_by_development_gate` | no |
| 2 | `exp-06470f3c1dcdd655` | family_weights | REFUTADA | `rejected_by_development_gate` | no |
| 2 | `exp-91bcce108fdce7f1` | family_weights | REFUTADA | `rejected_by_development_gate` | no |
| 2 | `exp-f011aa6bf8db9136` | indicator_periods | REFUTADA | `rejected_by_development_gate` | no |
| 3 | `exp-cb39c441ed0b63dc` | family_weights | REFUTADA | `rejected_by_development_gate` | no |
| 3 | `exp-c1da7e2a1e8853bd` | pack_v3 | REFUTADA | `rejected_by_development_gate` | no |

## Veredicto por configuración candidata

| `candidateConfigHash` | Confirmados | Refutados | Inconclusos | Estado |
| --- | --- | --- | --- | --- |
| `2f1e41b5337b3474` | — | [1, 2] | — | NO_DEMOSTRADA |
| `49ac785f70d517d8` | — | [1] | — | NO_DEMOSTRADA |
| `b3d984b2bf8ba63c` | — | [2, 3] | — | NO_DEMOSTRADA |
| `bbfb7ac075c14ca0` | — | [1, 2] | — | NO_DEMOSTRADA |
| `f6427c72f2490a61` | — | [3] | — | NO_DEMOSTRADA |

## Separación de estados

- **Cierre funcional ADR-059.2:** 7 PASS · 0 PARTIAL · 0 FAIL (previo, no recalificado).
- **Mejora empírica:** MEJORA_EMPIRICA_NO_DEMOSTRADA.
- **Promoción de perfiles:** no realizada; 0 ACK emitidos; `activationAllowed=false`.

## Gobernanza

- `main` sin tocar; tags inmutables; ledger vivo sin escrituras.
- Corpus congelado y expedientes históricos sin modificar.
- AUTO/PAPER/LIVE deshabilitados; sin órdenes ni dinero real.
