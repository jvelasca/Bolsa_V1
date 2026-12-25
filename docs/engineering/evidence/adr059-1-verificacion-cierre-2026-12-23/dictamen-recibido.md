# Dictamen recibido — ADR-059.1 cierre — 2026-12-23

ADR-059.1 supone un avance funcional importante: ya no se limita a medir el resultado de las fichas, sino que construye una base de diagnóstico para investigar por qué se producen esos resultados. La separación de responsabilidades sigue siendo correcta:

- ADR-058: genera y evalúa la ficha técnica publicada, sin reescribirla.
- ADR-059.1: alimenta el ledger y diagnostica los desenlaces.
- ADR-059.2: formulará hipótesis a partir del diagnóstico.
- Bucle B: continúa siendo el único mecanismo de promoción.
- AUTO/PAPER/LIVE: permanecen apagados.

Hay, no obstante, cuatro aspectos que considero importantes antes de dar ADR-059.1 por cerrado.

## Puntos que deben quedar demostrados

1. **Reconstrucción temporal real.** El ledger tiene una fila vigente por ficha. Hay que comprobar que el diagnóstico con un corte temporal reconstruye lo que se conocía entonces, incluso cuando una ficha pasó de EN CURSO a un desenlace definitivo. Si se sobrescribe la fila sin conservar historial o eventos, un filtro por fecha de actualización no garantiza esa reconstrucción.

2. **Idempotencia y correcciones.** Reprocesar una ficha no debe duplicar observaciones ni episodios. También debe quedar definido cómo se corrige un desenlace si cambia la evidencia de origen, conservando trazabilidad.

3. **Independencia estadística.** Los N brutos y los episodios no solapados deben mantenerse separados. Los 248/247 resultados históricos no representan 248/247 observaciones independientes: el diagnóstico debe evitar que las ventanas solapadas inflen la confianza.

4. **Tratamiento de estados.** Es correcto que EN CURSO no compute como error e INCONCLUSIVE no se fuerce a acierto o fallo. También debe evitarse que una ventana abierta desaparezca silenciosamente del diagnóstico.

## Sobre ADR-059.2

Me parece el siguiente recorte adecuado, pero debe comenzar formulando hipótesis, no modificando parámetros.

Propongo estas restricciones:

| Área | Condición |
| --- | --- |
| Origen | Exclusivamente diagnóstico ADR-059.1 |
| Hipótesis | Explícitas, identificables y reproducibles |
| Comparaciones | Por activo, horizonte, dirección, régimen y familia |
| Validación | Separación temporal entre generación y evaluación |
| Muestras | N bruto y episodios independientes visibles |
| Resultado | CONFIRMADA, REFUTADA o INCONCLUSA |
| Promoción | Exclusivamente mediante bucle B y ACK |
| ADR-058 | Sin modificaciones |

## Sobre la migración 085

No confundiría que el código y los tests estén preparados con que el ledger esté persistido en la base local. Son dos estados distintos:

- Implementación: según lo comunicado, migración y batería de 66 tests completadas.
- Persistencia local: pendiente de aplicar la migración 085 y verificar su resultado.

No aplicaría esa migración como parte automática del cierre documental. Primero comprobaría la base de destino, el estado de Alembic, las precondiciones y las posibilidades de recuperación.

## Dictamen provisional

ADR-059.1 es un candidato razonable a cierre funcional según los cambios y resultados comunicados, pero no lo consideraría verificado independientemente sin revisar el código, la migración, las pruebas y el mecanismo de reconstrucción temporal.

El criterio rector para ADR-059.2 debería ser muy claro: encontrar patrones que generalicen fuera de la muestra que los hizo parecer buenos, no descubrir retrospectivamente combinaciones que expliquen el pasado.
