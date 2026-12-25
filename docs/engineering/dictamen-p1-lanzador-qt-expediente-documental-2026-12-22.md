# Dictamen recibido — expediente documental del P1 del lanzador Qt

> **Naturaleza:** expediente de **entrada**. Copia el dictamen externo del
> 2026-12-22 sobre la separación documental posterior a
> [`dictamen-p1-lanzador-qt-pass-operativo-2026-12-22.md`](./dictamen-p1-lanzador-qt-pass-operativo-2026-12-22.md).
> **No** es el dictamen de la parte autora. **No** reescribe ningún tag.
> **Objeto anclado de Git:** HEAD sigue en `v2.88.252-beta` → `c85ff9a13b570d5500d2d59abe22d01a142d47f4`.
> La corrección P1, el diagnóstico de cola y las constancias están en el árbol
> local, **sin commit**.
> **Resultado recibido:** el expediente documenta correctamente el cierre
> técnico del P1. El auditor declara que **no** inspeccionó ficheros ni el
> repositorio en esa respuesta.

---

## Identidad declarada por el auditor

El dictamen se emitió sobre la información aportada por la parte autora, no
como inspección independiente de ficheros ni como certificación de un sello
nuevo. Queda establecido el siguiente estado, según esa información:

**P1 del lanzador Qt:** PASS operativo, documentado en un dictamen posterior
independiente de la certificación de release.

## 1. Separación documental

El auditor da por correcta esta separación:

- [`dictamen-p1-lanzador-qt-dia-d-cola-2026-12-22.md`](./dictamen-p1-lanzador-qt-dia-d-cola-2026-12-22.md)
  conserva el veredicto histórico de cobertura unitaria y enlaza al dictamen
  posterior.
- [`dictamen-p1-lanzador-qt-pass-operativo-2026-12-22.md`](./dictamen-p1-lanzador-qt-pass-operativo-2026-12-22.md)
  recoge el PASS operativo, las sondas F5 y las reservas pendientes.
- El [`README.md`](./evidence/lanzador-qt-p1-f5-2026-12-22/README.md) de
  evidencias F5 apunta al dictamen actualizado.

## 2. Estado consolidado recibido

| Elemento | Estado |
| --- | --- |
| P1 lanzador Qt | PASS operativo |
| Protección de APP ajena y PostgreSQL | Verificada |
| Tests del supervisor | PASS |
| Banner `queued` en run real | Pendiente |
| Commit de la corrección | Pendiente |
| HEAD | `c85ff9a1` (`v2.88.252-beta`) |
| Certificación de release | No realizada |
| Cierre de PR #133 | No realizado |
| Activación AUTO/PAPER/LIVE | No autorizada |

## 3. Dictamen global recibido

**Conclusión recibida:** el expediente documenta correctamente el cierre
técnico del P1 sin atribuir esa corrección al contenido de `.252`, sin alterar
el histórico y sin convertir una prueba operativa localizada en una
certificación global.

**Límite declarado por el auditor:** no inspeccionó los ficheros ni el
repositorio en esa respuesta; el estado anterior es una consolidación de los
datos aportados.

Esto **no** equivale a certificar una release, **no** cierra PR #133 y **no**
declara observado el banner `queued` en un run real.

## Nota posterior de la parte autora

Tras recibir este dictamen se inspeccionaron el árbol local y Git. Esa
inspección **no** sustituye el dictamen recibido.

| Comprobación local | Resultado |
| --- | --- |
| HEAD y tag `v2.88.252-beta` | `c85ff9a13b570d5500d2d59abe22d01a142d47f4` |
| Defecto P1 en el tag `.252` | Sigue presente: `restart_app()` ignora el resultado de `stop_app()` y llama a `stop_db()`; `stop_all()` detiene PostgreSQL aunque `stop_app()` falle |
| Corrección en el árbol local | Presente en `supervisor.py` y `ui_main.py`; tests en `apps/launcher/tests/`; **sin commit** |
| Tests del supervisor | `pytest apps/launcher/tests/test_supervisor_stop_policy.py -q` → **5 passed in 0.04s** |
| PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) | `OPEN`, sin merge, HEAD `c85ff9a1` |
| Separación documental | Los tres ficheros citados existen y se enlazan entre sí |

La corrección P1 **no** forma parte del objeto etiquetado `.252`. Esta nota
**no** certifica release, **no** cierra PR #133, **no** declara observado el
banner `queued` y **no** autoriza AUTO, PAPER ni LIVE.
