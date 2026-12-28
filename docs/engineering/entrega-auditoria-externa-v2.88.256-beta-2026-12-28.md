# Entrega para auditoría externa — `v2.88.256-beta`

> **Objeto entregado:** package `2.11.256-beta` (tag anotado `v2.88.256-beta`
> sobre `feat/adr-059-2-demo-empirica`).
>
> **Naturaleza:** sello de auditoría externa posterior a `v2.88.255-beta`
> (tag inmóvil `8b64d155`, certificado por su Release tag CI verde). Publica el
> delta acumulado en la rama: cierre funcional y gobernanza empírica ADR-059.2,
> persistencia aislada de investigación, campaña/diagnóstico/sensibilidad,
> validación de las 44 palancas, diseño y revisión v1, potencia real por pliegue
> y decisión humana **Opción C (no prerregistrar ahora)**.
>
> **No fusiona** PR abiertas y **no mueve** `main` (`04796120`, tag
> `v2.88.247-beta`).
>
> **Estado:** candidato a certificación. El certificador es el Release tag CI
> de `v2.88.256-beta`; hasta que ese workflow termine en verde sobre su SHA
> exacto no se declara certificado por CI de tag.

## Identidad

| Verdad | Valor |
| --- | --- |
| Producto / tag | `v2.88.256-beta` (tag anotado sobre `feat/adr-059-2-demo-empirica`) |
| Package | `2.11.256-beta` (`package.json`) |
| Bump | `2.11.255-beta` → `2.11.256-beta` (también `meta.bump`/`_BUMP` de scripts DÍA-D) |
| Rama | `feat/adr-059-2-demo-empirica` |
| `main` | `04796120` / `v2.88.247-beta` (sin cambios) |
| Base inmóvil | `v2.88.255-beta` → `8b64d155` (último tag previo certificado por CI) |
| Tags históricos | `.254` `6da6897e` (inmóvil); `.253` `95d531bc` → `5febe911` (**NO CERTIFICADO**); `.252` `c85ff9a1`; `.251`/`.250` **NO CERTIFICABLE**; sin cambios |
| Alembic head | `088_analysis_profile_rollbacks` |
| Migraciones sobre `bolsa_v1` | Ninguna en este ciclo |

## Qué publica

1. **Cierre funcional ADR-059.2 y persistencia aislada.** Autoaprendizaje
   gobernado con tablas de investigación aisladas del ledger vivo (migración
   `087_analysis_learning_experiments`), rollback gobernado con ancestro,
   integridad, actor/motivo y auditoría append-only (migración
   `088_analysis_profile_rollbacks`), separación de ACK/promoción y rollback, y
   panel/API fail-closed. Sin promoción de perfiles ni activación.
2. **Campaña experimental y diagnóstico.** Ciclo gobernado con hipótesis
   pre-registradas, evaluación en desarrollo y hold-out sellado; campaña sin
   mejora demostrada y revisión diagnóstica de las refutaciones archivadas. Sin
   apertura del hold-out.
3. **Sensibilidad, validación, diseño y revisión.** Sensibilidad del compilador
   v1/v2, validación de las 44 palancas efectivas, diseño experimental v1 con
   borradores sin sellar y revisión de diseño v1 con dictámenes archivados.
4. **Potencia real por pliegue.** JSON congelado
   `docs/engineering/evidence/adr059-2-lever-design-governance-2026-12-28/lever-design-power.json`
   (`artifactHash`
   `3f44e64474d3885be628c939bc0b2c1bc4eccac7157885ba194f94b3f2bb1b1d`), código y
   pruebas read-only de potencia por pliegue. Cuatro finalistas: 0 evaluables,
   3 en riesgo y 1 no evaluable; `MIN_FOLD_CLOSED=10` no se relaja.
5. **Decisión humana Opción C.** Registrada en
   `docs/engineering/evidence/adr059-2-lever-design-governance-2026-12-28/decision-record.md`:
   **no prerregistrar ahora**. 0 hipótesis selladas o autorizadas, hold-out
   **CERRADO**, `improvementDemonstrated=false`, `activationAllowed=false`.
