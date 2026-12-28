# Dictamen del diagnóstico de refutaciones sobre `cf23b393` — 2026-12-28

**Commit evaluado:** `cf23b393b7ec30cbff914f7e41bec60354c32fc7`  
**Rama:** `feat/adr-059-2-demo-empirica`  
**Push:** no realizado  
**`main`:** `04796120`  
**Veredicto:** **MEJORA EMPÍRICA NO DEMOSTRADA** — `8/8` hipótesis incumplen al menos una condición de aceptación

## Contenido

- [`dictamen-recibido.md`](dictamen-recibido.md): dictamen íntegro recibido.
- [`verificador-readonly.txt`](verificador-readonly.txt): salida del verificador
  independiente de solo lectura `tools/adr059_2_reaudit.py` tras ampliar sus
  comprobaciones documentales sobre este dictamen.

## Resumen del dictamen

El dictamen valora `cf23b393` como un avance de diagnóstico: identifica por qué
fracasó la primera campaña empírica y descubre una limitación funcional del
compilador experimental.

| Diagnóstico | Hipótesis |
| --- | --- |
| Sin efecto discriminante | 3 |
| Degradación real | 3 |
| Mejora insuficiente | 2 |

- Fallo universal (8/8): expectancy, robustez por activo, robustez por pliegue
  y comparaciones múltiples.
- Sin efecto discriminante (3/8): `rsi=21` y `analysis_pack_v3` dejan las
  métricas idénticas a la línea base; las 963 fichas examinadas mantienen
  dirección y estado sin cambios. El compilador vigente no traslada esos
  cambios al comportamiento analítico evaluado.
- Degradación real (3/8): `momentum` y umbrales 65/35 reducen cobertura
  operable y empeoran expectancy; se conservan como resultados negativos.
- Mejora insuficiente (2/8): `ma_smooth=1.25` sube el hit rate (+1,54 y +2,42
  pp), pero reduce cobertura, empeora expectancy y no supera las comparaciones
  múltiples.
- Independencia experimental: 8 experimentos registrados, 5 configuraciones
  únicas, 3 configuraciones replicadas en dos ciclos y 0 replicadas en tres; no
  equivale a ocho evidencias completamente independientes.

## Recomendaciones registradas

1. Auditar el compilador y demostrar que cada parámetro experimental modifica
   el componente previsto.
2. Añadir pruebas de sensibilidad para cada configuración.
3. Separar cambios inertes de cambios efectivos y no contabilizar como
   discriminantes las configuraciones idénticas a la línea base.
4. Investigar por qué todas las hipótesis fallaron en expectancy.
5. Revisar la robustez por activo, pliegue y condiciones de mercado.
6. Diseñar nuevas hipótesis solo tras el diagnóstico, con prerregistro y sin
   reutilizar el hold-out.

No se abre una segunda campaña de optimización ni se modifican el perfil de
referencia o las ponderaciones operativas.

## Estado de gobernanza

| Elemento | Estado |
| --- | --- |
| Commit | `cf23b393` |
| Rama | `feat/adr-059-2-demo-empirica` |
| Push | No realizado |
| `main` | `04796120` |
| Verificador | 7 PASS / 0 PARTIAL / 0 FAIL |
| Reproducibilidad | PASS comunicado |
| Hold-out | No abierto |
| Perfil promovido | Ninguno; 0 perfiles promovidos |
| ACK emitidos | 0 ACK emitidos |
| Ledger y base de datos | Sin cambios |
| `improvementDemonstrated` | `false` |
| `activationAllowed` | `false` |

La ampliación de `check_5_panel_api` mantiene los siete controles existentes. El
nuevo diagnóstico queda vinculado documentalmente al dictamen de campaña y a
la revisión diagnóstica de las ocho refutaciones.

## Dictamen final archivado

Se cierra la primera campaña como resultado negativo válido. El problema de
capacidad experimental —configuraciones que ni siquiera modifican el análisis
generado— debe investigarse antes de seguir optimizando el problema de
efectividad. Las restricciones `improvementDemonstrated=false` y
`activationAllowed=false` permanecen intactas.

## Referencias

- [Expediente de la campaña empírica](../adr059-2-demo-empirica-2026-12-28/README.md)
- [Dictamen de campaña](../adr059-2-demo-empirica-2026-12-28/dictamen-campana.md)
- [Revisión diagnóstica de las ocho refutaciones](../revision-diagnostica-campana-adr059-2-2026-12-28/README.md)
- [Dictamen de la campaña sobre `3cab643b`](../dictamen-3cab643b-adr059-2-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Verificador read-only](../../../../tools/adr059_2_reaudit.py)
- Salida archivada del verificador: [`verificador-readonly.txt`](verificador-readonly.txt)
