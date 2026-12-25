/**
 * AUTO · ANÁLISIS (ADR-044) — las 4 pestañas como preguntas, sin jerga en el primer nivel.
 *
 * Sub-pestañas con la pestaña activa en la URL (`?tab=`), de modo que la vista
 * es compartible. Reutiliza el panel DÍA-D y la sección de evidencia existentes;
 * Estrategias e Investigación enlazan a Laboratorio y Asesor (no se reimplementan).
 * El acrónimo `DÍA-D · feedback OOS` sólo aparece tras el «Detalle técnico».
 */

import { Link, useSearchParams } from "react-router-dom";
import {
  AutoSectionBlockHeading,
  AutoSectionHeading,
} from "@/components/layout/auto-workspace-layout";
import { DiaDAutoPanel } from "@/features/auto-monitor/dia-d-auto-panel";
import { EstudioAuditPanel } from "@/features/auto-monitor/estudio-audit-panel";
import { OpsAutoEvidenceSection } from "@/features/operational-console/auto-evidence-section";
import { AUTO_SECTION_COPY } from "@/features/auto/auto-copy";
import { AutoTechnicalDetail } from "@/features/auto/auto-technical-detail";
import { cn } from "@/lib/utils";

/**
 * Pestañas como PREGUNTAS del usuario (spec 3.0 §5): mismas 4 vistas y misma URL (`?tab=`), sólo
 * cambia la semántica visual. El `id` NO cambia (los deep-links `tab=dia-d` siguen siendo válidos).
 */
const ANALISIS_TABS = [
  { id: "dia-d", label: "¿Qué ha pasado?" },
  { id: "evidencia", label: "¿Por qué?" },
  { id: "estrategias", label: "¿Está funcionando?" },
  { id: "investigacion", label: "¿Qué aprendemos?" },
] as const;

type AnalisisTabId = (typeof ANALISIS_TABS)[number]["id"];

function readAnalisisTab(searchParams: URLSearchParams): AnalisisTabId {
  const raw = searchParams.get("tab");
  return (ANALISIS_TABS as readonly { id: string }[]).some((t) => t.id === raw)
    ? (raw as AnalisisTabId)
    : "dia-d";
}

const TAB_IDS = ANALISIS_TABS.map((item) => item.id);

export function AutoAnalisisPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = readAnalisisTab(searchParams);

  const setTab = (next: AnalisisTabId, focus = false) => {
    setSearchParams(
      (prev) => {
        const params = new URLSearchParams(prev);
        params.set("tab", next);
        return params;
      },
      { replace: true },
    );
    if (focus) {
      // Foco tras el commit de estado: patrón WAI-ARIA de tabs.
      requestAnimationFrame(() => {
        document.getElementById(`auto-analisis-tab-${next}`)?.focus();
      });
    }
  };

  const onTabKeyDown = (
    event: React.KeyboardEvent<HTMLButtonElement>,
    current: AnalisisTabId,
  ) => {
    const index = TAB_IDS.indexOf(current);
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight") {
      nextIndex = (index + 1) % TAB_IDS.length;
    } else if (event.key === "ArrowLeft") {
      nextIndex = (index - 1 + TAB_IDS.length) % TAB_IDS.length;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = TAB_IDS.length - 1;
    }
    if (nextIndex === null) return;
    event.preventDefault();
    const next = TAB_IDS[nextIndex]!;
    setTab(next, true);
  };

  return (
    <div className="space-y-6" data-testid="auto-analisis-page">
      <AutoSectionHeading
        title={AUTO_SECTION_COPY.analisis.title}
        description={AUTO_SECTION_COPY.analisis.description}
      />

      <div
        role="tablist"
        aria-label="Preguntas de análisis"
        className="flex flex-wrap gap-1 border-b border-border pb-2"
      >
        {ANALISIS_TABS.map((item) => (
          <button
            key={item.id}
            id={`auto-analisis-tab-${item.id}`}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            aria-controls={`auto-analisis-panel-${item.id}`}
            tabIndex={tab === item.id ? 0 : -1}
            data-testid={`auto-analisis-tab-${item.id}`}
            onClick={() => setTab(item.id)}
            onKeyDown={(event) => onTabKeyDown(event, item.id)}
            className={cn(
              "rounded-md px-3 py-1.5 text-sm font-medium text-muted-foreground hover:bg-accent hover:text-foreground",
              tab === item.id && "bg-accent text-primary",
            )}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "dia-d" ? (
        <section
          role="tabpanel"
          id="auto-analisis-panel-dia-d"
          aria-labelledby="auto-analisis-tab-dia-d"
          tabIndex={0}
          className="space-y-2"
        >
          <AutoSectionBlockHeading id="auto-analisis-dia-d">
            Resultado y contraste con lo que después ocurrió
          </AutoSectionBlockHeading>
          <AutoTechnicalDetail testId="auto-analisis-dia-d-technical">
            <p>
              «DÍA-D · feedback OOS»: comparación entre lo que el replay declaró
              y lo que después ocurrió realmente (out-of-sample).
            </p>
          </AutoTechnicalDetail>
          <DiaDAutoPanel />
          <AutoSectionBlockHeading id="auto-analisis-estudio">
            Auditoría por valor: estrategia, porqué, señal y resultado
          </AutoSectionBlockHeading>
          <AutoTechnicalDetail testId="auto-analisis-estudio-technical">
            <p>
              «ESTUDIO»: reúne por valor la estrategia elegida (identidad
              exacta), la señal, el resultado en R (feedback) y en dinero
              (reporte financiero OOS). Un valor solo se declara «medido» si R y
              dinero alcanzan su suelo de muestra; nunca un 0.
            </p>
          </AutoTechnicalDetail>
          <EstudioAuditPanel />
        </section>
      ) : null}

      {tab === "evidencia" ? (
        <section
          role="tabpanel"
          id="auto-analisis-panel-evidencia"
          aria-labelledby="auto-analisis-tab-evidencia"
          tabIndex={0}
          className="space-y-2"
        >
          <AutoSectionBlockHeading id="auto-analisis-evidencia">
            Evidencia AUTO
          </AutoSectionBlockHeading>
          <OpsAutoEvidenceSection />
        </section>
      ) : null}

      {tab === "estrategias" ? (
        <section
          role="tabpanel"
          id="auto-analisis-panel-estrategias"
          aria-labelledby="auto-analisis-tab-estrategias"
          tabIndex={0}
          className="space-y-2"
        >
          <AutoSectionBlockHeading id="auto-analisis-estrategias">
            Estrategias
          </AutoSectionBlockHeading>
          <p className="text-sm text-muted-foreground">
            Biblioteca de estrategias, pruebas y optimización viven en el{" "}
            <Link
              to="/backtests?tab=strategies"
              className="underline hover:text-primary"
            >
              Laboratorio · Biblioteca
            </Link>
            .
          </p>
        </section>
      ) : null}

      {tab === "investigacion" ? (
        <section
          role="tabpanel"
          id="auto-analisis-panel-investigacion"
          aria-labelledby="auto-analisis-tab-investigacion"
          tabIndex={0}
          className="space-y-2"
        >
          <AutoSectionBlockHeading id="auto-analisis-investigacion">
            Investigación
          </AutoSectionBlockHeading>
          <p className="text-sm text-muted-foreground">
            Los dictámenes y las explicaciones viven en el{" "}
            <Link to="/research" className="underline hover:text-primary">
              Asesor
            </Link>
            .
          </p>
        </section>
      ) : null}
    </div>
  );
}
