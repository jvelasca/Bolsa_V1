/**
 * Tests — contenido de Ayuda de AUTO, Simular valor, Monitor AUTO, Ficha de análisis
 * y Aprendizaje gobernado: enlaces reales e invariantes de gobernanza.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import {
  AUTO_HELP_INVARIANTS,
  AUTO_HELP_MONEY_PHRASE,
  AUTO_HELP_NAV,
  AutoHelpSection,
  AutoMonitorHelpSection,
  AutoSimularValorHelpSection,
  LearningHelpSection,
  TechnicalAnalysisHelpSection,
} from "@/features/help/auto-help-content";

afterEach(() => cleanup());

function renderWithRouter(node: React.ReactNode) {
  return render(<MemoryRouter>{node}</MemoryRouter>);
}

describe("AUTO help content", () => {
  it("AutoHelpSection exposes the real AUTO routes and invariants", () => {
    renderWithRouter(<AutoHelpSection />);
    const text = screen.getByTestId("help-auto-section").textContent ?? "";
    expect(text).toContain("DINERO VIRTUAL");
    expect(text).toMatch(/activationAllowed\s*=\s*false/);
    expect(text).toMatch(/Gate 0 PIT\s*=\s*BLOCKED/);
    expect(text).toMatch(/OFF por defecto/);
    expect(text).toMatch(/DIA_D_SIM_RUN_WORKER_ENABLED=false/);
    expect(text).toMatch(/no enciende AUTO, PAPER ni LIVE/);

    expect(AUTO_HELP_MONEY_PHRASE).toMatch(/DINERO VIRTUAL/);
    expect(AUTO_HELP_INVARIANTS.length).toBeGreaterThanOrEqual(4);
    expect(AUTO_HELP_NAV.map((item) => item.path)).toEqual(
      expect.arrayContaining([
        "/auto",
        "/auto/operar",
        "/auto/cartera",
        "/auto/actividad",
        "/auto/riesgo",
        "/auto/analisis",
        "/auto/simular-valor",
        "/auto/sistema",
        "/auto-monitor",
      ]),
    );

    expect(screen.getByRole("link", { name: "AUTO" })).toHaveAttribute(
      "href",
      "/auto",
    );
    expect(screen.getByRole("link", { name: "Confirmar" })).toHaveAttribute(
      "href",
      "/confirm",
    );
    expect(screen.getByRole("link", { name: "Simular valor" })).toHaveAttribute(
      "href",
      "/auto/simular-valor",
    );
    expect(screen.getByRole("link", { name: "Monitor AUTO" })).toHaveAttribute(
      "href",
      "/auto-monitor",
    );
  });

  it("AutoSimularValorHelpSection links to the real route and declares local worker nuance", () => {
    renderWithRouter(<AutoSimularValorHelpSection />);
    const root = screen.getByTestId("help-auto-simular-section");
    const text = root.textContent ?? "";
    expect(text).toMatch(/walk-forward/i);
    expect(text).toMatch(/contrafactual/i);
    expect(text).toMatch(/DINERO VIRTUAL/);
    expect(text).toMatch(/DIA_D_SIM_RUN_WORKER_ENABLED=false/);
    expect(text).toMatch(/sin activar AUTO\/PAPER ni LIVE/);
    expect(text).not.toMatch(/docs\/engineering/);
    const links = screen.getAllByRole("link", { name: "/auto/simular-valor" });
    expect(links[0]).toHaveAttribute("href", "/auto/simular-valor");
  });

  it("AutoMonitorHelpSection stays read-only with NO MEDIDO honesty", () => {
    renderWithRouter(<AutoMonitorHelpSection />);
    const text =
      screen.getByTestId("help-auto-monitor-section").textContent ?? "";
    expect(text).toMatch(/NO MEDIDO/);
    expect(text).toMatch(/No interpreta ni re-deriva/);
    expect(text).toMatch(/DIA_D_SIM_RUN_WORKER_ENABLED=false/);
    expect(screen.getByRole("link", { name: "Monitor AUTO" })).toHaveAttribute(
      "href",
      "/auto-monitor",
    );
  });

  it("TechnicalAnalysisHelpSection links to real surfaces and keeps the non-order limit", () => {
    renderWithRouter(<TechnicalAnalysisHelpSection />);
    const text =
      screen.getByTestId("help-technical-analysis-section").textContent ?? "";
    expect(text).toMatch(/no es una orden/i);
    expect(text).toMatch(/sin publicación técnica/i);
    expect(text).toMatch(/fundamental_pit_v1/);
    expect(screen.getByRole("link", { name: "Trading" })).toHaveAttribute(
      "href",
      "/trading",
    );
    expect(screen.getByRole("link", { name: "Operaciones" })).toHaveAttribute(
      "href",
      "/operations",
    );
    expect(screen.getByRole("link", { name: "AUTO" })).toHaveAttribute(
      "href",
      "/auto",
    );
  });

  it("LearningHelpSection declares governance invariants", () => {
    renderWithRouter(<LearningHelpSection />);
    const text = screen.getByTestId("help-learning-section").textContent ?? "";
    expect(text).toMatch(/activationAllowed\s*=\s*false/);
    expect(text).toMatch(/improvementDemonstrated\s*=\s*false/);
    expect(text).toMatch(/AUTO\/PAPER\/LIVE\s*=\s*OFF/);
    expect(text).toMatch(/prerregistro NO AUTORIZADO/);
    expect(text).toMatch(/0 hipótesis selladas/);
    expect(screen.getByRole("link", { name: "Trading" })).toHaveAttribute(
      "href",
      "/trading",
    );
  });
});
