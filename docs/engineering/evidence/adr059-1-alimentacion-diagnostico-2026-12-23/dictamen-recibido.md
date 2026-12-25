# Dictamen recibido — ADR-059 primer recorte — 2026-12-23

Esta actualización corrige una distinción importante: ADR-058 mide; ADR-059 debe aprender. La separación entre ambos contratos es acertada y evita modificar un sistema de medición ya validado para intentar incorporar capacidades que pertenecen a otro subsistema.

Mi valoración del nuevo estado es favorable, con una condición: el primer recorte de ADR-059 debe construir una base de aprendizaje completa y auditable, no limitarse a registrar resultados para mostrarlos posteriormente.

## 1. Estado corregido

| Área | Dictamen actualizado |
| --- | --- |
| ADR-058: medición técnica | Sostenida |
| Goldens del pack | SHA declarado MATCH |
| Canal de noticias | Existe, pero no es análisis fundamental completo |
| Validación histórica de noticias | Pendiente |
| Aprendizaje tras cada análisis | No implementado |
| Bucle de pruebas de umbrales | Parcialmente implementado |
| Promoción mediante ACK humano | Requisito obligatorio |
| Integración automática sin ACK | No implementada y no deseada |
| AUTO/PAPER/LIVE | Apagados |
| ADR-059 | Programa de aprendizaje abierto |
| Primer recorte | Alimentación y diagnóstico de desenlaces |

## 2. El primer recorte de ADR-059: alimentación y diagnóstico

Este recorte debe resolver una pregunta fundamental:

¿Puede la APP aprender de todos los desenlaces de ADR-058 sin alterar el análisis que ya fue publicado?

Condiciones de aceptación propuestas:

| Requisito | Condición de aceptación |
| --- | --- |
| Alimentación completa | Recoger todos los desenlaces, no solamente los positivos |
| Identidad | Vincular cada resultado con la ficha, activo y versión exacta del análisis |
| Integridad temporal | Conservar publicación, disponibilidad de datos y fecha de resolución |
| Idempotencia | No contabilizar dos veces un mismo desenlace |
| Estados | Diferenciar objetivo alcanzado, invalidación, umbral conservado, neutro, inconcluso y ventanas todavía abiertas |
| Diagnóstico | Identificar errores y aciertos por activo, dirección, régimen y familia |
| Trazabilidad | Poder reconstruir por qué se obtuvo cada diagnóstico |
| Aislamiento | No modificar fórmulas, fichas históricas, umbrales ni resultados publicados |

Precauciones:

1. No confundir ausencia de desenlace con fracaso. Una ficha EN CURSO no es un error. INCONCLUSIVE no se convierte en acierto o fallo.
2. Evitar la fuga de información temporal. El diagnóstico solo puede utilizar información disponible cuando se ejecuta.
3. Evitar contar ventanas solapadas como observaciones independientes.

## 3. Qué no debe hacer todavía ADR-059

- Cambios automáticos de indicadores.
- Nuevas ponderaciones.
- Optimización de periodos.
- Selección automática de estrategias.
- Modificaciones de la ficha ADR-058.
- Promoción de propuestas.
- Activación de AUTO/PAPER/LIVE.

## 4. Secuencia recomendada

1. ADR-059.1 — Alimentación y diagnóstico
2. ADR-059.2 — Generación de hipótesis
3. ADR-059.3 — Simulación comparativa
4. ADR-059.4 — Evaluación de generalización
5. ADR-059.5 — Promoción supervisada

## 5. Límites de gobernanza

- ADR-058 continúa siendo el contrato de medición.
- ADR-059 no modifica retroactivamente fichas publicadas.
- La ejecución silenciosa no significa promoción silenciosa.
- Ninguna mejora se integra sin ACK humano.
- AUTO/PAPER/LIVE permanecen apagados.
- No se modifica la gobernanza de trading mediante este programa.

## Dictamen

ADR-059 tiene una justificación técnica clara y el primer recorte está bien elegido.

La alimentación y el diagnóstico son el prerrequisito lógico de cualquier aprendizaje posterior. Optimizar antes de disponer de un registro completo de resultados produciría un sistema que aprende sobre una muestra potencialmente sesgada.

El primer recorte se consideraría terminado únicamente cuando pueda demostrarse que todos los desenlaces están recogidos, clasificados, vinculados a su versión de análisis y reproducibles, sin modificar ADR-058.

La siguiente evidencia útil ya no debería ser otro dictamen documental repetitivo: debería ser una batería de pruebas de ADR-059.1 con resultados, cobertura de estados, integridad temporal y trazabilidad verificables.
