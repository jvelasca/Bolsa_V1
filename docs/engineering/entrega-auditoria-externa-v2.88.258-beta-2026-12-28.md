# Entrega para auditoría externa — `v2.88.258-beta`

> **Objeto entregado:** package `2.11.258-beta` (tag anotado `v2.88.258-beta`
> sobre `feat/adr-059-2-demo-empirica`).
>
> **Naturaleza:** sello de corrección de manifiesto posterior a
> `v2.88.257-beta` (tag inmóvil `12a54099`, Release tag CI verde run
> 52303223136 attempt 2). Corrige la única discrepancia del manifiesto SHA-256
> de `.257` (CRLF local frente a blob LF en `v2_103_reenvio_settlements_politica.py`)
> y conserva las correcciones de CI: Mypy en `veto()` y guardias de head
> Alembic `088_profile_rollbacks` en pruebas PG.
>
> **No fusiona** PR abiertas y **no mueve** `main` (`04796120`, tag
> `v2.88.247-beta`).
>
> **Estado:** **CERTIFICADO por Release tag CI** — run
> [52309333159](https://github.com/jvelasca/Bolsa_V1/actions/runs/52309333159)
> en `success` sobre el SHA exacto del tag (`b22dd457`), con `certify` verde y
> artifact `release-tag-ci-summary` en `GREEN`. Certificación archivada en
> [`evidence/v2.88.258/certificacion-ci-verde.md`](./evidence/v2.88.258/certificacion-ci-verde.md)
> en commit posterior solo de documentación; el tag y su manifiesto no se
> movieron.

## Identidad

| Verdad | Valor |
| --- | --- |
| Producto / tag | `v2.88.258-beta` (tag anotado sin firma criptográfica: no había clave GPG/SSH) |
| Package | `2.11.258-beta` (`package.json`) |
| Bump | `2.11.257-beta` → `2.11.258-beta` (también `meta.bump`/`_BUMP` de scripts DÍA-D) |
| Rama | `feat/adr-059-2-demo-empirica` |
| Base inmóvil | `v2.88.257-beta` → `12a54099` (Release tag CI verde; manifiesto corregido por `.258`) |
| `main` | `04796120` / `v2.88.247-beta` (sin cambios) |
| Tags históricos | `.256` `3de8e7c7` (publicado, **NO CERTIFICADO** por CI de tag); `.255` `8b64d155` (último previo certificado antes de `.257`); `.254` `6da6897e`; `.253` `95d531bc` → `5febe911` (**NO CERTIFICADO**); `.252` `c85ff9a1`; `.251`/`.250` **NO CERTIFICABLE** |
| Alembic head | `088_profile_rollbacks` |
| Migraciones sobre `bolsa_v1` | Ninguna en este ciclo |

## Qué publica

1. **Manifiesto SHA-256 correcto.** Hashes calculados sobre blobs versionados;
   verificación **0 discrepancias** contra el árbol del tag `v2.88.258-beta`.
2. **Correcciones de CI de `.257` conservadas.** Narrowing explícito de
   `profile` en `veto()` (Mypy); guardias de head Alembic
   `086_analysis_profile_versions` → `088_profile_rollbacks` en pruebas PG;
   test fail-closed de veto sin perfil activo; revalidación ADR-058/ADR-059.2.
3. **Gobernanza sin cambios.** Prerregistro **NO AUTORIZADO**, **0 hipótesis
   selladas o autorizadas**, hold-out **CERRADO**,
   `improvementDemonstrated=false`, `activationAllowed=false`. Premisas
   ADR-058: autoaprendizaje tras cada análisis y cobertura real del fundamental
   PIT siguen en **PARCIAL** (solo diagnóstico; contrato y guard PIT sin
   acreditación integral).
4. **Bump y pin.** Package `2.11.257-beta` → `2.11.258-beta`, literales DÍA-D
   alineados y pin PAPER re-anclado tras el commit del sello.

## Evidencia

| Documento | Contenido |
| --- | --- |
| [`evidence/v2.88.258/README.md`](./evidence/v2.88.258/README.md) | Qué sella, validación, límites e invariantes |
| [`evidence/v2.88.258/validacion-sello.md`](./evidence/v2.88.258/validacion-sello.md) | Comandos y resultados locales medidos |
| [`evidence/v2.88.258/certificacion-ci-verde.md`](./evidence/v2.88.258/certificacion-ci-verde.md) | Release tag CI verde del tag (run 52309333159) y artifact de certificación |
| [`evidence/v2.88.258/anexo-post-tag-2026-12-28.md`](./evidence/v2.88.258/anexo-post-tag-2026-12-28.md) | Anexo documental posterior al tag (no forma parte de su árbol): cobertura del manifiesto, pin PAPER y resultado flaky del E2E AUTO diario |
| [`evidence/v2.88.258/02-cierre-hashes.sha256.txt`](./evidence/v2.88.258/02-cierre-hashes.sha256.txt) | SHA-256 de los ficheros del sello (**0 discrepancias**) |
| [`release-notes-v2.88.258-beta.md`](./release-notes-v2.88.258-beta.md) | Notas de release del candidato |
| [`evidence/v2.88.257/certificacion-ci-verde.md`](./evidence/v2.88.257/certificacion-ci-verde.md) | Release tag CI verde de `.257` y hallazgo de manifiesto |
| [`evidence/v2.88.256/release-tag-ci-rojo.md`](./evidence/v2.88.256/release-tag-ci-rojo.md) | Observación del Release tag CI rojo de `.256` |
| [`CHANGELOG.md`](../../CHANGELOG.md) § `2.11.258-beta` | Declaración del sello |

## Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.258-beta
git rev-parse HEAD
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoría
es el **tag** `v2.88.258-beta`.

## Verificación mínima de hashes

```bash
sha256sum -c docs/engineering/evidence/v2.88.258/02-cierre-hashes.sha256.txt
```

Debe salir **0 discrepancias** en el árbol del tag `v2.88.258-beta`.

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
- No mueve ni recalifica `.257`, `.256` ni ningún tag histórico.
- No resuelve los límites PARCIAL de premisas ADR-058.
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No autoriza operativa real, AUTO, PAPER o LIVE. **DINERO VIRTUAL**;
  `activationAllowed=false`; AUTO/PAPER **OFF**; worker DÍA-D **OFF** por
  defecto.
- Alembic head `088_profile_rollbacks`; sin migraciones aplicadas sobre
  `bolsa_v1` en este ciclo.

## Excluido

Ficheros locales no versionados, `.env`, entornos virtuales locales, capturas y
borradores ajenos al sello.
