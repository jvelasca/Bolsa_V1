/**
 * Ayuda — secciones del espacio AUTO, simulación DÍA-D, monitor, ficha técnica y
 * aprendizaje gobernado.
 *
 * Contenido de producto (sin volcar ADRs ni docs/engineering): cada afirmación se
 * contrasta con el código real de `apps/web/src/features/auto*`, `trading/technical-analysis-card.tsx`
 * y las rutas de `apps/web/src/app.tsx`.
 *
 * Invariantes: DINERO VIRTUAL · AUTO/PAPER/LIVE OFF por defecto · `activationAllowed=false` ·
 * Gate 0 PIT `BLOCKED` · sin órdenes reales a broker.
 */

import { Link } from "react-router-dom";

function RouteLink({
  to,
  children,
}: {
  to: string;
  children: React.ReactNode;
}) {
  return (
    <Link to={to} className="font-medium text-primary hover:underline">
      {children}
    </Link>
  );
}

function HelpCard({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-md border border-border bg-muted/20 px-3 py-2.5">
      <h3 className="text-sm font-semibold text-foreground">{title}</h3>
      <div className="mt-1.5 space-y-1.5 text-sm text-muted-foreground">
        {children}
      </div>
    </section>
  );
}

/** Frase canónica de dinero virtual — misma que usa el espacio AUTO. */
export const AUTO_HELP_MONEY_PHRASE =
  "DINERO VIRTUAL: AUTO no utiliza dinero real ni envía órdenes reales a ningún bróker.";

/** Reglas de gobernanza que la Ayuda declara siempre. */
export const AUTO_HELP_INVARIANTS = [
  "AUTO/PAPER/LIVE OFF por defecto: los workers y el ejecutor automático están apagados.",
  "activationAllowed = false: ninguna puerta de activación está encendida.",
  "Gate 0 PIT = BLOCKED: la evidencia histórica punto-en-tiempo sigue bloqueada.",
  "Un dato ausente se declara «Sin dato todavía» / «NO MEDIDO»; nunca se rellena con 0.",
] as const;

/** Mapa de navegación del espacio AUTO (ADR-044 + refactor UI). */
export const AUTO_HELP_NAV: readonly {
  label: string;
  path: string;
  what: string;
}[] = [
  {
    label: "Resumen",
    path: "/auto",
    what: "Estado de AUTO, oportunidades y operaciones en curso en una sola pantalla.",
  },
  {
    label: "Operar",
    path: "/auto/operar",
    what: "TOP3 de oportunidades y operaciones canónicas (enlace a su historia).",
  },
  {
    label: "Cartera",
    path: "/auto/cartera",
    what: "Posiciones, órdenes e historial de la cuenta activa (dinero virtual).",
  },
  {
    label: "Actividad",
    path: "/auto/actividad",
    what: "Línea temporal única: análisis, señal, decisión, reserva, orden, fill y liquidación.",
  },
  {
    label: "Riesgo",
    path: "/auto/riesgo",
    what: "Estado de riesgo e integridad; lo no medido se declara «Sin dato todavía».",
  },
  {
    label: "Análisis",
    path: "/auto/analisis",
    what: "DÍA-D, evidencia, estrategias e investigación (preguntas: qué pasó, por qué, funciona, qué aprendemos).",
  },
  {
    label: "Simular valor",
    path: "/auto/simular-valor",
    what: "Viaje en el tiempo D→hoy valor a valor (horizonte largo, gate de calidad, walk-forward o contrafactual).",
  },
  {
    label: "Sistema",
    path: "/auto/sistema",
    what: "Diagnóstico, conciliación, auditoría y pestaña «Simulador DÍA-D» (read-only).",
  },
  {
    label: "Monitor AUTO",
    path: "/auto-monitor",
    what: "Vista técnica de la cadena completa (solo lectura) y sandbox DÍA-D / Walker.",
  },
] as const;

