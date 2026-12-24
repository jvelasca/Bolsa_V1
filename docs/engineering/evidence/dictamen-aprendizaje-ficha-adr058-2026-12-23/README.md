# Contraste del dictamen de aprendizaje — ficha ADR-058 — 2026-12-23

Contraste de solo lectura entre el [dictamen recibido](./dictamen-recibido.md), el contrato aprobado y el código.
El dictamen declaró basarse en evidencia comunicada, no en una inspección independiente del repositorio.
Esta revisión sí inspecciona el código y los expedientes.

No se cambiaron umbrales 60/40, T1, pack, fórmulas ni AUTO. El JSON original no se reescribió.
No hay duodécima incorporación de goldens. No se implementó el motor de aprendizaje.

Gobernanza resultante: [ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md).

## Constancia de esta revisión

| Comprobación | Resultado |
| --- | --- |
| SHA-256 de [`replay-bbva-san.json`](../ficha-analisis-v2-2026-12-23/replay-bbva-san.json) | `5acd7650ac3a473bac6a16bb7e114bbf63e2503a1f79cafc8cb2d46b397e0786` (**MATCH**) |
| Goldens del pack | No se reabrieron. La cadena documental sigue cerrada. Evidencia previa: **32 passed** en la [revisión de premisas](../revision-premisas-ficha-adr058-2026-12-23/README.md) |
| Dictamen recibido | Conservado en [`dictamen-recibido.md`](./dictamen-recibido.md). No se reescribió |
| AUTO / PAPER / LIVE | Siguen fuera. La ficha no envía órdenes |

## Veredicto

El diagnóstico central del dictamen se sostiene: el motor de análisis y el de medición están desarrollados; el de aprendizaje y optimización está incompleto.

Hay tres cuestiones que el dictamen separa bien, y que el repositorio confirma:

1. Generar análisis: [`analysis_engine_v2`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py)
2. Medir desenlace: [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)
3. Aprender y optimizar: solo el bucle B de umbrales en [`improvement_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py)

La ficha cumple el contrato ADR-058 de medición. El pack está calculado, publicado y agrupado por familias. El autoaprendizaje permanente del requerimiento original no está implementado. El bucle vigente prueba umbrales, exige puertas y ACK humano.

La integración automática del texto original no está hecha, y no debe hacerse. El producto deseado es aprendizaje en segundo plano con ACK humano. AUTO sigue apagado.

## 1. Matriz del dictamen contrastada con el código

| Requerimiento original | Dictamen | Código / contrato | Veredicto de esta revisión |
| --- | --- | --- | --- |
| Priorizar una única dirección operativa | Cumplido | [`card_v1.py:73-97`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) · UI [`technical-analysis-card.tsx:204-205`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx) · API [`instrument_technical_analysis.py:1`](../../../../apps/api-python/src/bolsa_api/api/v1/routes/instrument_technical_analysis.py) | Cumple. La ficha no es una orden |
| Proponer umbral de invalidación | Cumplido | [`levels_v1.py:55-86`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v1.py) · ADR-058 §13 | Cumple. El umbral lo calcula el motor, no el LLM |
| Proponer objetivos de precio | Cumplido | [`levels_v1.py:89-114`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v1.py) | Cumple. T1/T2 por pivots de la vela anterior |
| Medir si se alcanza el objetivo | Cumplido | [`outcome_v1.py:266-279`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) | Cumple. Toque de T1 en velas posteriores |
| Medir si se conserva el umbral | Cumplido | [`outcome_v1.py:314-326`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) | Cumple v2. Distingue conservado, perforado e invalidado |
| Detectar invalidación | Cumplido | Dos cierres consecutivos adversos, direccionales · ADR-058 §8 | Cumple la corrección aprobada |
| Definir NEUTRO, EN CURSO y SIN OBJETIVO | Cumplido | [`card_v1.py:20-30`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) · [`card_v1.py:80-97`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) | Cumple. El original los dejaba pendientes |
| Utilizar el pack multindicador | Cumplido | [`votes_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py) · goldens del pack | Cumple el cálculo. P2-B y goldens ya lo acreditaron |
| Porcentajes de indicadores y medias | Cumplido | [`family_percent`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py) `:107-127` | Cumple. Familias alcistas / familias medidas |
| Evitar doble contabilización precio/media | Cumplido | [`votes_v1.py:6-7`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py) · ratios en `:141-154` | Cumple. Se publican y no votan |
| Cuatro métodos pivot | Cumplido | [`levels_v1.py:22-52`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v1.py) | Cumple. Standard, Woodie, Camarilla, Fibonacci |
| Evolución de la tasa de acierto | Parcial | Scorecard [`outcome_v1.py:485-543`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) · replay BBVA/SAN | Parcial. Hay medición. No hay mejora sostenida demostrada |
| Autoaprendizaje tras cada análisis | No cumplido | [`improvement_v1.py:16`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py) · disparo [`technical_analysis_service.py:144-159`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py) | No cumplido. El bucle no corre tras cada análisis y solo prueba umbrales |
| Adaptarse a cada activo y régimen | No cumplido | [P2-B](../auditoria-multindicador-p2b-2026-12-23/README.md): selección NO IMPLEMENTADO | No cumplido |
| Proponer, simular y validar mejoras | Parcial | Candidatos de umbral, puertas OOS/walk-forward, ACK | Parcial. Laboratorio de umbrales, no aprendizaje multivariable |
| Integrar automáticamente mejoras | No cumplido | `integratesAutomatically: false` [`improvement_v1.py:232`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py) · ACK [`technical_analysis_service.py:259-296`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py) | No cumplido frente al original. El producto deseado exige ACK; no integración sola |
| Noticias y fundamentales mediante IA | No acreditado | Canal existente: [`technical_analysis_news.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py) | Corregido: el canal existe. No es un analizador fundamental completo ni está validado históricamente |
| Separar acierto técnico de rentabilidad | Cumplido | Nota del scorecard `:543` · expectancy aparte `:542` | Cumple. SAN del replay: acierto alto y expectancy de referencia negativa |

## 2. Correcciones al dictamen tras inspeccionar el repositorio

### Noticias

No están ausentes. ADR-058 §17 y [`technical_analysis_news.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py) publican un bloque separado:

