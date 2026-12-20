# Premisa — Viaje en el tiempo DÍA-D por valor (estudio)

> **AsOf:** 2026-12-19 · **Estado:** ratificada para implementación.  
> **No** sustituye [LAB DÍA D](./backtesting-dia-d-premises-2026-07-31.md), [ADR-055](../adr/055-dia-d-walk-calendario-realidad-c.md), [ADR-056](../adr/056-dia-d-sim-walk.md) ni [PROJECT_PREMISES](../PROJECT_PREMISES.md).  
> Enlaza: [HELP.md](../HELP.md) · Simular valor `/auto/simular-valor`.

## 1. Para qué existe

Elegir un valor y una fecha pasada **D**. Evaluar, día a día hasta hoy, **el catálogo actual de estrategias con datos ≤ D** (no una reconstrucción de la versión histórica de la APP): análisis de estrategias, elección de las 3 mejores, optimización en Laboratorio, seguimiento de la evolución, cambio de estrategia cuando toque, compras y ventas según esas reglas, e informe de resultados. El resultado declara `pitCatalogBasis = current_catalog_evaluated_historically` junto con `catalogVersion` y `catalogHash`.

Ese informe **realimenta** la operativa de cada valor, también en tiempo real, con estudio técnico y fundamental.

Horizonte objetivo: últimos **5 años**, o el máximo de barras de mercado **certificadas**. Un recorte a unas pocas decenas de sesiones **no** es este estudio.

## 2. Datos de calidad primero

Ningún estudio largo se lanza ni se interpreta si el valor no tiene en BD:

- identidad canónica;
- venue y calendario coherentes;
- barras D1 alineadas con ese calendario (sin duplicados, OHLC coherente, sin fines de semana);
- `adj_close` declarado;
- profundidad suficiente, o máximo real declarado.

Hueco ≠ cero. Un valor que no pasa el gate **no** produce un análisis disfrazado de 5 años. ACS u otro histórico corto se repara con fuente, o se estudia solo en su tramo real, dicho en UI.

No se interpolan velas. No se retrofecha sector ni FA. No se inventa `retrieved_at`.

## 3. Un libro, opera Finalista #1

Un instrumento tiene **un** mandato abierto (ADR-020) y un techo de peso por valor. El estudio guarda **TOP-3**:

- **#1** opera (igual que AUTO con `autoAdoptTopRank = 1`);
- **#2 y #3** quedan de sucesión y vigilancia.

Rotación cuando el re-embudo produce otro #1 `lab_validated`, o cuando #1 se degrada (`autoRotateOnDegrade`). Tres libros paralelos no representan «haber operado con la APP».

## 4. Cambio de estrategia = re-embudo completo ≤ ese día

Probar → Coach TOP-3 → Lab → Revalidar → Finalistas, solo con barras e indicadores ≤ D.

Cadencia: **semana ISO**, más re-embudo inmediato si #1 se degrada o el tramo DÍA-D refuta. Cada re-embudo queda en el informe: fecha, TOP-3 anterior/nuevo, motivo.

El rescore semanal de un pool de `research_trials` fijado en T0 **no** es este re-embudo. El ledger de trials empieza el `2026-10-30`; el walk-forward **reconstruye** el embudo con datos ≤ D.

**Enmienda respecto a LAB C v1:** Verificar D→hoy sigue congelando #1 y prohibiendo re-Lab. El viaje por valor es **otro instrumento** y sí re-embuda.

## 5. FA filtra «qué»; TA decide «cuándo»

Mismo orden que el dictamen Estudio: EOD → gate → TOP → cartera → **FA distress nunca compra** (con posición: reduce). El ranking de estrategias sigue siendo técnico.

FA se reconstruye ≤ D (`build_fundamentals_as_of_from_pack`). Sin pack de estados ≤ D, el hueco se declara y **no se compra** (UNKNOWN no es «pasa»).

## 6. Dos experimentos, dos equities, nunca mezclados

| Experimento | Qué congela / qué reconstruye | Etiqueta obligatoria |
| --- | --- | --- |
| **Contrafactual / hindsight** | Estrategia, política y Finalistas de **hoy**. Mercado ≤ cada D. Fill apertura D+1. | «Si hoy aplicara estas reglas hacia atrás». No es lo que AUTO habría elegido en 2021. |
| **Walk-forward / catálogo actual evaluado históricamente** | En D arranca el embudo del catálogo actual con datos ≤ D. Opera #1. Re-embudo semanal o por degradación. FA y dictamen ≤ D. | Walk-forward. Si falta mercado o FA PIT, el tramo queda **parcial / no certificable**. |

El límite del horizonte es el histórico de mercado **certificado**, no la fecha en que se grabó un trial. `strategy_pit_available_from` puede acotar el walk-forward **antiguo basado en ledger**. **No** recorta el contrafactual si la estrategia actual es resoluble y las barras pasan el gate.

## 7. Informe mínimo

Curva de equity, P&L neto, buy & hold, exceso, fills, TOP-3 y rotaciones, vetos FA, solicitado vs simulado vs motivo, huecos declarados, base de precios (`close` / `adj_close`).

## 8. Realimentación automática, con diario

Tras un run **certificable**, la APP aplica sola los cambios de operativa **virtual**: nueva Finalista #1, re-Lab, veto FA, peso o congelar compras AUTO, revisión de dictamen.

Cada cambio registra: qué, cuándo, por qué, antes/después, `runId`, experimento y evidencia.

Un run **parcial** solo informa: no escribe operativa. Replay favorable no es PAPER ni autoriza dinero real. Dinero virtual (PROJECT_PREMISES §7).

## 9. Default de UI

Horizonte explícito: **1 año / 5 años / máximo certificado**. Dejar de sugerir 30 días como estudio. El valor se elige en un listado de Cartera/Estudio, con buscador (además del símbolo manual). Mostrar solicitado vs simulado vs motivo. Resultados, métricas y exportación llevan la etiqueta del experimento (walk-forward o contrafactual). Si el valor no pasa calidad, el botón no lanza el análisis.

## 10. Orden de entrega

1. Calidad de datos en BD.  
2. Estudio por valor (contrafactual usable; después walk-forward con embudo reconstruido).  
3. Realimentación automática con diario.  
4. Misma regla en tiempo real.  
5. Cartera AUTO 4–5 años (Fase 0): un `C_ref`, un libro, checkpoints, universo y sector PIT. **Después** del estudio por valor y solo con universo certificado.

## 10b. Contrato aplazado — cartera AUTO 4–5 años

Este ciclo **no** lanza la cartera 4–5 años. El contrato que queda listo es:

- un `C_ref` y un libro (nunca mezclar contrafactual y walk-forward);
- universo solo con valores que pasan el gate de calidad;
- checkpoints semanales y huecos declarados (sector PIT / FA);
- sin interpolar barras, sin retrofechar sector ni FA;
- dinero virtual; replay favorable ≠ PAPER ≠ dinero real.

La implementación se abre solo después del estudio por valor y con el universo certificado.

## 11. Instrumentos que no son este viaje

- **LAB DÍA D / Verificar D→hoy:** embudo ≤ D y replay de #1 congelada en sandbox LAB.
- **DÍA-D AUTO:** declarado vs ejecutado vs OOS en un día.
- **Walker ADR-055:** observa; no opera.
- **Sim Walk ADR-056** (libro virtual, fill D+1) es el motor de ejecución del viaje; el estudio de producto exige además gate de calidad, horizonte largo, embudo, FA y realimentación.
