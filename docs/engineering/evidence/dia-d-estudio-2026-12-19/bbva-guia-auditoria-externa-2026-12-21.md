# Guía de auditoría externa — evidencia DÍA-D BBVA (2026-12-21)

Esta guía permite a un auditor externo descargar desde GitHub el paquete BBVA, verificar su integridad y recalcular sus afirmaciones sin acceso a la base de datos, a la API local ni al worker. El código y los datos publicados son la única fuente necesaria para ejecutar el verificador offline.

## 1. Referencias de publicación

- Repositorio público: [jvelasca/Bolsa_V1](https://github.com/jvelasca/Bolsa_V1)
- Rama de trabajo: `feat/dia-d-por-valor-simulador`
- PR de seguimiento: [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) (permanece `OPEN`, sin fusionar; `main` intacta en `04796120dc9148faea3963c9b0f295ce0d3a6d8b`)
- Directorio de evidencia: `docs/engineering/evidence/dia-d-estudio-2026-12-19/`
- Verificador offline: `apps/api-python/scripts/dia_d_bbva_evidence_audit.py`

Use siempre un **SHA de commit fijo** (no una rama móvil) para la descarga. El SHA de los commits de código y evidencia, los enlaces de CI y el comentario de cierre se registran en el [acta de cierre](acta-cierre-estudio-dia-d-bbva-2026-12-21.md) §8 y en el comentario de handoff del PR.

## 2. Descarga y verificación desde GitHub

Requisitos: Python 3.12+ (el verificador solo usa biblioteca estándar) y conectividad HTTP. Sustituya `SHA` por el commit publicado que figure en el acta.

### 2.1. Bash / Linux / macOS

```bash
SHA=<commit_publicado>
BASE="https://raw.githubusercontent.com/jvelasca/Bolsa_V1/${SHA}"
DIR="docs/engineering/evidence/dia-d-estudio-2026-12-19"
mkdir -p bbva-evidence

for f in \
  bbva-evidence-manifest.json \
  bbva-sim-A-estudio_20.json \
  bbva-sim-A-estudio_concentrado.json \
  bbva-sim-B-estudio_20.json \
  bbva-sim-B-estudio_concentrado.json \
  bbva-policy-snapshot-antes-despues.json \
  smoke-estudio-BBVA-2026-12-21.json \
  bbva-ui-aviso-politica-deshabilitada-2026-12-21.png \
  bbva-ui-sim-A-estudio-concentrado-2026-12-21.png \
  bbva-ui-sim-B-estudio-concentrado-2026-12-21.png \
  bbva-validacion-dia-d-2026-12-21.md; do
  curl -fsSL "${BASE}/${DIR}/${f}" -o "bbva-evidence/${f}"
done

curl -fsSL "${BASE}/apps/api-python/scripts/dia_d_bbva_evidence_audit.py" \
  -o dia_d_bbva_evidence_audit.py
python dia_d_bbva_evidence_audit.py --evidence-dir bbva-evidence
```

### 2.2. PowerShell / Windows

```powershell
$Sha = "<commit_publicado>"
$Base = "https://raw.githubusercontent.com/jvelasca/Bolsa_V1/$Sha"
$Dir = "docs/engineering/evidence/dia-d-estudio-2026-12-19"
New-Item -ItemType Directory -Force bbva-evidence | Out-Null

$files = @(
  "bbva-evidence-manifest.json",
  "bbva-sim-A-estudio_20.json",
  "bbva-sim-A-estudio_concentrado.json",
  "bbva-sim-B-estudio_20.json",
  "bbva-sim-B-estudio_concentrado.json",
  "bbva-policy-snapshot-antes-despues.json",
  "smoke-estudio-BBVA-2026-12-21.json",
  "bbva-ui-aviso-politica-deshabilitada-2026-12-21.png",
  "bbva-ui-sim-A-estudio-concentrado-2026-12-21.png",
  "bbva-ui-sim-B-estudio-concentrado-2026-12-21.png",
  "bbva-validacion-dia-d-2026-12-21.md"
)
foreach ($f in $files) {
  Invoke-WebRequest -UseBasicParsing "$Base/$Dir/$f" -OutFile "bbva-evidence/$f"
}
Invoke-WebRequest -UseBasicParsing "$Base/apps/api-python/scripts/dia_d_bbva_evidence_audit.py" `
  -OutFile "dia_d_bbva_evidence_audit.py"
python dia_d_bbva_evidence_audit.py --evidence-dir bbva-evidence
```

La descarga también puede hacerse con `git clone`/`git archive` del commit fijo; en ese caso ejecute el verificador indicando `--evidence-dir` del checkout. Los ficheros de texto en Git/GitHub están en LF; en un checkout Windows con CRLF el verificador normaliza CRLF→LF para texto y mantiene los PNG byte a byte.

### 2.3. Lectura del resultado

- Código de salida **0** y `"ok": true`: todos los checks pasaron.
- Código de salida **2** y `"ok": false`: consulte `failures`; cada fallo indica el check y el valor observado.
- La salida es JSON determinista con `summary` (`checks`, `passed`, `failed`, `matrixCases`), `matrix` (resumen recalculado por caso), `checks` (lista de id/ok) y `failures`.
- Ejemplo mínimo para comprobar el resultado:

```bash
python dia_d_bbva_evidence_audit.py --evidence-dir bbva-evidence > bbva-audit-report.json
echo $?   # 0 = PASS, 2 = FAIL
```

El verificador **no** usa `git`, `requests`, base de datos ni red: solo lee los ficheros del directorio indicado y el manifiesto.

## 3. Qué recalcula el verificador

| Área | Comprobación independiente |
|---|---|
| Manifiesto | `schemaVersion`, algoritmo SHA-256, 10 ficheros requeridos sin duplicados, ruta relativa segura, bytes y SHA-256 canónicos (LF en texto, crudo en PNG), digests de política declarados y resumen de matriz. |
| Cuatro runs | `runId` esperado, `status=completed`, `error` vacío, `truncated=false`, `declaredGaps=[]`, ventana `2021-12-21..2026-12-21` con 1.279 sesiones, `dailyCurve` de 1.279 días únicos ordenados, libro final vacío sin cola pendiente. |
| Política congelada | `policyIdentity.frozen=true`, `source=policy_frozen_in_run`, `knobs.enabled=true`, knobs del perfil iguales al payload y al perfil `estudio_20`/`estudio_concentrado`; `strategyIdentity` coherente con modo A congelado o modo B walk-forward. |
| Fills y round-trips | Fills recalculados desde `dailyCurve`: `20/7/13`, `20/7/13`, `33/14/19`, `33/14/19` (total/BUY/SELL); round-trips cerrados `13/17/19/19`; fills `filled`, símbolo BBVA y sides válidos. |
| Métricas y veredicto | Retorno neto, Buy & Hold, exceso, drawdown máximo, turnover, exposición media, días de exposición (`concentration.measuredDays`), costes de referencia y `REFUTED / lags_buy_and_hold / dia_d_refuted / server`. Exceso recalculado como neto − B&H. |
| Objetivos | A concentrado `+6,8348 % < +20 %` (no alcanzado); B concentrado `+22,5358 % ≥ +15 %` (alcanzado); los cuatro por debajo de B&H `+320,5848 %`. |
| Snapshot | Digests canónicos recalculados sobre `body`; `ok=true`, cuerpos de política activa, políticas guardadas y `strategyTop` idénticos antes/después; política activa `enabled=false`, `version=1`; 1 política guardada; finalista `db_fallback` versión 18 con slots `price_above_sma200`, `ma_stack_bullish`, `vwap_reclaim`; `activationAllowed=false`; matriz del snapshot igual a los cuatro artefactos; `valueFeedbackLatest` final con el último run. |
| Smoke legado | Run `fcdf7e0d9964441496027d81d`, `completed`, política `enabled=true` con `buyNotionalMax=5000`, neto `+1,1538 %`, exposición media `0,2965 %`, turnover `1,4072`, drawdown `0,5942 %`; queda fuera de la matriz y no altera los cuatro casos. |

## 4. Mapa afirmación → campo de evidencia

| Afirmación | Dónde comprobarla |
|---|---|
| Matriz A/B × perfiles y cifras | `bbva-sim-{A,B}-estudio_{20,concentrado}.json` → `run.result.metrics`, `run.result.valueVerdict`, `summary`; recalculado por el verificador y resumido en `manifest.matrix`. |
| Política efectiva y congelación | `run.result.policyIdentity.knobs`, `policyIdentity.frozen`, `policyIdentity.source`; `requestPayload.policy`; `manifest.policyDigests`. |
| Aislamiento de política activa/guardadas | `bbva-policy-snapshot-antes-despues.json` → `before/after.activePolicy`, `savedPolicies`, `strategyTop`, `digests`, `policyCheck`, `verification`. |
| Estrategia evaluada | `run.result.strategyIdentity`; en Modo A `preset:price_above_sma200` congelado; en Modo B `walk_forward` y `valueVerdict.strategyDefinitionId`. |
| Baja exposición de A concentrado | `metrics.concentration.measuredDays=59` y `metrics.avgExposure=0,029279`; sesiones totales en `effectiveWindow.sessions=1279`. |
| Dictamen comparativo | `valueVerdict.verdict=REFUTED`, `reason=lags_buy_and_hold`, `netReturnPct` y `excessVsBuyHoldPct`; `metrics.netReturnPct < metrics.buyHoldReturnPct`. |
| Evidencia UI | Capturas `bbva-ui-*.png` y hashes en el manifiesto; los runId de UI citados en la validación (`253cd1e3…`, `f986246c…`) son capturas de interfaz y no sustituyen los cuatro artefactos de matriz. |
| Integridad del paquete | `bbva-evidence-manifest.json` → `files[].sha256` y `files[].bytes`; verificador offline; commit de Git. |

## 5. Comprobaciones manuales sugeridas

Sin ejecutar el script, un auditor puede confirmar en los JSON:

1. `run.id` de cada artefacto coincide con la fila de la matriz del acta.
2. `run.result.policyIdentity.knobs` coincide con `requestPayload.policy` y con los knobs del perfil.
3. La suma de `fills` de `run.result.dailyCurve` da 20/20/33/33 y los BUY/SELL 7/13, 7/13, 14/19, 14/19.
4. `metrics.netReturnPct - metrics.buyHoldReturnPct` reproduce `excessVsBuyHoldPct` en los cuatro casos.
5. `before.digests.activePolicy == after.digests.activePolicy` y `before.digests.savedPolicies == after.digests.savedPolicies`; ambos cuerpos son idénticos y la política activa sigue con `enabled=false`.
6. Ningún caso tiene `netReturnPct` positivo por encima de `buyHoldReturnPct`; el veredicto es `REFUTED` en los cuatro.

## 6. Límites explícitos de esta auditoría

- **No hay certificación independiente previa:** esta guía y el acta son documentación de la parte autora. El dictamen `PASS provisional` de la matriz interna y `REFUTED / lags_buy_and_hold` frente a B&H procede del informe aportado; la certificación independiente queda pendiente de que un auditor ejecute las comprobaciones.
- **GitHub no contiene el entorno de ejecución:** no se publican la base de datos local, los datos PIT completos de mercado, el worker, ni los runs fallidos históricos. El verificador certifica integridad y consistencia interna de los artefactos, no la veracidad de la fuente original ni permite reejecutar el backtest sin ese entorno.
- **Runs fallidos antiguos:** las ejecuciones con política deshabilitada y 0 operaciones quedan fuera de la matriz final y conservadas en el historial local; no forman parte del manifiesto.
- **El smoke legado no es una quinta fila de la matriz:** usa `buyNotionalMax=5000` y retorno +1,1538 %; se incluye como referencia histórica.
- **Sin autorización operativa:** `activationAllowed=false`, política activa `enabled=false`, AUTO/PAPER/SIM real apagados, sin promoción automática por superar el +15 % y PR #133 sin fusionar.

## 7. Trazabilidad de publicación

El acta §8 registra los SHAs publicados, los cinco workflows de CI en `success`, el resultado de la descarga externa desde `raw.githubusercontent.com` en el commit fijo y el enlace al comentario de handoff del PR. Los artefactos crudos y el manifiesto no se modifican en ese cierre documental; si se necesitara una corrección de evidencia, debe emitirse un manifiesto nuevo y un commit explícito, nunca editar los hashes en silencio.
