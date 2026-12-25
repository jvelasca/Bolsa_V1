# Dictamen recibido — P1 del lanzador Qt y cola DÍA-D

> **Naturaleza:** expediente de **entrada**. Copia el dictamen externo del 2026-12-22
> sobre la corrección local posterior a `v2.88.252-beta`.
> **No** es el dictamen de la parte autora. **No** reescribe ningún tag.
> **Objeto anclado de Git:** HEAD sigue en `v2.88.252-beta` → `c85ff9a13b570d5500d2d59abe22d01a142d47f4`.
> La corrección P1 y el diagnóstico de cola están en el árbol local, **sin commit**.
> **Resultado recibido:** corrección técnicamente cubierta por tests, pendiente entonces
> de verificación de integración en ejecución real.

---

## Identidad declarada por el auditor

El dictamen se emitió sobre lo aportado por la parte autora, no como certificación
independiente de un sello nuevo.

| Elemento | Estado declarado |
| --- | --- |
| Lanzador Qt P1 | Cubierto a nivel unitario |
| Integración con stack F5 real | No probada en el momento del dictamen |
| Fail-closed de DÍA-D | 4 tests reportados |
| Mensajes de cola y worker | 104 tests Vitest reportados |
| Banner `queued` en run real | No observado |
| Navegación y run terminado | Comprobados en navegador |
| Escrituras de prueba en BD | No realizadas |

## 1. Lanzador Qt: P1

La regla de abortar ante un `stop_app()` fallido se considera adecuada:

- `restart_app()` no debe tocar PostgreSQL ni intentar levantar otra APP si no ha
  conseguido detener la existente.
- `stop_all()` debe conservar la BD cuando no puede detener la APP ajena.
- El panel debe reflejar esa condición y no prometer un apagado que no ha ocurrido.

Los 5 tests del supervisor respaldan la lógica. No haber probado **Reiniciar APP**
ni **Detener todo** contra un stack F5 evita una intervención potencialmente
destructiva, pero deja sin demostrar el comportamiento integrado con procesos reales.

**Dictamen:** P1 cubierto a nivel unitario; validación operativa real pendiente.
No se considera un defecto abierto sin más, ni una prueba de integración completa.

## 2. DÍA-D: estado de cola

La distinción se considera correcta:

- `queued` + `canProcess === true`: espera normal de turno.
- Consumidor no disponible: aviso de worker apagado.
- Run terminado: no debe mostrar avisos de cola ni de motor apagado.

Hay una limitación explícita: el nuevo banner no se ha observado con un run
`queued` real. Es correcto no generar uno solo para probar la interfaz si eso
implica escribir en la BD. La prueba pendiente puede hacerse con un fixture o
mock controlado, sin introducir escrituras.

## 3. Alcance de las evidencias en el dictamen

| Aspecto | Dictamen |
| --- | --- |
| Protección de PostgreSQL ante APP ajena | Cubierta por tests unitarios |
| Integración con stack F5 real | No probada |
| Fail-closed de DÍA-D | 4 tests reportados |
| Mensajes de cola y worker | 104 tests reportados |
| Banner `queued` observado en ejecución real | No |
| Navegación y estado de run terminado | Comprobados en navegador |
| Escrituras de prueba en BD | No realizadas |

## 4. Dictamen global recibido

**Corrección P1 cubierta por tests.**

La corrección elimina el riesgo lógico identificado en `restart_app()` y
`stop_all()`, según los cambios y resultados descritos. La interfaz también evita
confundir una cola normal con un consumidor detenido.

Reservas que el auditor mantiene en el expediente:

1. No declarar probada la interacción con un stack externo real.
2. No declarar observado el banner `queued` en un run real.
3. No confundir los tests de fail-closed con una autorización para activar el worker.
4. Mantener intactas las restricciones de AUTO/PAPER y `activationAllowed=false`.

**Conclusión recibida:** avance favorable y coherente con el diseño fail-closed.
La corrección P1 puede registrarse como implementada y cubierta por tests, con
las dos limitaciones de verificación anteriores. Esto no equivale por sí solo a
certificar una release, cerrar PR #133 ni autorizar activaciones.

## Nota posterior de la parte autora

Tras este dictamen se ejecutó una prueba operativa contra el stack F5 que ya
estaba en marcha. El resultado medido está en
[`evidence/lanzador-qt-p1-f5-2026-12-22/README.md`](./evidence/lanzador-qt-p1-f5-2026-12-22/README.md).
Esa prueba cierra el hueco de integración F5 para el árbol local. **No** observa
el banner `queued` en un run real y **no** certifica release.

Un dictamen posterior registra **P1 = PASS operativo**. El veredicto histórico
de este documento —P1 cubierto a nivel unitario; validación operativa real
pendiente— se conserva. El dictamen actualizado está en
[`dictamen-p1-lanzador-qt-pass-operativo-2026-12-22.md`](./dictamen-p1-lanzador-qt-pass-operativo-2026-12-22.md).
Ese registro **no** certifica release, **no** cierra PR #133 y **no** declara
observado el banner `queued` en un run real.

Un dictamen documental posterior da por correcta esa separación. El veredicto
histórico de este documento se conserva. El registro está en
[`dictamen-p1-lanzador-qt-expediente-documental-2026-12-22.md`](./dictamen-p1-lanzador-qt-expediente-documental-2026-12-22.md).
Ese dictamen **no** reescribe este veredicto, **no** certifica release y **no**
declara observado el banner `queued`.
