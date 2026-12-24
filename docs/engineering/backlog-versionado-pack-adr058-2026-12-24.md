# Backlog versionado del pack — ADR-058 §19 — 2026-12-24

**Estado:** abierto en backlog, **no ejecutado**. Ninguna de estas tareas se
aplica sobre `analysis_pack_v2` ni sobre `analysis_engine_v2`. Cualquier cambio
exige abrir un contrato versionado nuevo (`analysis_pack_v3` o superior),
actualizar goldens de esa versión nueva y conservar intactos los goldens v2.

No se modifican umbrales 60/40, T1/T2, ponderaciones, estados ADR-058 ni
AUTO/PAPER/LIVE. Tampoco se abre ADR-059.2 por ejecutar este backlog.

## Reglas de versionado

1. **v2 congelado.** Las fichas y publicaciones `analysis_engine_v2` /
   `analysis_pack_v2` no cambian de significado ni de valor numérico.
2. **Versión nueva explícita.** Cada ítem se implementa en un pack/motor nuevo o
   con campo de contrato versionado que las fichas v2 no publiquen.
3. **Goldens separados.** Los vectores v2 siguen pasando sin editarse; la
   versión nueva añade su propia referencia y casos límite.
4. **Contrato temporal primero.** Si un ítem alimenta el diagnóstico o la
   simulación de mejora, debe declarar `availableAt` y respetar el corte as-of.
5. **Puerta humana.** La decisión de abrir cada contrato es del usuario. Este
   documento no autoriza por sí solo cambios de motor ni promociones.

## Ítems

### BK-PACK-01 — RSI en serie completamente plana

- **Situación actual:** `compute_rsi` devuelve `100.0` cuando `avg_loss == 0`,
  sin distinguir una subida constante de una serie plana (`avg_gain == 0` y
  `avg_loss == 0`).
- **Objetivo de contrato (a decidir al abrir la versión):** declarar la
  convención para serie plana (por ejemplo `50` neutro o `None` con hueco
  declarado) y documentar que una subida pura conserva su valor.
- **Alcance:** `compute_rsi` en versión nueva; caso de referencia en
  `analysis_pack_v2_reference.py`/nuevo golden v3; test de serie plana y de
  serie alcista pura.
- **No hacer en v2:** no alterar la salida numérica publicada actualmente por
  el pack v2 ni reescribir sus goldens.
- **Aceptación:** test nuevo falla con la convención vieja, pasa con la nueva;
  goldens v2 intactos; hueco o valor neutro declarado sin inventar sentimiento.

### BK-PACK-02 — ZigZag: fecha de confirmación del extremo

- **Situación actual:** `compute_zigzag` publica el precio del pivote extremo ya
  confirmado, pero no publica cuándo se confirmó. El índice del extremo puede
  coincidir con una vela cuyo pivote solo se conoce en una vela posterior.
- **Objetivo de contrato:** añadir `confirmationIndex` y `confirmationDate`
  (y, si aplica, `availableAt`) en la salida versionada de ZigZag, sin permitir
  que el tramo abierto repinte hacia atrás.
- **Alcance:** `compute_zigzag`/`compute_spec` en versión nueva, golden nuevo y
  test que verifique que la confirmación es posterior o igual al extremo y que
  no se usa información anterior a la confirmación.
- **No hacer en v2:** no añadir el campo al contrato v2 ya publicado ni
  modificar sus goldens.
- **Aceptación:** el pivote extremo conserva su fecha; la fecha de confirmación
  existe y es reproducible; el corte as-of excluye pivotes no confirmados.

### BK-PACK-03 — Pivots: trazabilidad OHLC, sesión y `availableAt`

- **Situación actual:** `_pivot_sets` calcula niveles con la vela anterior
  cerrada, pero el nivel publicado solo expone precio, método y familia. No
  publica el OHLC de esa vela, la sesión temporal ni `availableAt`.
- **Objetivo de contrato:** publicar la trazabilidad completa de la vela de
  referencia (OHLC), su sesión de mercado y `availableAt` (instante de
  disponibilidad posterior al cierre), manteniendo el nivel operable y su
  jerarquía de familias.
- **Alcance:** `analysis/levels_v1.py`, contrato de publicación versionado,
  goldens nuevos y tests de contrato temporal que demuestren que una vela no
  disponible en el as-of no genera nivel.
- **No hacer en v2:** no cambiar fórmulas de pivots ni añadir campos al
  contrato congelado v2.
- **Aceptación:** OHLC y sesión de la vela de referencia coinciden con datos
  de mercado; `availableAt` es explícito y coherente con la zona/cierre; los
  goldens v2 permanecen intactos.

## Estado de ejecución

Ningún ítem se ha implementado en este ciclo. Permanecen en backlog hasta que
el usuario autorice abrir el contrato versionado correspondiente.