export function AutoHelpSection() {
  return (
    <div className="space-y-4 text-sm" data-testid="help-auto-section">
      <HelpCard title="Qué es AUTO">
        <p>
          El espacio <RouteLink to="/auto">AUTO</RouteLink> muestra cómo
          funciona el modo automático sobre la cuenta activa. AUTO trabaja con
          dinero virtual: no utiliza dinero real ni envía órdenes reales. Las
          órdenes que ejecuta son simuladas en el libro contable; las acciones
          manuales sobre una posición (reducir, salir, proteger) siguen pasando
          por <RouteLink to="/confirm">Confirmar</RouteLink>.
        </p>
        <p className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-xs text-amber-900 dark:text-amber-100">
          {AUTO_HELP_MONEY_PHRASE}
        </p>
      </HelpCard>

      <HelpCard title="Secciones del espacio">
        <ul className="list-disc space-y-1 pl-5">
          {AUTO_HELP_NAV.map((item) => (
            <li key={item.path}>
              <RouteLink to={item.path}>{item.label}</RouteLink> — {item.what}
            </li>
          ))}
        </ul>
        <p className="text-xs">
          Una operación concreta tiene su historia canónica en{" "}
          <code className="text-[10px]">
            /auto/operar/operacion/&lt;cycleId&gt;
          </code>{" "}
          (qué pasó → por qué → riesgo → precio → resultado → verificación
          D→hoy). Las cuatro puertas principales son Resumen, Operar, Cartera y
          Actividad; el resto vive bajo «Más información».
        </p>
      </HelpCard>

      <HelpCard title="Cómo arranca y cómo se para">
        <ol className="list-decimal space-y-1 pl-5">
          <li>
            Cuenta activa DEMO y modo de la cuenta:{" "}
            <strong className="text-foreground">MANUAL</strong> (tú operas),{" "}
            <strong className="text-foreground">SEMI</strong> (la app propone y
            tú firmas en Confirmar) o{" "}
            <strong className="text-foreground">AUTO</strong>.
          </li>
          <li>
            Para elegir AUTO hay que escribir{" "}
            <code className="text-[11px]">ACTIVAR AUTO</code> en Cuentas →
            Operativa (armado local; se desarma al salir).{" "}
            <strong className="text-foreground">Armar ≠ ejecutar</strong>: el
            servidor solo ejecuta en PAPER si{" "}
            <code className="text-[11px]">PAPER_D_EXECUTE=1</code> está
            autorizado (off por defecto).
          </li>
          <li>
            El <strong className="text-foreground">kill switch</strong> (Cuentas
            → Operativa) bloquea aperturas y automatismos; el desriesgo humano
            en SEMI no se bloquea a ciegas.
          </li>
          <li>
            Los workers de AUTO, simulación DÍA-D y PAPER están{" "}
            <strong className="text-foreground">OFF por defecto</strong> (
            <code className="text-[11px]">
              DIA_D_SIM_RUN_WORKER_ENABLED=false
            </code>
            ). Un entorno local puede habilitar solo el worker de simulación
            DÍA-D por valor; eso no enciende AUTO, PAPER ni LIVE ni autoriza
            ejecución real (sigue{" "}
            <code className="text-[11px]">activationAllowed=false</code>).
          </li>
        </ol>
      </HelpCard>

      <HelpCard title="Política de Cartera AUTO (ADR-057)">
        <p>
          En Cuentas → Operativa (y en los paneles de cartera AUTO) se edita una
          política durable por cuenta, guardada en servidor (
          <code className="text-[10px]">/api/portfolio-auto-policy</code>):
        </p>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <strong className="text-foreground">Bandas € y %</strong>: compra
            mínima/máxima, cupos de compra por día (UTC) y semana ISO, venta
            mínima/máxima, reserva de caja y exposición bruta máxima.
          </li>
          <li>
            <strong className="text-foreground">
              Capital de referencia C_ref
            </strong>{" "}
            y <strong className="text-foreground">D_t</strong>: el riesgo se
            mide sobre C_ref y los pesos/topes sobre D_t. Reinversión de
            beneficios es opt-in (umbral, histéresis y tope de incremento).
          </li>
          <li>
            <strong className="text-foreground">Diversificación</strong>: máximo
            de posiciones, objetivo de posiciones, mínimo de nombres, tope por
            sector y por single name, correlación entre pares y tope de grupo
            correlacionado.
          </li>
          <li>
            <strong className="text-foreground">Rebalanceo y rotación</strong>:
            banda de rebalanceo, mínimo de notional, umbral de rotación en bps,
            máximo de rotaciones por día, TOP auto-adopt (1–3), rotar mandato si
            degrada y exigir validación LAB.
          </li>
          <li>
            <strong className="text-foreground">Realimentación</strong>: Off ·
            Solo aviso · Gobernada (escribe). Si la política no está habilitada,
            la UI avisa «AUTO sin política activa: no abrirá compras»; si la
            lectura falla, AUTO no abre compras (fail-closed).
          </li>
        </ul>
      </HelpCard>

      <HelpCard title="Límites honestos">
        <ul className="list-disc space-y-1 pl-5">
          {AUTO_HELP_INVARIANTS.map((rule) => (
            <li key={rule}>{rule}</li>
          ))}
          <li>
            El ranking o TOP3 no es una decisión ni una orden: cuando no existe
            traza durable de decisión, la app la declara como hueco.
          </li>
          <li>
            «No medido» no es «cero» ni «sin riesgo». Las cifras no disponibles
            se muestran con su motivo.
          </li>
        </ul>
      </HelpCard>
    </div>
  );
}

