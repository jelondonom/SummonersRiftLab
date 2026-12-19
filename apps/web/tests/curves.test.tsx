import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CurveChart } from "@/components/curve-chart";
import { CurveGrid } from "@/components/curve-grid";
import { CurveTable } from "@/components/curve-table";
import { EXAMPLE_CHAMPIONS, METRICS, MINUTES } from "@/lib/example-data";

const one = { name: "Uno", values: [0, 10, 20, 30, 40, 50, 60] };
const two = { name: "Dos", values: [0, 12, 22, 32, 42, 52, 61] };

describe("CurveChart", () => {
  it("rotula los dos ejes y describe la gráfica", () => {
    const { container } = render(<CurveChart label="Farm (CS)" unit="CS" series={[one]} />);
    expect(screen.getByRole("group", { name: "Farm (CS) por minuto. Uno." })).toBeTruthy();
    expect(container.textContent).toContain("Minuto");
    expect(container.textContent).toContain("CS");
    expect(container.querySelectorAll(".recharts-line-curve")).toHaveLength(1);
  });

  it("distingue la segunda serie sin depender del color", () => {
    const { container } = render(<CurveChart label="Oro total" unit="Oro" series={[one, two]} />);
    const lines = container.querySelectorAll(".recharts-line-curve");
    expect(lines).toHaveLength(2);
    expect(lines[0]?.getAttribute("stroke-dasharray")).toBeNull();
    expect(lines[1]?.getAttribute("stroke-dasharray")).toBe("6 4");
    const labels = [...container.querySelectorAll("svg text")].map((t) => t.textContent);
    expect(labels).toContain("A");
    expect(labels).toContain("B");
  });
});

describe("CurveTable", () => {
  it("tiene una fila por minuto con sus valores", () => {
    render(<CurveTable label="Oro total" series={[one, two]} />);
    const table = screen.getByRole("table", { hidden: true });
    const rows = within(table).getAllByRole("row", { hidden: true });
    expect(rows).toHaveLength(MINUTES.length + 1);
    expect(rows.at(-1)?.textContent).toBe("306061");
  });
});

describe("CurveGrid", () => {
  const [first, second] = EXAMPLE_CHAMPIONS;

  it("muestra una sección por métrica, sin leyenda si hay un campeón", () => {
    render(<CurveGrid champions={[first!]} />);
    expect(screen.getAllByRole("heading", { level: 2 })).toHaveLength(METRICS.length);
    expect(screen.queryByRole("list", { name: "Leyenda" })).toBeNull();
  });

  it("muestra la leyenda con los dos nombres al comparar", () => {
    render(<CurveGrid champions={[first!, second!]} />);
    const legend = screen.getByRole("list", { name: "Leyenda" });
    expect(legend.textContent).toContain(`A: ${first!.name}`);
    expect(legend.textContent).toContain(`B: ${second!.name}`);
  });
});
