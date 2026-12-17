# Auditoría independiente H-A01-ISO-02 sobre `1a4248c3`

**Fecha:** 2026-12-17  
**Naturaleza:** auditoría independiente de solo lectura realizada directamente sobre el commit publicado en GitHub, no sobre una copia local ni sobre el estado anterior. No se realizaron cambios en GitHub, ficheros, campañas ni gobernanza por parte del auditor.  
**Sujeto auditado:** commit publicado `1a4248c36d90c3ea98477490cc9ab7bd55cf8e68`, rama `feat/dia-d-por-valor-simulador`.  
**Commit comparado:** `ad5fb80722f62ff93f091b9eb63957dd7eefb62f` → `1a4248c36d90c3ea98477490cc9ab7bd55cf8e68`.  
**Ámbito:** hallazgo `H-A01-ISO-02` (rechazo de espacios exteriores y comparación exacta del nombre de base en la auditoría PostgreSQL), alcance del commit, CI observado en el SHA publicado y estado de rama y gobernanza.

**Resultado:** **H-A01-ISO-02: PASS técnico provisional por inspección del código publicado y ejecución satisfactoria del job específico A-01 en CI.** La corrección es adecuada para el defecto concreto y sus pruebas están integradas en el commit publicado.

---

## 1. Identidad y alcance del commit

- La comparación `ad5fb807` → `1a4248c` confirma un único commit, con exactamente los dos ficheros declarados.
- No hay cambios adicionales de lógica fuera de `audit_pg.py` y sus pruebas.
- El commit contiene el cambio de código y los tests descritos; el mensaje y el trailer de coautoría coinciden con lo comunicado.

## 2. Revisión técnica del arreglo

La corrección aborda el defecto que había señalado:

- `normalize_pg_url()` ya no aplica `strip()` a la URL ni acepta espacios iniciales mediante `\s*`.
- `resolve_audit_database_url()` conserva el nombre de base tal como se parsea y rechaza espacios exteriores antes de aceptar el patrón permitido.
- La comparación con `current_database()` ya no recorta el nombre efectivo: compara el valor exacto con el destino esperado.
- La validación de configuración sigue ocurriendo antes de crear el engine. La prueba nueva sustituye `create_async_engine` por una función que falla si se invoca y comprueba que el callback no se ejecuta.

La batería añadida cubre espacios, tabuladores, CR y LF en ambos extremos del nombre, espacios exteriores de la URL y un nombre efectivo distinto con espacio inicial.

**Valoración del auditor:** el cambio corrige el fallo de normalización que motivó `H-A01-ISO-02`. La defensa queda mejor definida: no se valida una cadena normalizada para después conectar con otra representación del destino.

## 3. CI observado en el SHA publicado

Los workflows de push están asociados al commit exacto `1a4248c`.

| Job | Estado observado por el auditor |
| --- | --- |
| `a01-audit-pg` | SUCCESS |
| `lifecycle-pg` | SUCCESS |
| `grammar-discovery-pg` | SUCCESS |
| `paper-forward-pg` | SUCCESS |
| `fase2-battery` | SUCCESS |
| `quality` | En ejecución; Ruff, Import-linter y Mypy ya completados correctamente; Pytest seguía ejecutándose |
| `auto-v2-durable-pg` | En ejecución |

El job `a01-audit-pg` terminó correctamente, incluidos los pasos de PostgreSQL aislado, suite completa y controles para impedir skips silenciosos. Esto aporta la validación PostgreSQL que no pudo ejecutarse en el equipo local.

El auditor **no da todavía por verde el workflow Python completo**: dos jobs seguían en ejecución cuando consultó GitHub.

## 4. Estado de rama y gobernanza

- La comparación con `main` (`04796120`) indica que la rama publicada está 27 commits por delante y 0 por detrás. El nuevo commit no modifica `main`.
- El commit tampoco modifica campañas, audit-pack, dictamen ni matriz de aceptación.
- No hay motivo para alterar por esta corrección el estado de Gate 0, la autorización de AUTO/PAPER, los workers o la autorización de dinero real.

---

## Dictamen

**H-A01-ISO-02: PASS técnico provisional por inspección del código publicado y ejecución satisfactoria del job específico A-01 en CI.** La corrección es adecuada para el defecto concreto y sus pruebas están integradas en el commit publicado.

El auditor mantiene dos distinciones:

1. `H-A01-ISO-02` puede considerarse técnicamente resuelto, sujeto a registrar el dictamen correspondiente.
2. `A-01` global sigue sin cierre formal mientras no se complete su adjudicación y se mantenga la evidencia exigida por el protocolo.

El auditor no cambió GitHub, ficheros, campañas ni gobernanza.

---

## Nota de registro en el repositorio (no forma parte del dictamen original)

Esta nota documenta únicamente la observación posterior de CI realizada al registrar el dictamen en el repositorio, sin modificar el alcance ni el veredicto del auditor:

- Consulta de solo lectura a GitHub sobre el SHA exacto `1a4248c36d90c3ea98477490cc9ab7bd55cf8e68` el 2026-12-17.
- Workflow `Python CI`, ejecución `50018073857`: estado `completed`, conclusión `success`, 6/6 jobs en `success` (`quality`, `a01-audit-pg`, `auto-v2-durable-pg`, `grammar-discovery-pg`, `lifecycle-pg`, `paper-forward-pg`). Los dos jobs que el auditor observó en ejecución finalizaron en `success`.
- Workflow `Fase 2 scientific`, ejecución `50018074016`: estado `completed`, conclusión `success` (`fase2-battery` en `success`).
- Evidencia JSON de ambas ejecuciones: `validation_campaigns/auto-wave1-a01-h-iso-02-2026-12-17/artifacts/ci_python_run_50018073857.json` y `.../artifacts/ci_fase2_run_50018074016.json`.

Este registro no cambia la gobernanza: matriz maestra `0/65`, Gate 0 PIT histórico `BLOCKED`, A-01 sin cierre formal, PR #132 no aprobada, Ruta B no autorizada, AUTO/PAPER no autorizado, workers `OFF`, dinero real no autorizado.
