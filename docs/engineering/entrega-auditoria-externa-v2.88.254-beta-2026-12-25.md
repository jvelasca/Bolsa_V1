# Entrega para auditoría — `v2.88.254-beta`

> **Objeto entregado:** package `2.11.254-beta` (tag anotado `v2.88.254-beta`
> sobre `feat/dia-d-por-valor-simulador`).
>
> **Naturaleza:** sello corrector posterior a `v2.88.253-beta` (**NO
> CERTIFICADO** por su Release tag CI rojo). El tag `v2.88.253-beta` (objeto
> `95d531bc` → commit `5febe911`) **no se mueve**. `v2.88.252-beta` sigue
> siendo el último tag con Release tag CI verde; `.251` y `.250` siguen **NO
> CERTIFICABLE**. No fusiona PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133)
> ni mueve `main` (`04796120`, tag `v2.88.247-beta`).
>
> **Estado:** candidato a certificación. El certificador es el Release tag CI
> de `v2.88.254-beta`; hasta que ese workflow termine en verde sobre su SHA
> exacto no se declara certificado por CI de tag.

## Identidad

| Verdad | Valor |
| --- | --- |
| Producto / tag | `v2.88.254-beta` (tag anotado sobre `feat/dia-d-por-valor-simulador`) |
| Package | `2.11.254-beta` (`package.json`) |
| Bump | `2.11.253-beta` → `2.11.254-beta` (también `meta.bump`/`_BUMP` de scripts DÍA-D) |
| Rama | `feat/dia-d-por-valor-simulador` |
| `main` | `04796120` / `v2.88.247-beta` (sin cambios) |
| `v2.88.253-beta` | `95d531bc` → `5febe911` (inmóvil, **NO CERTIFICADO**) |
| Último certificado previo | `v2.88.252-beta` (`c85ff9a1`) |
| Alembic head | `086_analysis_profile_versions` |

## Qué corrige

1. **Contrato real de la ficha técnica.** Test de contrato en
   `apps/api-python/tests/test_instrument_technical_analysis_route.py` para
   ficha medida, `unmeasured` (con `publication.gaps`), `reanalyze`, `404` y
   `422`. Queda documentado que `{"data": []}` no es contrato.
2. **`TechnicalAnalysisCard` resiliente.** Separa publicación existente,
   ausencia de publicación (`technical-analysis-no-publication`), respuesta
   vacía/malformada (`technical-analysis-empty`) y error de API
   (`technical-analysis-error`), sin leer `publication` sin guarda ni confundir
   ausencia con análisis neutro. 4 regresiones nuevas.
3. **Mock E2E fiel.** `routeBody` responde a
   `GET /api/instruments/:id/technical-analysis` con el shape real `unmeasured`
   y sus `gaps`, sin inventar señal; elimina el fallback `{ data: [] }` que
   rompía los escenarios mock de Mercado/DECISIÓN.
4. **Timeout de `dia-d-auto-run.test.tsx`.** `TEST_TIMEOUT = 15_000` por test
   para cubrir las esperas `SLOW_CI` (10 s), sin subir el timeout global de
   Vitest. Cinco repeticiones bajo carga CPU: `0` fallos.
5. **Test Python aislado de red.** `test_sync_subscribed_runs_only_ready_catalog_lists`
   parchea `default_constituent_provider()` con un stub async determinista
   (IBEX35/SPX listos, resto `None`). Diez repeticiones: `0` fallos.

## Evidencia

| Documento | Contenido |
| --- | --- |
| [`evidence/v2.88.254/README.md`](./evidence/v2.88.254/README.md) | Qué sella, validación, límites e invariantes |
| [`evidence/v2.88.254/validacion-sello.md`](./evidence/v2.88.254/validacion-sello.md) | Comandos y resultados locales medidos |
| [`evidence/v2.88.254/02-cierre-hashes.sha256.txt`](./evidence/v2.88.254/02-cierre-hashes.sha256.txt) | SHA-256 de los ficheros del sello (**0 discrepancias**) |
| [`release-notes-v2.88.254-beta.md`](./release-notes-v2.88.254-beta.md) | Notas de release del candidato |
| [`evidence/v2.88.253/release-tag-ci-rojo.md`](./evidence/v2.88.253/release-tag-ci-rojo.md) | Fallo exacto que motiva este corrector |
| [`CHANGELOG.md`](../../CHANGELOG.md) § `2.11.254-beta` | Declaración del sello |

## Verificación mínima de hashes

```bash
sha256sum -c docs/engineering/evidence/v2.88.254/02-cierre-hashes.sha256.txt
```

Debe salir **0 discrepancias** en el árbol del tag `v2.88.254-beta`.

## Qué no certifica

- No cambia cálculos ni ADR-058/059; `Δ motor = 0` y `Δ decisión = 0`.
- Aprendizaje generalizable, mejora progresiva de la tasa y optimización
  acreditada: **no demostrados**.
- ACS, BBVA, SAN e ITX siguen **REFUTED**.
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No autoriza operativa real, AUTO, PAPER o LIVE. **DINERO VIRTUAL**;
  `activationAllowed=false`; AUTO/PAPER **OFF**; worker DÍA-D **OFF** por
  defecto.

## Excluido

Recapturas PNG de Mercado/DECISIÓN y S5 (restauradas a los bytes publicados en
`.252`), borrador
`bbva-comentario-auditoria-externa-2026-12-21.md`, `.env`,
`apps/launcher/.venv` y logs/cachés locales.
