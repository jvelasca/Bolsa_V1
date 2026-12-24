# Línea base — correcciones de medición ficha ADR-058/059 — 2026-12-24

Punto de partida antes de tocar el motor de medición. El árbol de trabajo
contiene cambios sin commit de ciclos anteriores; no se creó commit ni se
reescribieron expedientes previos.

## Identidad

- HEAD: `c85ff9a13b570d5500d2d59abe22d01a142d47f4`
- Estado: árbol de trabajo modificado (125 entradas en `git status --short`).
- No se ejecutó arranque de API, workers, launcher ni migraciones sobre `bolsa_v1`.

## SHA-256 de ficheros auditados

Ver [`00-baseline-hashes.sha256.txt`](./00-baseline-hashes.sha256.txt).

## Sondas previas (funciones puras, sin cambios)

Ejecutadas con `PYTHONPATH=packages/py/analytics/src` antes de modificar código:

| Sonda | Resultado previo | Esperado tras corrección |
| --- | --- | --- |
| 20 barras semanales con calendario laborable | `in_progress`, `ambiguity=session_gap`, `barsObserved=20` | `threshold_held` |
| 20 cierres diarios con un festivo laborable ausente | `in_progress`, `ambiguity=session_gap`, `barsObserved=20` | `threshold_held` |
| `threshold_first` con cierre diario recuperado y segundo cierre adverso | `in_progress`, `barsObserved=2` | `invalidated` |

## Regla de trabajo

Corregir primero la medición (calendario/ventana y `threshold_first`),
consolidar regresión y solo después avanzar a scorecard versionado,
gobernanza inmutable, integración diagnóstico-simulador y noticias.
No se modifican umbrales 60/40, T1/T2, indicadores, ponderaciones ni
AUTO/PAPER/LIVE.
