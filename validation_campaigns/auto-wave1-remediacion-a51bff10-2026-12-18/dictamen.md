# Dictamen externo recibido — Evidencia local de remediación sobre `a51bff10`

- **Campaña:** `auto-wave1-remediacion-a51bff10-2026-12-18`
- **Fecha del registro:** 2026-12-18 (UTC+1)
- **Sujeto auditado:** commit publicado `a51bff109b1502afcaa8cda51a703de273d90e14` (`a51bff10`), rama `feat/dia-d-por-valor-simulador`; padre `d89cfe875c79f2e55e00a780d74840ddde36dfeb` (`d89cfe87`).
- **Estado:** registro documental de un dictamen externo recibido. Este documento **no reproduce ni audita** los resultados comunicados; no cierra ningún requisito ni modifica la gobernanza.
- **Naturaleza:** transcripción fiel del texto recibido; el anexo al final es la única parte añadida por esta campaña.

---

## Texto del dictamen recibido

Recibido. El commit a51bff10 cierra varias limitaciones que quedaron abiertas en la verificación anterior, especialmente la ejecución Linux de vectorbt y import-linter, la limpieza completa de ESLint y la validación real de los calendarios A-07.

Dictamen sobre los resultados comunicados

PASS local comunicado

| Área | Resultado |
| --- | --- |
| Python en Docker Linux | 8.404 passed, 15 skipped, 0 failed |
| import-linter | 4 contratos conservados, 0 rotos |
| vectorbt_optuna | 4 passed |
| Ruff / mypy | Sin incidencias; 666 ficheros revisados |
| Frontend | Typecheck OK; 423 archivos Vitest, 3.165 tests |
| ESLint | 0 errores, 0 warnings |
| E2E mock | 44 passed, 13 skipped |
| Calendarios A-07 | 8 manifiestos, digests y calendarios comprobados |
| Smoke estricto | Endpoints y UI responden con frescura basada en manifiestos |

Qué mejora respecto al cierre anterior

1. Entorno Python reproducible en Linux: desaparece la limitación local de Windows que impedía validar vectorbt e import-linter.
2. Calidad frontend: se eliminan los 24 warnings anteriores, sin ocultarlos mediante una relajación de reglas.
3. E2E: las pruebas de AUTO dejan de limitarse a comprobar aperturas superficiales y pasan a validar aserciones reales.
4. A-07: se incorporan calendarios por venue real y resolución fail-closed ante ambigüedades. El smoke se ejecuta con MARKET_CALENDAR_ALLOW_LEGACY=false, por lo que la evidencia comunicada no depende del fallback legacy.
5. Frescura: los estados current, stale y empty quedan diferenciados en los resultados comunicados.

Límites del dictamen

- Los resultados son locales, aunque se hayan ejecutado en Docker Linux. No equivalen a CI remoto verde.
- Los 13 E2E omitidos corresponden a Estudios, según lo indicado; no deben contarse como PASS.
- No he contrastado independientemente el commit a51bff10 en GitHub ni inspeccionado sus diffs.
- No se ha comunicado activación de AUTO/PAPER ni autorización de operaciones reales. Se mantiene la separación entre simulación DÍA-D y ejecución AUTO/PAPER.

Conclusión: con la evidencia que aportas, considero el cierre técnico local de esta tanda como PASS. No lo elevaría a certificación de CI, release ni autorización operativa. No he realizado cambios en el repositorio.

---

## Anexo de esta campaña — Observación de CI remoto

> Contenido añadido por la campaña de registro; **no forma parte** del dictamen externo reproducido arriba.

Consultado con `gh run list --commit a51bff109b1502afcaa8cda51a703de273d90e14`, los cuatro workflows disparados por el push de `a51bff10` figuran `completed` / `success` en GitHub:

| Workflow | Run | Estado | Inicio (UTC) |
| --- | --- | --- | --- |
| Python CI | [50324670154](https://github.com/jvelasca/Bolsa_V1/actions/runs/50324670154) | success | 2026-12-18T15:17:08Z |
| Frontend CI | [50324670379](https://github.com/jvelasca/Bolsa_V1/actions/runs/50324670379) | success | 2026-12-18T15:17:08Z |
| Fase 2 scientific | [50324670215](https://github.com/jvelasca/Bolsa_V1/actions/runs/50324670215) | success | 2026-12-18T15:17:08Z |
| Optimize lab | [50324670444](https://github.com/jvelasca/Bolsa_V1/actions/runs/50324670444) | success | 2026-12-18T15:17:08Z |

Esta observación no equivale a haber inspeccionado los diffs ni los logs de los jobs, y no altera los límites declarados en el dictamen.
