# Entrega para auditoría externa — `v2.88.255-beta`

> **Objeto entregado:** package `2.11.255-beta` (tag anotado `v2.88.255-beta`
> sobre `fix/fundamental-pit-consumption-guard-v2`, PR
> [#134](https://github.com/jvelasca/Bolsa_V1/pull/134) OPEN).
>
> **Naturaleza:** sello de auditoría externa posterior a `v2.88.254-beta`
> (tag inmóvil `6da6897e`, certificado por su Release tag CI verde). Publica el
> delta posterior a `.254`: pack v3 aislado, contrato fundamental PIT
> `fundamental_pit_v1`, reauditoría de premisas ADR-058/059 con puerta
> ADR-059.2 **CERRADA** y dictamen de generalización **`NO DEMOSTRADA`**,
> anexos fechados en expedientes históricos y archivo del cierre `.254`.
>
> **No fusiona** PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) ni
> PR #134, y no mueve `main` (`04796120`, tag `v2.88.247-beta`).
>
> **Estado:** candidato a certificación. El certificador es el Release tag CI
> de `v2.88.255-beta`; hasta que ese workflow termine en verde sobre su SHA
> exacto no se declara certificado por CI de tag.

## Identidad

| Verdad | Valor |
| --- | --- |
| Producto / tag | `v2.88.255-beta` (tag anotado sobre `fix/fundamental-pit-consumption-guard-v2`) |
| Package | `2.11.255-beta` (`package.json`) |
| Bump | `2.11.254-beta` → `2.11.255-beta` (también `meta.bump`/`_BUMP` de scripts DÍA-D) |
| Rama | `fix/fundamental-pit-consumption-guard-v2` (PR #134 OPEN) |
| `main` | `04796120` / `v2.88.247-beta` (sin cambios) |
| Base inmóvil | `v2.88.254-beta` → `6da6897e7238004afa5985f889b4b7127640093b` (último tag certificado) |
| `v2.88.253-beta` | `95d531bc` → `5febe911` (inmóvil, **NO CERTIFICADO**) |
| `v2.88.252-beta` | `c85ff9a1` (inmóvil) |
| Tags `.251` y `.250` | `a824b15e` y `444760fa` (inmóviles, **NO CERTIFICABLE**) |
| Alembic head | `086_analysis_profile_versions` |

Commits nuevos respecto a `v2.88.254-beta` (`6da6897e`):

- `a1dcf7873e852a729e88e1a6084fa31c9309ba8d` — dictamen recibido y
  certificación CI verde de `.254` (docs-only).
- `3db191d4695e0b85da8fa0699da616adf91dc8c6` — pack v3 aislado, contrato
  fundamental PIT y cierre de reauditoría 2026-12-25.
- `7c45d2dde4d772976d30d655628da4bd1a45ce64` — semántica PIT parcial, guard de
  consumo y CI.
- `0791ace40945e9f85f9ce35b84e1f73bd59a4dbe` — tipado de cobertura en guard
  PIT para mypy.
- `e1e03cb7a9fcb36df19f9065d5c3167b297badc9` — endurecimiento del guard PIT
  con integridad y fuentes reconocidas.

## Qué publica

1. **Pack v3 aislado.** `analysis_pack_v3` (`pack_v3.py`, `levels_v3.py`) con
   referencia independiente, golden y 11 pruebas v3; cierra BK-PACK-01/02/03
   sin tocar `analysis_pack_v2`, `analysis_engine_v2`, sus 32 goldens, la ficha
   v2 ni los umbrales 60/40 y T1/T2. No cableado a la ficha.
2. **Contrato fundamental PIT `fundamental_pit_v1`.** Contrato separado de
   `NewsChannelV1` y `analysis_engine_v2`, `schemaVersion 1.1.0` aditivo,
   `contractHash` SHA-256, `completeness` y guard
   `evaluate_fundamental_pit_consumption` (`guard_v2`). Validación viva de solo
   lectura BBVA/ACS **14/14 checks**. No cableado a la ficha ni a noticias.
3. **Reauditoría de premisas ADR-058/059.** Muestra viva de solo lectura
   (`2026-12-25T19:24:24Z`): 197 instrumentos, 10 fichas, 0 propuestas,
   `closedOperable=0`; **puerta ADR-059.2 cerrada**; dictamen de generalización
   **`NO DEMOSTRADA`**; anexos fechados en 7 expedientes históricos sin
   reescribir sus README ni invalidar sus huellas SHA-256.
4. **Archivo del cierre `.254`.** Dictamen recibido y certificación del Release
   tag CI verde de `v2.88.254-beta` (`run 51828033868`, commit docs-only
   `a1dcf787`).
5. **Bump y expediente.** Package `2.11.254-beta` → `2.11.255-beta`, literales
   de bump DÍA-D alineados, pin PAPER re-anclado tras el commit del sello.

## Evidencia

| Documento | Contenido |
| --- | --- |
| [`evidence/v2.88.255/README.md`](./evidence/v2.88.255/README.md) | Qué sella, validación, límites e invariantes |
| [`evidence/v2.88.255/validacion-sello.md`](./evidence/v2.88.255/validacion-sello.md) | Comandos y resultados locales medidos |
| [`evidence/v2.88.255/02-cierre-hashes.sha256.txt`](./evidence/v2.88.255/02-cierre-hashes.sha256.txt) | SHA-256 de los ficheros del sello (**0 discrepancias**) |
| [`release-notes-v2.88.255-beta.md`](./release-notes-v2.88.255-beta.md) | Notas de release del candidato |
| [`evidence/reauditoria-premisas-2026-12-25/README.md`](./evidence/reauditoria-premisas-2026-12-25/README.md) | Reauditoría ADR-058/059, muestra viva y puerta cerrada |
| [`evidence/pack-v3-2026-12-25/README.md`](./evidence/pack-v3-2026-12-25/README.md) | Pack v3 aislado y verificación |
| [`evidence/fundamental-pit-2026-12-25/README.md`](./evidence/fundamental-pit-2026-12-25/README.md) | Contrato `fundamental_pit_v1` y validación viva |
| [`evidence/generalizacion-2026-12-25/README.md`](./evidence/generalizacion-2026-12-25/README.md) | Dictamen de generalización `NO DEMOSTRADA` |
| [`adr/059-anexo-contrato-fundamental-pit-2026-12-25.md`](./adr/059-anexo-contrato-fundamental-pit-2026-12-25.md) | Especificación del contrato fundamental PIT |
| [`evidence/v2.88.254/certificacion-ci-verde.md`](./evidence/v2.88.254/certificacion-ci-verde.md) | Certificación CI verde de `.254` |
| [`CHANGELOG.md`](../../CHANGELOG.md) § `2.11.255-beta` | Declaración del sello |

## Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.255-beta
git rev-parse HEAD
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoría
es el **tag** `v2.88.255-beta`.

## Verificación mínima de hashes

```bash
sha256sum -c docs/engineering/evidence/v2.88.255/02-cierre-hashes.sha256.txt
```

Debe salir **0 discrepancias** en el árbol del tag `v2.88.255-beta`.

## Qué no certifica

- No cambia cálculos del motor técnico ni ADR-058/059; `Δ motor = 0` y
  `Δ decisión = 0`; pack v2 y goldens v2 congelados.
- `analysis_pack_v3` y `fundamental_pit_v1` no están cableados a la ficha, a
  publicaciones ni al canal de noticias.
- Aprendizaje generalizable, mejora progresiva de la tasa y optimización
  acreditada: **no demostrados**.
- ACS, BBVA, SAN e ITX siguen **REFUTED**.
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No autoriza operativa real, AUTO, PAPER o LIVE. **DINERO VIRTUAL**;
  `activationAllowed=false`; AUTO/PAPER **OFF**; worker DÍA-D **OFF** por
  defecto.
- Alembic head `086_analysis_profile_versions`; sin migraciones aplicadas sobre
  `bolsa_v1` en este ciclo.

## Excluido

Recapturas PNG ajenas al sello, borradores locales, `.env`,
`apps/launcher/.venv` y logs/cachés locales.