export const AUTO_SIMULAR_HELP = {
  title: "Simular valor — viaje en el tiempo D→hoy",
  steps: [
    "Abre AUTO → Simular valor (/auto/simular-valor). Elige un valor de Cartera o Estudio, o búscalo por símbolo/nombre.",
    "Indica la fecha D (si la omites, se usa la apertura de posición o la fecha predeterminada, nunca futura).",
    "Elige el horizonte largo: 1 año, 5 años o el máximo certificado.",
    "Supera primero el gate de calidad de datos del valor; si no, el experimento no arranca.",
    "Elige el experimento: walk-forward (embudo ≤ cada D, opera Finalista #1, re-embudo semanal) o contrafactual (reglas de hoy hacia atrás).",
    "Lee el informe: métricas, operaciones y diario; la etiqueta del experimento viaja en el resumen, las métricas y el JSON exportado.",
  ],
  notes: [
    "Un run parcial solo informa: no escribe operativa ni realimenta. Solo un run certificable deja diario y cambios virtuales.",
    "Walk-forward no reproduce la versión histórica de la APP: evalúa el catálogo actual con datos ≤ D.",
    "Simular valor es distinto de «Verificar D→hoy» del Laboratorio (Finalista #1 congelada, sin re-Lab) y del Walker/Monitor DÍA-D por calendario.",
    "El motor Sim Walk (ADR-056) usa libro virtual, fill D+1 y política congelada; su worker está OFF por defecto (DIA_D_SIM_RUN_WORKER_ENABLED=false), aunque un .env local puede habilitarlo solo para simulación sin activar AUTO/PAPER ni LIVE.",
    "La realimentación es virtual y no enciende AUTO ni PAPER. Importes siempre en DINERO VIRTUAL.",
  ],
} as const;