6. **Verificador y calidad.** `tools/adr059_2_reaudit.py` mantiene sus siete
   checks (**7 PASS / 0 PARTIAL / 0 FAIL**); se autoriza en la superficie
   congelada el módulo de potencia read-only y el saneamiento Ruff sin cambio de
   comportamiento de `experiment_v1.py` y su test. Ruff completo limpio y
   contrato OpenAPI sincronizado con FastAPI.
7. **Bump y pin.** Package `2.11.255-beta` → `2.11.256-beta`, literales DÍA-D
   alineados y pin PAPER re-anclado tras el commit del sello.

## Evidencia

| Documento | Contenido |
| --- | --- |
| [`evidence/v2.88.256/README.md`](./evidence/v2.88.256/README.md) | Qué sella, validación, límites e invariantes |
| [`evidence/v2.88.256/validacion-sello.md`](./evidence/v2.88.256/validacion-sello.md) | Comandos y resultados locales medidos |
| [`evidence/v2.88.256/02-cierre-hashes.sha256.txt`](./evidence/v2.88.256/02-cierre-hashes.sha256.txt) | SHA-256 de los ficheros del sello (**0 discrepancias**) |
| [`release-notes-v2.88.256-beta.md`](./release-notes-v2.88.256-beta.md) | Notas de release del candidato |
| [`evidence/adr059-2-lever-design-governance-2026-12-28/README.md`](./evidence/adr059-2-lever-design-governance-2026-12-28/README.md) | Potencia real, artefacto congelado y decisión humana Opción C |
| [`evidence/dictamen-potencia-gobernanza-adr059-2-2026-12-28/README.md`](./evidence/dictamen-potencia-gobernanza-adr059-2-2026-12-28/README.md) | Dictamen recibido de gobernanza del prerregistro |
| [`evidence/adr059-2-lever-design-governance-2026-12-28/decision-record.md`](./evidence/adr059-2-lever-design-governance-2026-12-28/decision-record.md) | Decisión humana registrada: Opción C |
| [`adr/059-autoaprendizaje-gobernado-ficha.md`](../adr/059-autoaprendizaje-gobernado-ficha.md) | Ficha ADR-059 con el hito de gobernanza |
| [`CHANGELOG.md`](../../CHANGELOG.md) § `2.11.256-beta` | Declaración del sello |

## Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.256-beta
git rev-parse HEAD
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoría
es el **tag** `v2.88.256-beta`.

## Verificación mínima de hashes

```bash
sha256sum -c docs/engineering/evidence/v2.88.256/02-cierre-hashes.sha256.txt
```

Debe salir **0 discrepancias** en el árbol del tag `v2.88.256-beta`.

## Reauditoría read-only ADR-059.2

```bash
.\.venv\Scripts\python.exe tools\adr059_2_reaudit.py
```

Debe devolver **7 PASS / 0 PARTIAL / 0 FAIL** y exit 0. El verificador es de
solo lectura y no modifica el repositorio.

## Qué no certifica

- No modifica la decisión científica: prerregistro **NO AUTORIZADO**,
  0 hipótesis selladas o autorizadas, hold-out **CERRADO**,
  `improvementDemonstrated=false`, `activationAllowed=false`.
- La potencia por pliegue es un diagnóstico de diseño; no reejecuta hipótesis
  ni autoriza evaluación en hold-out.
- El hito de potencia no modifica compilador, perfil operativo, ledger ni base
  de datos; el sello no aplica migraciones sobre `bolsa_v1`.
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No autoriza operativa real, AUTO, PAPER o LIVE. **DINERO VIRTUAL**;
  `activationAllowed=false`; AUTO/PAPER **OFF**; worker DÍA-D **OFF** por
  defecto.
- Alembic head `088_analysis_profile_rollbacks`; sin migraciones aplicadas
  sobre `bolsa_v1` en este ciclo.

## Excluido

Ficheros locales no versionados, `.env`, entornos virtuales locales, capturas y
borradores ajenos al sello.
