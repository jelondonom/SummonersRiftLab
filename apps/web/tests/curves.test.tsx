import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ApiErrorPanel } from "@/components/api-error-panel";
import { CurveChart, type Series } from "@/components/curve-chart";
import { CurveGrid, type MetricData } from "@/components/curve-grid";
import { CurveTable } from "@/components/curve-table";
import { SpikeTable } from "@/components/spike-table";
import type { Metric } from "@/lib/api/types";
import { compareTable } from "@/lib/tables";
import { points, SPIKES } from "./fixtures";

const one: Series = { name: "Uno", points: points("cs"), color: "blue", band: true, mark: "A" };
const two: Series = {
  name: "Dos",
  points: points("cs", 1.02),
  color: "red",
  dash: "6 4",
  mark: "B",
};

describe("CurveChart", () => {
  it("rotula los ejes, describe la gráfica y sombrea p25–p75", () => {
    const { container } = render(<CurveChart label="Farm (CS)" unit="CS" series={[one]} />);
    expect(screen.getByRole("group", { name: "Farm (CS) por minuto. Uno." })).toBeTruthy();
    expect(container.textContent).toContain("Minuto");
    expect(container.querySelectorAll(".recharts-line-curve")).toHaveLength(1);
    expect(container.querySelectorAll(".recharts-area-area")).toHaveLength(1);
  });

  it("distingue la segunda serie sin depender del color", () => {
    const { container } = render(<CurveChart label="Oro total" unit="Oro" series={[one, two]} />);
    const lines = container.querySelectorAll(".recharts-line-curve");
    expect(lines).toHaveLength(2);
    expect(lines[1]?.getAttribute("stroke-dasharray")).toBe("6 4");
    const texts = [...container.querySelectorAll("svg text")].map((t) => t.textContent);
    expect(texts).toEqual(expect.arrayContaining(["A", "B"]));
  });
});

describe("CurveTable y CurveGrid", () => {
  const table = compareTable([one, two]);

  it("tiene una fila por minuto", () => {
    render(<CurveTable label="Oro total" table={table} />);
    const rows = within(screen.getByRole("table", { hidden: true })).getAllByRole("row", {
      hidden: true,
    });
    expect(rows).toHaveLength(table.rows.length + 1);
  });

  it("una métrica que falla no tumba las demás", () => {
    const ok: MetricData = { series: [one, two], table };
    const data: Record<Metric, MetricData> = {
      gold: ok,
      cs: { failure: { ok: false, code: "internal", requestId: "r-1" } },
      xp: ok,
      damage: ok,
    };
    render(<CurveGrid data={data} />);
    expect(screen.getAllByRole("heading", { level: 2 })).toHaveLength(4);
    expect(screen.getByRole("alert").textContent).toContain("Referencia: r-1");
    expect(screen.getByRole("list", { name: "Leyenda" }).textContent).toContain("B: Dos");
  });
});

describe("SpikeTable", () => {
  it("rotula delta como victorias sobre lo esperado, con su intervalo", () => {
    render(<SpikeTable spikes={SPIKES} />);
    expect(screen.getByRole("columnheader", { name: "Victorias sobre lo esperado" })).toBeTruthy();
    const row = screen.getByRole("row", { name: /Nivel 6/ });
    expect(row.textContent).toContain("+3,2 pp");
    expect(row.textContent).toContain("de -1,0 a +7,4 pp");
  });

  it("dice cuando no hay ningún momento con muestra", () => {
    const { container } = render(<SpikeTable spikes={[]} />);
    expect(container.textContent).toContain("Ningún momento llega a la muestra mínima");
  });
});

describe("ApiErrorPanel", () => {
  it("muestra un texto propio por código, no el mensaje de la API", () => {
    render(<ApiErrorPanel failure={{ ok: false, code: "not_ready" }} />);
    expect(screen.getByRole("alert").textContent).toContain("Todavía no hay datos publicados.");
  });
});
