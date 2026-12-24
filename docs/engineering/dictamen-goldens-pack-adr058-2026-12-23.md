# Dictamen recibido — goldens numéricos del pack ADR-058

> **Naturaleza:** expediente de **entrada**. Copia el dictamen externo del
> 2026-12-23 sobre el expediente
> [`goldens-pack-adr058-2026-12-23`](./evidence/goldens-pack-adr058-2026-12-23/README.md).
> **No** es el dictamen de la parte autora. **No** reescribe la evidencia
> numérica, el inventario ni el SHA del JSON original.
> **Objeto anclado:** pack `analysis_pack_v2` / motor `analysis_engine_v2`.
> El JSON original de la ficha v2 permanece en
> `sha256` `5acd7650ac3a473bac6a16bb7e114bbf63e2503a1f79cafc8cb2d46b397e0786`.
> **Resultado recibido:** PASS documental de los goldens. El auditor declara
> que **no** inspeccionó el expediente ni ejecutó los 32 tests.

**Evidencia aceptada por el auditor:**
[`evidence/goldens-pack-adr058-2026-12-23/README.md`](./evidence/goldens-pack-adr058-2026-12-23/README.md).

---

## Identidad declarada por el auditor

Este resultado completa una parte importante de la validación del ADR-058: el
pack multindicador ya dispone de referencias numéricas independientes y, según
el expediente comunicado, coincide con ellas en la serie completa. No hay
motivo acreditado para modificar las fórmulas.

El dictamen se emitió sobre el alcance de la evidencia comunicada. **No** se
eleva a auditoría independiente ejecutada por el auditor: no inspeccionó el
expediente ni ejecutó los 32 tests.

## 1. Estado de los goldens

**PASS documental comunicado.**

Los elementos relevantes son:

- Independencia de la referencia: `analysis_pack_v2_reference.py` no importa
  `compute.py`, reduciendo el riesgo de validar el motor contra su propia
  implementación.
- Fixture reproducible: `analysis_pack_v2_golden.json` conserva barras,
  convenciones de inicialización y digests esperados.
- Cobertura: 32 tests contemplan casos normales y límites numéricos, con
  tolerancia de precisión `1e-9`.
- Separación funcional: los ratios precio/media se publican, pero no añaden
  votos al recuento de familias.

Esto aporta una evidencia distinta y más sólida que comprobar únicamente que
los indicadores devuelven valores o que los tests de integración pasan.

## 2. Dos cuestiones de contrato que siguen abiertas

Estas cuestiones se mantienen separadas de la corrección matemática: son
semántica temporal y trazabilidad, no una discrepancia numérica demostrada.

### ZigZag: fecha del extremo frente a fecha de confirmación

El ejemplo del máximo del 29 de enero, confirmado el 7 de febrero, demuestra
una distinción importante:

- La fecha del extremo identifica dónde ocurrió el pivote.
- La fecha de confirmación identifica cuándo el sistema pudo conocerlo sin
  anticipación.

Publicar solamente la primera puede inducir a interpretar retrospectivamente
que el pivote estaba disponible antes de confirmarse. No invalida
necesariamente el cálculo, pero sí limita la interpretación temporal de la
ficha y exige especial cuidado en replay y backtesting.

### Pivots: niveles sin evidencia temporal completa

Publicar `price`, `method` y `family` permite identificar el nivel y su
metodología, pero no demuestra por sí solo:

- Qué OHLC originó el cálculo.
- A qué sesión pertenece.
- Desde qué instante estaba disponible.

Es una carencia de trazabilidad temporal, no una discrepancia numérica
demostrada.

## 3. Estado consolidado recibido

| Área | Dictamen |
| --- | --- |
| Fórmulas del pack ADR-058 | PASS según goldens comunicados |
| Referencia numérica independiente | PASS según expediente |
| Casos límite y precisión | PASS según 32 tests comunicados |
| Ratios precio/media sin voto | PASS según contrato comunicado |
| ZigZag: disponibilidad temporal | Limitación contractual identificada |
| Pivots: procedencia y disponibilidad | Limitación contractual identificada |
| Selección y optimización | Pendiente |
| P2-A | Pendiente |
| ACK con identidad inmutable | Pendiente |
| P0/P1 | Cerrado, sin cambios comunicados |
| AUTO | Sin cambios; no autorizado |

## 4. Dictamen global recibido

**Conclusión recibida:** no procede reabrir P0/P1 ni modificar el pack por
motivos numéricos. Los dos hallazgos nuevos deben mantenerse separados de la
corrección matemática: son cuestiones de semántica temporal y trazabilidad.

También se mantienen independientes los siguientes trabajos:

1. Selección de indicadores y optimización.
2. P2-A.
3. Identidad inmutable de versiones y ACK.
4. Contrato temporal de ZigZag y procedencia/disponibilidad de pivots.

La conclusión importante es que validar que el pack calcula correctamente no
demuestra que sus señales tengan rentabilidad, capacidad predictiva o
robustez fuera de muestra. Tampoco autoriza su promoción automática.

El expediente `goldens-pack-adr058-2026-12-23` debe quedar como evidencia
específica de validación numérica, sin alterar el SHA del JSON original ni la
gobernanza ya cerrada.

**Límite declarado por el auditor:** no inspeccionó el expediente ni ejecutó
los 32 tests; el estado anterior es una consolidación de los datos aportados.

Esto **no** equivale a auditoría independiente, **no** reabre P0/P1, **no**
autoriza AUTO y **no** acredita rentabilidad ni promoción.