export function AutoSimularValorHelpSection() {
  return (
    <div className="space-y-4 text-sm" data-testid="help-auto-simular-section">
      <HelpCard title={AUTO_SIMULAR_HELP.title}>
        <p>
          Responde a: «si hubiera aplicado la operativa a este valor desde la
          fecha D hasta hoy, ¿qué habría pasado?». Es un estudio por valor del
          catálogo actual, con datos ≤ D y dinero virtual; no cambia el mandato
          ni envía órdenes.
        </p>
        <p>
          Pantalla:{" "}
          <RouteLink to="/auto/simular-valor">/auto/simular-valor</RouteLink>{" "}
          (AUTO → Simular valor, bajo «Más información»).
        </p>
      </HelpCard>

      <HelpCard title="Cómo se usa (paso a paso)">
        <ol className="list-decimal space-y-1 pl-5">
          {AUTO_SIMULAR_HELP.steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      </HelpCard>

      <HelpCard title="Walk-forward vs contrafactual">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <strong className="text-foreground">Walk-forward</strong>: en cada
            fecha D se ejecuta el embudo con datos ≤ D y se opera la estrategia
            Finalista #1 resultante; el embudo se rehace semanalmente. Mide
            causalidad y selección con lo que se sabía en cada momento.
          </li>
          <li>
            <strong className="text-foreground">Contrafactual</strong>: aplica
            las reglas de hoy hacia atrás (misma operativa actual sobre el
            histórico). Sirve de comparación, no de prueba de selección.
          </li>
          <li>
            Ambas variantes llevan su etiqueta en el informe y la exportación;
            no se presentan como equivalentes.
          </li>
        </ul>
      </HelpCard>

      <HelpCard title="Límites y honestidad">
        <ul className="list-disc space-y-1 pl-5">
          {AUTO_SIMULAR_HELP.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      </HelpCard>
    </div>
  );
}

export function AutoMonitorHelpSection() {
  return (
    <div className="space-y-4 text-sm" data-testid="help-auto-monitor-section">
      <HelpCard title="Monitor AUTO (/auto-monitor)">
        <p>
          Espejo de solo lectura de la cadena completa de AUTO:{" "}
          <span className="text-foreground/80">
            SIGNAL → TOP-N → RIESGO → RESERVA → ORDEN → FILL → PROTECCIÓN →
            LIQUIDACIÓN → CICLO CERRADO
          </span>
          . No interpreta ni re-deriva: pinta el estado durable. Un paso sin
          traza durable se declara{" "}
          <strong className="text-foreground">NO MEDIDO</strong>; nunca se
          rellena con 0.
        </p>
        <p>
          Pantalla: <RouteLink to="/auto-monitor">Monitor AUTO</RouteLink>. Vive
          fuera de <code className="text-[10px]">/auto/*</code> y también sirve
          de detalle técnico desde una operación canónica.
        </p>
      </HelpCard>

      <HelpCard title="Vistas del monitor">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <strong className="text-foreground">Operación</strong> (vista por
            defecto): historia única de la operación.
          </li>
          <li>
            <strong className="text-foreground">Ventana actual</strong>: estado
            crudo/experto, timeline, reservas y concurrencia. Acepta{" "}
            <code className="text-[10px]">?mode=current&amp;cycle=…</code>.
          </li>
          <li>
            <strong className="text-foreground">DÍA-D AUTO</strong> y{" "}
            <strong className="text-foreground">DÍA-D as-run</strong>: sandbox
            de verificación y comparación de ejecución.
          </li>
          <li>
            <strong className="text-foreground">Walker DÍA-D</strong> (ADR-055):
            anclas T0 y avanzas D0, D1… comparando planificado vs mercado
            (OHLCV/B&amp;H) y libro AUTO (histórico vs contrafactual).
            Read-only.
          </li>
          <li>
            <strong className="text-foreground">Vigilancia</strong>:
            verificación periódica de estrategias.
          </li>
          <li>
            <strong className="text-foreground">Operativa diaria</strong>: vista
            por valor; las pestañas que solo leen artefactos no sondean el
            monitor de producción cada 20 s.
          </li>
        </ul>
      </HelpCard>

      <HelpCard title="Simulador DÍA-D (Sim Walk) y Modo A / Modo B">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <strong className="text-foreground">
              Modo A — retrospectiva (hindsight)
            </strong>
            : política y conjunto de estrategias congelados; estresa cupos,
            pesos y vetos. No es el resultado real de la cuenta ni una prueba de
            calidad de selección.
          </li>
          <li>
            <strong className="text-foreground">Modo B — walk-forward</strong>:
            el pool top-K de research se reselecciona semanalmente con datos ≤ D
            (pool fijado en t0; sesgo de selección del ledger declarado). Usa
            score <code className="text-[10px]">trial_score_cpcv_v1</code> con
            penalización K cuando N&gt;1, distinto del CPCV/PBO completo del
            Lab.
          </li>
          <li>
            Límites por run: 64 símbolos, 800 barras por símbolo y tope de
            sesiones (por defecto 260 días). Si el rango pedido se limita, la UI
            avisa «Rango solicitado limitado al máximo de datos disponible».
          </li>
          <li>
            El worker de simulación está apagado por defecto (
            <code className="text-[10px]">
              DIA_D_SIM_RUN_WORKER_ENABLED=false
            </code>
            ); un run en cola no avanza hasta que un operador lo encienda en
            local.
          </li>
          <li>
            Dinero virtual: el simulador no envía órdenes al bróker. No
            sustituye a Simular valor ni al «Verificar D→hoy» del Laboratorio.
          </li>
        </ul>
      </HelpCard>
    </div>
  );
}

export const TECHNICAL_ANALYSIS_HELP = {
  title: "Ficha de análisis técnico (ADR-058)",
  bullets: [
    "La ficha vive en Trading (panel Operativa/Decisión), en Operaciones y en la historia de una operación AUTO; se alimenta de /api/instruments/:id/technical-analysis.",
    "Muestra dirección y porcentajes, horizonte de medición de 20 velas y el perfil activo. El perfil es versionado e inmutable; cambios solo por versión nueva con ACK humano.",
    "El perfil mide con calendario de sesiones, ventana de 1h en threshold_first, scorecard versionado y el caso adverso -1R separado de las ventanas normales.",
    "Estados propios: sin publicación técnica (no se interpreta), respuesta vacía o sin ficha válida, error de lectura y carga. Un estado no se maquilla como señal.",
    "La ficha valida el diagnóstico técnico; no es una orden, no firma en Confirmar y no encola F3 por sí sola.",
    "Scorecard: las ventanas de 20 velas pueden solaparse; la UI avisa cuando N fichas no son observaciones independientes.",
    "Noticias y fundamental PIT (fundamental_pit_v1) son canales separados de esta ficha y no se mezclan en su resultado.",
  ],
} as const;

export function TechnicalAnalysisHelpSection() {
  return (
    <div
      className="space-y-4 text-sm"
      data-testid="help-technical-analysis-section"
    >
      <HelpCard title={TECHNICAL_ANALYSIS_HELP.title}>
        <p>
          La <strong className="text-foreground">ficha de análisis</strong>{" "}
          explica qué dice el motor técnico sobre un valor en una ventana de
          medición, con su perfil y su evidencia. No es una recomendación de
          compra ni una orden.
        </p>
        <p>
          Dónde verla: <RouteLink to="/trading">Trading</RouteLink> (panel
          Operativa), <RouteLink to="/operations">Operaciones</RouteLink> y{" "}
          <RouteLink to="/auto">AUTO</RouteLink> (historia de la operación).
        </p>
      </HelpCard>

      <HelpCard title="Qué muestra">
        <ul className="list-disc space-y-1 pl-5">
          {TECHNICAL_ANALYSIS_HELP.bullets.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </HelpCard>

      <HelpCard title="Historia canónica">
        <p>
          La ficha se publica en diario o semanal. Si no hay publicación técnica
          todavía, la propia ficha lo dice y no se interpreta. La medición
          cerrada y sus límites están en{" "}
          <code className="text-[10px]">
            docs/adr/058-ficha-analisis-tecnico.md
          </code>{" "}
          y en{" "}
          <code className="text-[10px]">
            docs/engineering/evidence/reauditoria-premisas-2026-12-25/
          </code>
          .
        </p>
      </HelpCard>
    </div>
  );
}

export const LEARNING_HELP = {
  title: "Aprendizaje gobernado (ADR-059 / ADR-059.2)",
  bullets: [
    "En la ficha técnica aparece el panel de aprendizaje con las propuestas y experimentos registrados, los ítems pendientes de ACK y las puertas evaluadas.",
    "Solo un experimento validado puede recibir ACK humano, veto o rollback de perfil; el botón de rollback usa el motivo auditado ui_governed_rollback.",
    "El sistema no se autopromociona: la mejora empírica no está demostrada (improvementDemonstrated=false) y activationAllowed=false.",
    "Estado de gobernanza vigente: prerregistro NO AUTORIZADO, 0 hipótesis selladas y hold-out CERRADO. La decisión humana registrada es no prerregistrar ahora.",
    "Los experimentos viven en tablas aisladas de investigación y los rollbacks quedan versionados; nada de esto enciende AUTO, PAPER ni LIVE.",
    "Si el panel no está disponible, la ficha técnica no se modifica y la UI declara el error en vez de aparentar éxito.",
  ],
} as const;

export function LearningHelpSection() {
  return (
    <div className="space-y-4 text-sm" data-testid="help-learning-section">
      <HelpCard title={LEARNING_HELP.title}>
        <p>
          El aprendizaje gobernado permite estudiar mejoras sobre la ficha de
          análisis con control humano. No cambia la operativa por sí solo: cada
          cambio de perfil necesita versión nueva, validación y ACK humano.
        </p>
        <p>
          Dónde verlo: <RouteLink to="/trading">Trading</RouteLink> → ficha de
          análisis → panel «Aprendizaje».
        </p>
      </HelpCard>

      <HelpCard title="Qué hace y qué no hace">
        <ul className="list-disc space-y-1 pl-5">
          {LEARNING_HELP.bullets.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </HelpCard>

      <HelpCard title="Gobernanza vigente">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <code className="text-[10px]">activationAllowed</code> ={" "}
            <strong className="text-foreground">false</strong>.
          </li>
          <li>
            <code className="text-[10px]">improvementDemonstrated</code> ={" "}
            <strong className="text-foreground">false</strong>.
          </li>
          <li>
            <code className="text-[10px]">AUTO/PAPER/LIVE</code> ={" "}
            <strong className="text-foreground">OFF</strong> por defecto.
          </li>
          <li>
            Fuentes:{" "}
            <code className="text-[10px]">
              docs/adr/059-autoaprendizaje-gobernado-ficha.md
            </code>{" "}
            y <code className="text-[10px]">docs/CURRENT_SYSTEM.md</code> (AsOf
            2026-12-28).
          </li>
        </ul>
      </HelpCard>
    </div>
  );
}
