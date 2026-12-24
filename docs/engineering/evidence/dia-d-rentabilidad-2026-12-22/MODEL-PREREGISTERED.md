# Modelo de operativa pre-registrado — 2026-12-22

Congelado **antes** del piloto ACS y de la recertificación de BBVA, SAN e ITX.
No se retoca valor a valor después de ver resultados.

Sesgo declarado: este modelo se elige **después** de haber visto los REFUTED
de ACS, BBVA, SAN e ITX. El walk-forward nuevo no borra ese sesgo de diseño.

Dinero virtual. Fallback sectorial apagado. PIT fail-closed. Costes
`REFERENCE_COSTS`. Fill close(D) → open(D+1). `CONFIRMED` solo si el servidor
emite `beats_buy_and_hold`.

## Candidato único

1. **Sizing de estudio mono-valor.** Perfil `estudio_concentrado`: 100.000 €
   por compra, 95 % máximo por posición, riesgo declarado 10 %, una posición.
   `/auto/simular-valor` arranca con política de estudio virtual concentrada
   y fallback sectorial desmarcado. El riesgo sigue declarado; no se inventa
   un tamaño por encima de la política congelada.
2. **Permanencia.** En el viaje DÍA-D por valor, mientras la tesis de la
   estrategia que abrió la posición siga válida, no se recortan T1/T2. Stop
   estructural, invalidación de tesis, régimen y veto FA siguen cerrando.
3. **Selección.** El embudo `headless_pit_v1` sigue PIT y opera #1. El
   ranking ordena por exceso vs B&H en barras ≤ D, luego tiempo invertido,
   luego score CPCV. El CPCV permanece fail-closed de elegibilidad. El
   catálogo se evalúa históricamente; no se reconstruye una APP de 2021.
   `catalogHash` cambia con las reglas nuevas.

## Piloto y certificación

- Piloto de diagnóstico: ACS, Modo B, ~5 años, fallback off, política
  concentrada. El piloto no se usa para retocar el modelo.
- Certificación: el mismo modelo, ya congelado, en ACS, BBVA, SAN e ITX.
- Dictamen = `valueVerdict` del servidor. Un REFUTED no se promociona.
- Modo A solo como contraste hindsight, nunca como dictamen operable.
