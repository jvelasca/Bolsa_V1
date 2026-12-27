# Dictamen recibido — cierre funcional ADR-059.2 (2026-12-27)

**Veredicto recibido:** **7 PASS · 0 PARTIAL · 0 FAIL** sobre los correctivos
ADR-059.2-RB y ADR-059.2-DB.

Este resultado permite cerrar los dos pendientes de la reauditoría anterior. Mi dictamen es: ADR-059.2 — CIERRE FUNCIONAL COMPLETO, 7 PASS / 0 PARTIAL / 0 FAIL, según la evidencia que comunicas.
7 PASS
0 PARTIAL
0 FAIL

## 1. Evaluación de los correctivos

| Commit | Resultado | Valoración |
| --- | --- | --- |
| `47736d64` | Rollback gobernado | Cierra el pendiente del contrato de rollback: ancestro, integridad, actor y motivo, con registro append-only. |
| `7368f9c1` | Aislamiento PostgreSQL | Cierra el pendiente de permisos efectivos: rol específico, intentos negativos y snapshot inmutable. |
| `63c83431` | Documentación y verificador | Consolida la trazabilidad y comprueba que la superficie congelada no se ha alterado. |

### Punto especialmente relevante: PostgreSQL

La prueba con PostgreSQL 16 real aporta evidencia más fuerte que una comprobación estructural:

- Migración 088_profile_rollbacks aplicada en una base scratch.
- 34 de 34 intentos de escritura rechazados mediante InsufficientPrivilege.
- Snapshot anterior y posterior idéntico.
- Contenedor desechable eliminado.

Esto permite considerar acreditado el aislamiento del rol de investigación en el entorno probado. No debe confundirse con una garantía universal frente a cualquier configuración futura: los permisos deberán conservarse y volver a verificarse cuando cambie el aprovisionamiento o el esquema.

### Punto especialmente relevante: rollback

El diseño descrito también resuelve una distinción importante: rollback no es promoción. Permite recuperar una versión previamente promovida e íntegra sin abrir una vía para introducir candidatos no elegibles.

## 2. Estado consolidado de ADR-059.2

DICTAMEN FUNCIONAL
7/7 PASS
Cierre funcional completo, conforme a la reauditoría comunicada.

| Dimensión | Estado |
| --- | --- |
| Corpus y reproducibilidad | PASS |
| Diagnóstico de desenlaces | PASS |
| Prerregistro | PASS |
| Puertas fail-closed | PASS |
| ACK, promoción y rollback | PASS |
| Separación fundamental PIT | PASS |
| Aislamiento del ledger vivo | PASS |

Resultado de aprendizaje

- Mecanismo funcional: verificado.
- Mejora empírica: NO DEMOSTRADA.
- Hipótesis confirmadas en el primer ciclo: 0.
- Promoción de perfil: no realizada.

## 3. Gobernanza

Considero correcto mantener sin cambios:

- activationAllowed=false.
- AUTO/PAPER/LIVE deshabilitados.
- main sin modificaciones.
- Tags existentes inmutables.
- Ledger vivo sin escrituras.
- Corpus congelado y artefacto original preservados.

La rama feat/adr-059-2-cierre-funcional contiene los correctivos, pero su existencia no implica que estén integrados en main ni que exista autorización de activación.

## 4. Mi recomendación para el siguiente hito

No añadiría más complejidad al mecanismo ADR-059.2 ahora. El siguiente objetivo debería ser demostrar mejora empírica, no seguir ampliando infraestructura.

Para ello exigiría:

1. Nuevas hipótesis pre-registradas antes de observar los resultados.
2. Varios ciclos independientes con corpus congelados.
3. Evaluación fuera de muestra y control de solapamiento temporal.
4. Comparación contra el perfil de referencia, midiendo la veracidad del análisis por separado de la rentabilidad.
5. Ausencia de degradación significativa en otros activos, horizontes y condiciones de mercado.
6. Promoción exclusivamente después de superar las puertas y obtener autorización humana.

Conclusión: según lo comunicado, ADR-059.2 ha alcanzado su objetivo de cierre funcional. La siguiente cuestión ya no es si el mecanismo de investigación funciona, sino si consigue encontrar mejoras reproducibles y generalizables en la calidad de los análisis. No elevaría todavía el estado a «autoaprendizaje con mejora demostrada».
