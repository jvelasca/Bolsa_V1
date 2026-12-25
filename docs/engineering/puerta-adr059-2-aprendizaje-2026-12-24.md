# Puerta separada ADR-059.2 — hipótesis y optimización — 2026-12-24

**Estado:** **CERRADA / NO ABIERTA**. Este documento describe la puerta y su
criterio de entrada; no concede autorización para abrir ADR-059.2 ni modifica
parámetros, pack, perfil o modos de ejecución.

## Condiciones necesarias (todas deben cumplirse)

1. **Fases previas cerradas.** Medición ADR-058 (calendario/venue, ventana,
   `threshold_first` con `1h`), scorecard versionado, `-1R` adverso separado,
   versionado inmutable con ACK/rollback, integración diagnóstico-simulador y
   validación contractual de noticias están implementados y con evidencia de
   regresión verde.
2. **Muestra cerrada suficiente en el ledger.** El ledger de diagnóstico debe
   tener al menos 20 fichas cerradas operables (`closedOperable >= 20`) y al
   menos 2 valores con muestra cerrada suficiente. Debe mostrarse N bruto y
   episodios no solapados; N bruto no equivale a observaciones independientes.
   Las fichas `in_progress`, `neutral`, `unmeasured` o `inconclusive` no
   rellenan ese mínimo.
3. **Diagnóstico reproducible.** El diagnóstico 059.1 (`diagnose_feed`) debe
   poder generarse con `diagnosisAsOf` explícito, conservar cobertura de
   estados y no incorporar información posterior al corte.
4. **Autorización expresa del usuario.** Debe existir una autorización que
   identifique ADR-059.2, el alcance permitido y la condición de parada. Sin
   esa autorización, la puerta permanece cerrada aunque exista muestra.
5. **Sin cambios pendientes de contrato.** Cualquier cambio de medición, pack o
   noticias debe cerrar antes; no se abre 059.2 sobre una medición inestable.

## Alcance permitido solo después de abrir la puerta

1. **Formulación de hipótesis desde diagnóstico 059.1.** Hipótesis explícitas,
   identificables y reproducibles; separación temporal entre generación y
   evaluación; resultado `CONFIRMADA`, `REFUTADA` o `INCONCLUSA`. No se cambian
   parámetros para hacer aparecer la hipótesis.
2. **Selección/optimización de familias y ponderaciones** solo después de las
   hipótesis y con hold-out temporal reservado. La promoción de cualquier
   candidato pasa por versiones inmutables de perfil y ACK humano.
3. **Resultado de replay no autoriza operación.** `activationAllowed` sigue
   `false`; AUTO, PAPER y dinero real requieren plan y aprobación propios e
   independientes.

## Prohibido mientras la puerta esté cerrada

- Formular hipótesis operativas o lanzar barridos de optimización.
- Cambiar umbrales 60/40, T1/T2, pesos o pack v2.
- Promocionar perfiles sin ACK o encender AUTO/PAPER/LIVE.
- Interpretar tests verdes de medición o replay como autorización de 059.2.

## Estado actual

- Último expediente de arranque registrado (2026-12-23): ledger con 10 filas,
  6 fichas `in_progress` y `closedOperable=0`; no se consultó la base viva en
  este ciclo de documentación.
- Conclusión: **muestra insuficiente y sin autorización expresa**. ADR-059.2
  continúa cerrada y la optimización no se inicia.
