# Dictamen consolidado de estado operativo — captura sectorial PIT y Gate 0

- **Fecha:** 2026-12-16
- **Naturaleza:** documento de consolidación **solo documental**. No modifica código, tests, migraciones, CHANGELOG ni versiones; no commitea ni publica.
- **Punto de entrada único:** recoge sintéticamente el estado operativo a partir de la verificación independiente [`valoracion-cierre-tecnico-captura-pit-2026-12-16.md`](./valoracion-cierre-tecnico-captura-pit-2026-12-16.md) y del [`plan-cobertura-historica-sector-pit-gate0-2026-12-16.md`](./plan-cobertura-historica-sector-pit-gate0-2026-12-16.md). Ante cualquier duda de detalle, prevalecen esos dos documentos.
- **Registro documental:** esta documentación se registra localmente **sin commit**, y la captura PIT continúa **fuera** de los ficheros publicados en la PR [#132](https://github.com/jvelasca/Bolsa_V1/pull/132).

## 1. Alcance de los resultados: árbol local frente a PR #132

Los resultados reproducidos corresponden al **árbol local** (rama local con cambios PIT sin commitear), **no** al contenido publicado de la PR [#132](https://github.com/jvelasca/Bolsa_V1/pull/132) (head `41532bd1`). Por tanto:

- Los resultados locales **no se atribuyen** al SHA `41532bd1`.
- La captura PIT **no está incluida** en los ficheros de la PR #132.
- La aceptación funcional de la PR #132 es **NO APROBADA**.
- La PR #132 es solo la referencia publicada del estado de DÍA-D; no cubre lo verificado aquí.

## 2. Valoración técnica reproducible localmente

| Comprobación | Resultado |
| --- | --- |
| Suites PIT (9 ficheros) | **99 tests PASS** |
| Tests PostgreSQL reales `test_sector_pit_pg.py` (`SECTOR_PIT_PG_REQUIRED=1`) | **6 tests PASS, 0 skips** |
| `ruff check` sobre ficheros PIT | **PASS** |
| `mypy` sobre ficheros PIT | **PASS** |
| Captura PIT incluida en PR #132 | **NO** |
| Aceptación funcional PR #132 | **NO APROBADA** |

Precisión fundamental: todo lo reproducido se obtuvo sobre el **árbol local**, no sobre el contenido publicado de la PR #132.

## 3. Límites adversariales que delimitan lo garantizado

Estos matices **no anulan** los tests reproducidos; delimitan **qué garantizan** y qué no:

1. **Contadores y transacciones.** `inserted` contabiliza **inserciones ejecutadas**, no filas finalmente confirmadas. El rollback exterior demuestra `inserted=1` con **0 filas** persistidas. No invalida la atomicidad (el rollback revierte catálogo y observación juntos), pero **impide presentar el contador como observaciones persistidas**.
2. **Conflictos durante el refresh.** El **importador** aborta fail-closed (código `2`); el **refresh** registra una advertencia y puede terminar correctamente. Un conflicto **no equivale** a observación histórica aceptada. El **watcher no puede reconstruir** conflictos no persistidos, porque la restricción única impide dos filas para la misma identidad y fecha.
3. **Serialización del batch.** Existe un **lock global** sobre la sesión compartida, no un lock por instrumento. Evita el uso concurrente incorrecto de `AsyncSession`, pero serializa también las operaciones de red con Yahoo. Es una característica de **rendimiento/concurrencia**, **no** paralelismo por instrumento.

## 4. Gate 0: dos bloqueos estructurales

1. **Temporalidad PIT (`t0=2026-11-02`).** La fecha de adquisición forma parte de la validez PIT. Una observación descargada en diciembre con `retrieved_at` de diciembre **no demuestra disponibilidad** el 2 de noviembre. No debe retrofecharse ni usarse como evidencia histórica válida; la auditoría exige `date(retrieved_at) >= as_of` y `date(retrieved_at) <= t0` para filas con `as_of <= t0`.
2. **Orquestador de Gate 0.** El orquestador **no puede producir `PASS`** con la invocación actual: si la causalidad queda `NOT_RUN` porque no recibe `--pack` y `--decision-day`, el resultado global no puede ser `PASS`. Ejecutar la causalidad por separado **no equivale** a que el orquestador haya certificado el conjunto de gates. Conseguir datos sectoriales no basta: hay que resolver la ejecución completa de la auditoría causal antes de declarar Gate 0 superado.

## 5. Estado consolidado

| Frente | Estado |
| --- | --- |
| Captura PIT | implementación técnica **PASS comunicado** |
| Cobertura histórica verificable | **BLOCKED** |
| Gate 0 | **NO SUPERADO** |
| DÍA-D PR #132 | **NO APROBADA** |
| AUTO / PAPER | **SIN ACTIVACIÓN** |
| Documentación | registrada localmente (**sin commit**) |

La documentación está registrada localmente **sin commit** y la captura PIT continúa **fuera** de los ficheros publicados en la PR #132.

## 6. Conclusión

La decisión de **no añadir más complejidad** al subsistema de captura es acertada. La siguiente limitación ya no es la captura, sino la **disponibilidad de evidencia histórica con procedencia y temporalidad demostrables**.

Se mantienen separados dos asuntos:

1. **Cierre técnico de la captura PIT:** estabilizado según pruebas locales reproducidas, con los matices adversariales registrados.
2. **Cobertura histórica para `t0=2026-11-02`:** **BLOCKED** hasta disponer de una fuente que satisfaga los requisitos temporales y de procedencia.

La descarga actual de Yahoo **no es solución** para el histórico de noviembre, y no debe permitirse que los contadores de captura se interpreten como persistencia confirmada.

Dictamen operativo coherente: **BLOCKED / NO SUPERADO / NO APROBADA / SIN ACTIVACIÓN**. No hay justificación para abrir otra fase, modificar el plan ni autorizar merge o activación.
