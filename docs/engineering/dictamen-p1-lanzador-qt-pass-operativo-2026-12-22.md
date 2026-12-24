# Dictamen recibido — P1 del lanzador Qt: PASS operativo

> **Naturaleza:** expediente de **entrada**. Copia el dictamen externo actualizado
> del 2026-12-22 sobre la prueba operativa F5 posterior al dictamen de
> [`dictamen-p1-lanzador-qt-dia-d-cola-2026-12-22.md`](./dictamen-p1-lanzador-qt-dia-d-cola-2026-12-22.md).
> **No** es el dictamen de la parte autora. **No** reescribe ningún tag.
> **Objeto anclado de Git:** HEAD sigue en `v2.88.252-beta` → `c85ff9a13b570d5500d2d59abe22d01a142d47f4`.
> La corrección P1 y el diagnóstico de cola están en el árbol local, **sin commit**.
> **Resultado recibido:** P1 = **PASS operativo**. Ese resultado queda separado
> de la certificación de la release y de las verificaciones pendientes de DÍA-D.

**Evidencia aceptada por el auditor:**
[`evidence/lanzador-qt-p1-f5-2026-12-22/README.md`](./evidence/lanzador-qt-p1-f5-2026-12-22/README.md).

---

## Identidad declarada por el auditor

Esta nueva evidencia cambia el dictamen anterior: el P1 del lanzador Qt queda
verificado también mediante una prueba operativa contra un stack F5 ajeno, no
solo mediante tests unitarios.

El dictamen se emitió sobre lo aportado por la parte autora, no como certificación
independiente de un sello nuevo. El objeto Git permanece en el tag `.252`. La
corrección local no forma parte de ese objeto etiquetado.

| Elemento | Estado declarado |
| --- | --- |
| Lanzador Qt P1 | PASS operativo |
| Prueba contra stack F5 ajeno | PASS |
| Tests unitarios del supervisor | 5 passed |
| Banner `queued` en run real | No observado |
| Corrección incorporada a un commit | No |
| HEAD / tag | `v2.88.252-beta` |
| Certificación de release | No realizada |
| Cierre de PR #133 | No realizado |
| Autorización AUTO/PAPER/LIVE | No concedida |

## 1. Prueba operativa: PASS

**PASS operativo P1.**

La evidencia es consistente con el comportamiento esperado:

- `owned_app_running=False`: el lanzador reconoce que no es propietario de la APP.
- `restart_app()` y `stop_all()` devuelven `False` y abortan.
- El panel comunica correctamente que no puede detener la APP ajena.
- `stop_all()` deja explícitamente PostgreSQL en marcha.
- El cierre del panel no interrumpe el stack externo.

Las sondas antes/después confirman la continuidad de los procesos y servicios:

| Componente | Resultado |
| --- | --- |
| API `:8000` | PID 21544 conservado |
| Web `:5173` | PID 25236 conservado |
| PostgreSQL | Mismo `StartedAt`, healthy |
| API readiness y Web | HTTP 200 antes y después |
| `activationAllowed` | `false` antes y después |

Esto demuestra que las tres rutas de interacción probadas no interrumpieron la
APP ajena ni su base de datos.

## 2. Evidencia acumulada

| Verificación | Resultado |
| --- | --- |
| Tests unitarios del supervisor | 5 passed |
| Prueba operativa `restart_app()` | PASS |
| Prueba operativa `stop_all()` | PASS |
| Prueba operativa del cierre del panel | PASS |
| Persistencia de PostgreSQL | PASS |
| Persistencia de APP ajena | PASS |
| Comunicación visual del estado de propiedad | PASS |

**Dictamen P1:** corregido, cubierto por tests y verificado operativamente contra
un stack externo.

## 3. Reservas que permanecen

- El banner `queued` sigue sin observarse con un run real. No debe declararse esa
  comprobación realizada.
- La corrección permanece sin commit; por tanto, no está incorporada al objeto
  etiquetado `v2.88.252-beta`.
- HEAD sigue siendo el tag `.252`, según la constancia aportada.
- La prueba no certifica una release, no cierra PR #133 y no modifica las
  restricciones de activación.

## 4. Estado final del expediente

| Elemento | Dictamen |
| --- | --- |
| P1 del lanzador Qt | PASS operativo |
| Protección de APP ajena y PostgreSQL | Verificada |
| Tests del supervisor | PASS |
| Banner `queued` en run real | Pendiente |
| Incorporación de la corrección a un commit | Pendiente |
| Certificación de release | No realizada |
| Cierre de PR #133 | No realizado |
| Autorización AUTO/PAPER/LIVE | No concedida |

Las dos constancias locales identificadas son adecuadas para documentar el
resultado:

- [`dictamen-p1-lanzador-qt-dia-d-cola-2026-12-22.md`](./dictamen-p1-lanzador-qt-dia-d-cola-2026-12-22.md)
- [`evidence/lanzador-qt-p1-f5-2026-12-22/README.md`](./evidence/lanzador-qt-p1-f5-2026-12-22/README.md)

## 5. Dictamen global recibido

**P1 = PASS operativo.**

**Conclusión recibida:** el riesgo P1 identificado en `.252` queda resuelto y
probado en condiciones operativas reales. Lo correcto es registrar P1 = PASS,
manteniendo separado ese resultado del estado de certificación de la release y
de las verificaciones pendientes de DÍA-D.

Esto no equivale a certificar una release, cerrar PR #133 ni autorizar
activaciones.

## Nota posterior de la parte autora

Un dictamen documental posterior confirma que este expediente separa
correctamente el PASS operativo de la certificación de `.252`, conserva el
histórico y no convierte la prueba F5 en una certificación global. Ese
dictamen se emitió sobre la información aportada; declara que **no**
inspeccionó ficheros. El registro está en
[`dictamen-p1-lanzador-qt-expediente-documental-2026-12-22.md`](./dictamen-p1-lanzador-qt-expediente-documental-2026-12-22.md).
El veredicto recibido de este documento —**P1 = PASS operativo**— se conserva.
Ese registro posterior **no** certifica release, **no** cierra PR #133 y **no**
declara observado el banner `queued` en un run real.
