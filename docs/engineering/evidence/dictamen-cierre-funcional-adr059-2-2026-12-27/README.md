# Dictamen de cierre funcional ADR-059.2 — 2026-12-27 (7 PASS · 0 PARTIAL · 0 FAIL)

**Fecha:** 2026-12-27  
**Rama:** `feat/adr-059-2-cierre-funcional`  
**Veredicto recibido:** **7 PASS · 0 PARTIAL · 0 FAIL**  
**Alcance:** cierra los dos puntos PARTIAL (rollback/ACK/promoción y
aislamiento del ledger en PostgreSQL) de la
[reauditoría previa](../dictamen-reauditoria-adr059-2-2026-12-27/dictamen-recibido.md) y
constituye el **cierre funcional completo** del mecanismo ADR-059.2.

## Contenido

- [`dictamen-recibido.md`](dictamen-recibido.md): dictamen íntegro recibido
  (evaluación de correctivos, estado consolidado 7/7, gobernanza y
  recomendación del siguiente hito).
- [`verificador-readonly.txt`](verificador-readonly.txt): salida del
  verificador independiente de solo lectura `tools/adr059_2_reaudit.py`
  ejecutado sobre este mismo árbol.

## Correctivos certificados

| Commit | Correctivo | Evidencia |
| --- | --- | --- |
| `47736d64` | Rollback gobernado (ADR-059.2-RB): ancestro, integridad, actor, motivo y registro append-only | [adr059-2-correctivos-2026-12-27](../adr059-2-correctivos-2026-12-27/README.md) |
| `7368f9c1` | Aislamiento PostgreSQL (ADR-059.2-DB): rol específico, intentos negativos y snapshot inmutable | [adr059-2-db-2026-12-27](../adr059-2-db-2026-12-27/README.md) |
| `63c83431` | Documentación y verificador: trazabilidad y comprobación de superficie congelada | [adr059-2-correctivos-2026-12-27](../adr059-2-correctivos-2026-12-27/README.md) |

## Puntos especialmente relevantes

### PostgreSQL

Evidencia contra PostgreSQL 16 real en base scratch:

- Migración `088_profile_rollbacks` aplicada.
- 34 de 34 intentos de escritura rechazados con `InsufficientPrivilege`
  (SQLSTATE `42501`).
- Snapshot anterior y posterior idéntico
  (`c8aa9a9c507c62f588c87b3de960ac378c543618ab9182b3cc6c92191d89ee16`).
- Contenedor desechable eliminado.

**Salvedad:** el aislamiento queda acreditado para el entorno probado. No es
una garantía universal frente a configuraciones futuras: los permisos deben
conservarse y volver a verificarse cuando cambie el aprovisionamiento o el
esquema.

### Rollback

Rollback no es promoción: recupera una versión previamente promovida e íntegra
sin abrir una vía para introducir candidatos no elegibles.

## Resultado de aprendizaje

- Mecanismo funcional: verificado (cierre funcional completo).
- Mejora empírica: **NO DEMOSTRADA**.
- Hipótesis confirmadas en el primer ciclo: 0.
- Promoción de perfil: no realizada.

No se eleva el estado a «autoaprendizaje con mejora demostrada».

## Gobernanza

- `activationAllowed=false`; AUTO/PAPER/LIVE deshabilitados.
- `main` sin modificaciones; tags existentes inmutables.
- Ledger vivo sin escrituras; corpus congelado y artefacto original
  preservados.
- La existencia de esta rama no implica integración en `main` ni autorización
  de activación.

## Referencias

- [Dictamen documental sobre `bcc7c7d5` (PASS documental comunicado)](../dictamen-bcc7c7d5-adr059-2-2026-12-27/README.md)
- [Dictamen documental sobre `bc7ed37f` (PASS documental y de trazabilidad)](../dictamen-bc7ed37f-adr059-2-2026-12-27/README.md)
- [Dictamen de reauditoría previo (5 PASS · 2 PARTIAL)](../dictamen-reauditoria-adr059-2-2026-12-27/dictamen-recibido.md)
- [Correctivos RB/DB](../adr059-2-correctivos-2026-12-27/README.md)
- [Evidencia DB](../adr059-2-db-2026-12-27/README.md)
- [Cierre funcional 2026-12-26](../adr059-2-cierre-funcional-2026-12-26/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- Verificador read-only: [`tools/adr059_2_reaudit.py`](../../../../../tools/adr059_2_reaudit.py)

## Reproducción del verificador

```powershell
.\.venv\Scripts\python.exe tools\adr059_2_reaudit.py
```

Resultado esperado: `overall` = **PASS 7 · PARTIAL 0 · FAIL 0**, código de
salida 0.