- Solo titulares con fecha de disponibilidad igual o anterior al as-of ([`:13-23`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py)).
- LLM local vía `AIGovernanceProxy` con `allow_cloud=False` ([`:74-77`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py)), prompt [`prompt_news_channel_v1.json`](../../../../packages/py/ai/src/bolsa_ai/prompts/prompt_news_channel_v1.json).
- Si no hay proveedor, heurística de titular declarada ([`:93-108`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py)).
- No modifica los porcentajes técnicos.

Los tests cubren el corte temporal ([`test_technical_analysis_news.py`](../../../../packages/py/application/tests/test_technical_analysis_news.py)). No cubren clasificación LLM, heurística ni validación histórica.

No hay resultados, balance ni motor fundamental en la ficha. El dictamen acierta al pedir un contrato propio de fuentes, fechas, disponibilidad, interpretación y validación histórica. No acierta al tratar el canal como inexistente.

### ACK e integración

El ACK actual existe. La UI muestra Aceptar mejora / Vetar cuando el estado es `awaiting_ack` ([`technical-analysis-card.tsx:299-322`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx)).

Huecos ya declarados y confirmados:

- El perfil activo no tiene `profileVersion` inmutable ([`save_profile`](../../../../packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/technical_analysis_repository.py) `:123-147`).
- El rollback es un solo nivel `previous` ([`technical_analysis_service.py:281-296`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).
- Un solo valor no puede promover el perfil global ([`:265-266`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).

### Alimentación del bucle

El texto original pedía que todos los análisis alimentaran el motor. El código hace otra cosa:

- El seguimiento solo corre si la publicación nació `in_progress` ([`technical_analysis_service.py:223-225`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).
- NEUTRO, SIN OBJETIVO y SIN UMBRAL nacen cerrados ([`card_v1.py:80-97`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py)) y no pasan por ese seguimiento.
- La simulación se dispara al cerrar una ficha que estaba en curso, si no hay propuesta `awaiting_ack` y hay ≥ 120 barras ([`:144-147`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).
- `_follow_card` declara ciclo cerrado cuando el estado entra en `TERMINAL_STATUSES` ([`:257`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)), que incluye INCONCLUSIVE y UMBRAL PERFORADO ([`outcome_v1.py:18-29`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)). Esos desenlaces pueden disparar la simulación de umbrales; no alimentan un diagnóstico de error por familia.
- Reanalizar sin un cierre nuevo no relanza la simulación.

### Candidatos e indicadores

[`CANDIDATE_THRESHOLDS`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py) solo declara `(65, 35)`, `(70, 30)` y `(55, 45)`. No hay selección de indicadores, ponderaciones ni regímenes.

El pack se calcula y se agrupa por familias. Precio/media se publica y no vota. La selección por activo y régimen sigue pendiente ([P2-B](../auditoria-multindicador-p2b-2026-12-23/README.md)).

DEMA y TEMA votan en el bloque de medias (`ma_smooth`), no en indicadores. El dictamen las agrupa con MACD y TRIX como fenómenos similares; el contrato ya las sacó del bloque de indicadores.

La simulación de mejora no pasa `as_of_bar_date`, `session_dates` ni `1h`. No modela costes, spread ni fill.

### Tasa de acierto

Replay BBVA/SAN ([expediente](../ficha-analisis-v2-2026-12-23/README.md)):

| Valor | N | Hit rate | Expectancy de referencia | R:R medio T1 |
| --- | ---: | ---: | ---: | ---: |
| BBVA | 248 | 90,73 % | +0,0433 R | 0,1769 |
| SAN | 247 | 85,83 % | −0,0229 R | 0,1957 |

Hay medición histórica. No hay evidencia de que la tasa mejore de manera sostenida. El candidato 55/45 quedó `rejected_by_gate`. Subir el acierto acercando T1 empeoraría la lectura económica. Esa distinción está en el contrato y en los números.

### AUTO

La frase final del dictamen pide un «sistema de trading automático supervisado». ADR-058, PROJECT_PREMISES §6.4 y §7, y la decisión de este ciclo mantienen AUTO/PAPER/LIVE apagados. La ficha no envía órdenes. El aprendizaje, cuando se construya, versionará el motor de análisis. No abre un plan de trading automático.

## 3. Qué existe hoy del bucle completo

| Etapa del dictamen | Estado en código |
| --- | --- |
| 1. Alimentación continua de todos los desenlaces | Parcial. Persistencia de fichas y scorecard. El bucle de mejora no consume neutros ni huecos como diagnóstico |
| 2. Diagnóstico por activo, régimen, horizonte, dirección y familia | No implementado |
| 3. Propuestas de parámetros, interpretaciones y ponderaciones | Parcial. Solo tres pares de umbral |
| 4. Simulación histórica y fuera de muestra | Parcial. Replay de umbrales, OOS 30 %, walk-forward en dos tramos. Sin costes ni hold-out de pack |
| 5. Puertas y ACK humano | Implementado de forma acotada. Sin identidad inmutable |
| 6. Nueva versión controlada con rollback | Parcial. ACK integra umbrales; rollback de un nivel `previous` |

Hoy solo existen, de forma acotada, simulación de umbrales, puertas y ACK. Faltan alimentación completa, diagnóstico, propuestas de pack/ponderación e identidad inmutable.

## 4. Programa posterior (ADR-059)

Este ciclo no implementa el motor. ADR-059 abre el programa, en este orden:

1. Alimentación y diagnóstico: todos los desenlaces, por activo, horizonte, dirección y familia.
2. Selección y optimización de familias/combinaciones, con hold-out temporal.
3. P2-A: otros valores y un tramo no usado para diseñar 60/40.
4. Identidad inmutable de versión, ACK y rollback de más de un nivel.
5. Contrato temporal de ZigZag y pivots, si aún no está cerrado cuando el aprendizaje los use como evidencia.
6. Contrato propio de noticias/fundamentales: fuentes, fechas, disponibilidad, interpretación y validación histórica.

P2-A baja respecto a la prioridad 2 del dictamen porque el primer recorte útil es diagnosticar fallos con la evidencia ya medida. P2-A entra en cuanto haya candidatos de pack.

## Qué no se hizo

- No se implementó diagnóstico, selección, simulación nueva ni ACK inmutable.
- No se retocaron umbrales, T1, pack, fórmulas ni AUTO.
- No se reescribió el JSON original ni el dictamen recibido.
- No se creó una duodécima incorporación documental de goldens.
- No se abrió el plan de trading automático.
- No cambió la UI. No hay verificación de navegador en este ciclo.

## Siguiente

El siguiente ciclo técnico es el primer recorte del motor de aprendizaje: alimentación y diagnóstico de todos los desenlaces. AUTO sigue fuera hasta un plan propio.
