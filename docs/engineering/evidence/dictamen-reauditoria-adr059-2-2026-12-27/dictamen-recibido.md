# Dictamen recibido — reauditoría independiente ADR-059.2 (2026-12-27)

**Veredicto recibido:** **5 PASS · 2 PARTIAL · 0 FAIL** sobre el cierre funcional
ADR-059.2 del 2026-12-26.

## Puntos PARTIAL

### Punto 5 — Rollback / ACK / promoción (PARTIAL)

El rollback restaura una versión promovida anterior válida; no debe exigir que
exista un candidato elegible. Para cerrar el contrato debe:

- identificar de forma inequívoca la versión activa que se revierte;
- verificar que la versión destino fue promovida antes y conserva la integridad
  de su `parameter_hash`;
- registrar actor, motivo, fecha y relación entre versiones;
- impedir que el rollback se convierta en un atajo para promover candidatos no
  validados.

### Punto 7 — Aislamiento del ledger en PostgreSQL (PARTIAL)

El aislamiento estructural está probado, pero falta acreditar el aislamiento
mediante permisos efectivos de un rol PostgreSQL real y pruebas negativas de
escritura contra las tablas vivas del ledger.

## Nota de artefacto y hashes

El cambio de `artifactHash` de `759a1461e0569c7919ed303c11ae12b0a704dfd5b101ff1568770e7274255915`
a `fda384d7e68651c28419e82e531bbd915a94f24968fef65d24fc21f9854d0fcd` se debe a
la ejecución sobre árbol limpio `S` (`2d412366982a63e72fe852fa9ac5cb49bf243474`
/ commit `534a7e2f`), que preserva los bytes CRLF de `.gitattributes`. Ambas
referencias deben documentarse por separado sin mezclar artefactos.

## Correctivos derivados

1. **ADR-059.2-RB:** precisar y probar el contrato de rollback separándolo de la
   promoción, con registro persistente append-only de eventos (migración `088`).
2. **ADR-059.2-DB:** acreditar el aislamiento del ledger mediante rol PostgreSQL
   de solo lectura y pruebas negativas reales contra PostgreSQL.

Sin cambios de gobernanza: `main`, tags y ledger vivo intactos;
`activationAllowed=false`; AUTO/PAPER/LIVE siguen deshabilitados.
