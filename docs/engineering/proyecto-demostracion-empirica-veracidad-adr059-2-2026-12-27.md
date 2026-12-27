# Proyecto independiente — demostración empírica de mejora progresiva de la veracidad analítica (ADR-059.2)

**Estado:** **NO ABIERTO — requiere autorización expresa**.  
**Fecha:** 2026-12-27  
**Base:** cierre funcional consolidado ADR-059.2 (`bc7ed37f`, 7 PASS / 0 PARTIAL / 0 FAIL).  
**Naturaleza:** proyecto independiente de demostración empírica. No amplía infraestructura, no modifica perfiles y no abre fase de promoción.

## 1. Propósito y alcance

Demostrar, con evidencia reproducible y fuera de muestra, si el mecanismo de
investigación ADR-059.2 produce **mejora progresiva y generalizable de la
veracidad analítica** frente al perfil de referencia vigente.

El cierre funcional ya certificado acredita que el mecanismo se ejecuta de
extremo a extremo con puertas fail-closed y aislamiento del ledger vivo. Este
proyecto parte de esa base sin reabrirla. Su resultado no es una nueva
certificación de infraestructura, sino un dictamen sobre calidad analítica:

- **Cierre funcional ADR-059.2:** ya consolidado; no se recalifica aquí.
- **Mejora empírica:** actualmente **NO DEMOSTRADA**.
- **Promoción de perfiles:** actualmente **NO REALIZADA** y fuera del alcance de
  este documento.

Cualquier resultado parcial, favorable o negativo, se archiva sin elevar el
estado a «autoaprendizaje con mejora demostrada».

## 2. Condiciones de entrada y salida

Los seis criterios siguientes son condiciones de entrada y salida. Ninguno es
opcional y ninguno puede rebajarse a posteriori.

1. **Prerregistro previo.** Nuevas hipótesis, candidatos, métricas primarias y
   criterios de falsación se sellan con hash antes de observar el tramo de
   evaluación. Todos los intentos se conservan.
2. **Varios ciclos independientes con corpus congelados.** La evidencia debe
   provenir de ciclos separados sobre corpus versionados, fechados y con hashes
   reproducibles; no se reutiliza un mismo hold-out para justificar el resultado.
3. **Evaluación fuera de muestra y control de solapamiento temporal.**
   Walk-forward con purga y embargo de una ventana completa, hold-out sellado de
   apertura única auditada y recuento separado entre N bruto y episodios no
   solapados.
4. **Comparación contra el perfil de referencia.** La veracidad se mide por
   separado de la rentabilidad/expectancy; la mejora debe sostenerse frente a la
   línea base en las mismas fechas y activos, no solo en una métrica aislada.
5. **Ausencia de degradación significativa.** No se admite empeoramiento
   material en otros activos, horizontes, regímenes o condiciones de mercado, ni
   pérdida material de cobertura o aumento de no concluyentes.
6. **Promoción solo tras puertas y ACK humano.** Solo un experimento validado
   que supere las puertas puede recibir ACK humano. Ninguna promoción se realiza
   dentro de este proyecto sin autorización posterior expresa.

## 3. Protocolo operativo propuesto (alto nivel)

El proyecto reutiliza el mecanismo y las constantes ya vigentes, sin ampliar
infraestructura:

- **Generación desde diagnóstico.** Las hipótesis se generan a partir del
  diagnóstico 059.1 con `diagnosisAsOf` explícito, sin información posterior al
  corte.
- **Corpus congelados y separados.** Se usan corpus replay versionados con
  manifiesto, `barsHash`, `calendarHash`, `corpusId` y sello del hold-out. El
  corpus replay no se mezcla con el ledger vivo ni escribe en él.
- **Sellado antes de evaluar.** El hash de prerregistro y el sello del hold-out
  se fijan antes de abrir la evaluación; el acceso al hold-out es único por
  familia y queda auditado.
- **Evaluación walk-forward.** Purga y embargo de 20 velas; separación temporal
  entre desarrollo y hold-out; comparación línea base/candidato sobre las mismas
  fechas y activos.
- **Puertas conjuntas.** Muestras mínimas y robustez por activo, régimen y
  pliegue; métricas separadas de veracidad técnica y expectancy de referencia;
  control de comparaciones múltiples con `alpha` ajustado.
- **Constantes de referencia vigentes:** `MIN_CLOSED_OPERABLE=20`, `ALPHA=0.05`,
  `alpha` ajustado `0.025` para dos candidatos declarados, tolerancia de
  cobertura y de no concluyentes `0.05`, embargo `20` velas y ventana de
  medición de `20` velas.

## 4. Criterios de dictamen

Cada experimento pre-registrado se cierra con uno de estos estados:

- **CONFIRMADA:** supera las puertas conjuntas de desarrollo y la evaluación
  fuera de muestra pre-registrada.
- **REFUTADA:** incumple una o más puertas o no sostiene la mejora declarada.
- **INCONCLUSIVA:** la muestra o las condiciones no permiten un dictamen
  concluyente.

Todo intento, incluidos los rechazados, queda archivado con su hash y motivos.
Un resultado negativo no se oculta ni se reformula; un resultado parcial no se
presenta como mejora demostrada.

## 5. Evidencia mínima para declarar el hito

- Prerregistro sellado con hash y trazabilidad temporal.
- Manifiestos de corpus con hashes de barras, calendario, corpus y hold-out.
- Artefactos reproducibles por re-ejecución determinista.
- Salida del verificador de solo lectura con los siete checks en PASS (7/0/0) y
  `git diff --check` limpio.
- Dictamen independiente que separe cierre funcional de mejora empírica y de
  promoción.

## 6. Límites y prohibiciones

- No modificar `analysis_engine_v2`, `analysis_pack_v2`, `card_v1`,
  `outcome_v1`, goldens v2, umbrales base 60/40, T1/T2 ni la ventana de 20 velas.
- No escribir en el ledger vivo ni en la base de datos desde el ciclo de
  investigación.
- No tocar `main`, tags, PR históricos, corpus congelado ni perfiles activos.
- No promover perfiles ni emitir ACK sin autorización humana expresa.
- `activationAllowed=false`; AUTO/PAPER/LIVE permanecen deshabilitados.
- No interpretar tests verdes del mecanismo como autorización operativa ni como
  certificación de mejora de la IA.

## 7. Gobernanza

Este documento **no abre** el proyecto ni autoriza su ejecución: solo fija su
alcance y sus condiciones. La apertura requiere autorización expresa posterior.
Hasta entonces permanecen sin cambios `main`, tags, perfiles, corpus congelado,
ledger vivo y `activationAllowed=false`.

## Referencias

- [Ficha ADR-059](../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Dictamen documental sobre `bc7ed37f`](../evidence/dictamen-bc7ed37f-adr059-2-2026-12-27/README.md)
- [Dictamen de cierre funcional 7/7](../evidence/dictamen-cierre-funcional-adr059-2-2026-12-27/README.md)
- [Puerta ADR-059.2 — hipótesis y optimización](puerta-adr059-2-aprendizaje-2026-12-24.md)
