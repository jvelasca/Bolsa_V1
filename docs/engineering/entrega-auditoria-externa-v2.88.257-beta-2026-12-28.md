# Entrega para auditoría externa — `v2.88.257-beta`

> **Objeto entregado:** package `2.11.257-beta` (tag anotado `v2.88.257-beta`
> sobre `feat/adr-059-2-demo-empirica`).
>
> **Naturaleza:** sello correctivo posterior a `v2.88.256-beta` (tag inmóvil
> `3de8e7c7`, publicado pero **NO CERTIFICADO** por su Release tag CI rojo,
> run 52294779621). Remedia el rojo de CI sin mover ni recalificar `.256`:
> Mypy en `veto()` y guardias de head Alembic a `088_analysis_profile_rollbacks`
> en las pruebas PG, con revalidación de estados ADR-058.
>
> **No fusiona** PR abiertas y **no mueve** `main` (`04796120`, tag
> `v2.88.247-beta`).
>
> **Estado:** candidato a certificación. El certificador es el Release tag CI
> de `v2.88.257-beta`; hasta que ese workflow termine en verde sobre su SHA
> exacto no se declara certificado por CI de tag.

## Identidad

| Verdad | Valor |
| --- | --- |
| Producto / tag | `v2.88.257-beta` (tag anotado sobre `feat/adr-059-2-demo-empirica`) |
| Package | `2.11.257-beta` (`package.json`) |
| Bump | `2.11.256-beta` → `2.11.257-beta` (también `meta.bump`/`_BUMP` de scripts DÍA-D) |
| Rama | `feat/adr-059-2-demo-empirica` |
| Base inmóvil | `v2.88.256-beta` → `3de8e7c7` (publicado, **NO CERTIFICADO** por CI de tag; no se mueve) |
| Último tag certificado | `v2.88.255-beta` → `8b64d155` |
| `main` | `04796120` / `v2.88.247-beta` (sin cambios) |
| Tags históricos | `.254` `6da6897e` (inmóvil); `.253` `95d531bc` → `5febe911` (**NO CERTIFICADO**); `.252` `c85ff9a1`; `.251`/`.250` **NO CERTIFICABLE**; sin cambios |
| Alembic head | `088_analysis_profile_rollbacks` |
| Migraciones sobre `bolsa_v1` | Ninguna en este ciclo |

## Qué publica

1. **Corrección de Mypy.** Narrowing explícito de `profile` en `veto()` de
   `technical_analysis_service.py`: si no hay versión activa se lanza
   `ValueError` antes de leer `profile.id`; sin supresiones y con la rama de
   propuesta ordenada (perfil activo antes de `parent_version_id`).
2. **Guardias de head Alembic.** `086_analysis_profile_versions` →
   `088_analysis_profile_rollbacks` en las pruebas PG, conservando los
   roundtrip y las aserciones de head; se incluyen los dos archivos que no
   llegaron a ejecutarse en el tag CI (`test_auto_p7_lease_claim_pg.py`,
   `test_account_evidence_policy_pg.py`).
3. **Cobertura y revalidación.** Nuevo test fail-closed de veto sin perfil
   activo; regresión ADR-058/ADR-059.2 ejecutada localmente
   (`threshold_held`, `threshold_pierced`, `invalidated`, `inconclusive` e
   invalidación direccional). Verificador read-only `tools/adr059_2_reaudit.py`:
   **7 PASS / 0 PARTIAL / 0 FAIL**.
4. **Bump y pin.** Package `2.11.256-beta` → `2.11.257-beta`, literales DÍA-D
   alineados y pin PAPER re-anclado tras el commit del sello.

## Evidencia

| Documento | Contenido |
| --- | --- |
| [`evidence/v2.88.257/README.md`](./evidence/v2.88.257/README.md) | Qué sella, validación, límites e invariantes |
| [`evidence/v2.88.257/validacion-sello.md`](./evidence/v2.88.257/validacion-sello.md) | Comandos y resultados locales medidos |
| [`evidence/v2.88.257/02-cierre-hashes.sha256.txt`](./evidence/v2.88.257/02-cierre-hashes.sha256.txt) | SHA-256 de los ficheros del sello (**0 discrepancias**) |
| [`release-notes-v2.88.257-beta.md`](./release-notes-v2.88.257-beta.md) | Notas de release del candidato |
| [`evidence/v2.88.256/release-tag-ci-rojo.md`](./evidence/v2.88.256/release-tag-ci-rojo.md) | Observación del Release tag CI rojo de `.256` |
| [`CHANGELOG.md`](../../CHANGELOG.md) § `2.11.257-beta` | Declaración del sello |

## Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.257-beta
git rev-parse HEAD
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoría
es el **tag** `v2.88.257-beta`.

## Verificación mínima de hashes

```bash
sha256sum -c docs/engineering/evidence/v2.88.257/02-cierre-hashes.sha256.txt
```

Debe salir **0 discrepancias** en el árbol del tag `v2.88.257-beta`.

## Reauditoría read-only ADR-059.2

```bash
.\.venv\Scripts\python.exe tools\adr059_2_reaudit.py
```

Debe devolver **7 PASS / 0 PARTIAL / 0 FAIL** y exit 0. El verificador es de
solo lectura y no modifica el repositorio.

## Qué no certifica

- No modifica la decisión científica: prerregistro **NO AUTORIZADO**,
  **0 hipótesis selladas o autorizadas**, hold-out **CERRADO**,
  `improvementDemonstrated=false`, `activationAllowed=false`.
- No recalifica `.256`: sigue publicado pero **NO CERTIFICADO** por su Release
  tag CI rojo; `.255` sigue siendo el último certificado.
- No resuelve los límites PARCIAL de premisas ADR-058 (autoaprendizaje tras
  cada análisis solo en modo diagnóstico; cobertura real del fundamental PIT
  sin acreditación integral).
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No autoriza operativa real, AUTO, PAPER o LIVE. **DINERO VIRTUAL**;
  `activationAllowed=false`; AUTO/PAPER **OFF**; worker DÍA-D **OFF** por
  defecto.
- Alembic head `088_analysis_profile_rollbacks`; sin migraciones aplicadas
  sobre `bolsa_v1` en este ciclo.

## Excluido

Ficheros locales no versionados, `.env`, entornos virtuales locales, capturas y
borradores ajenos al sello.
