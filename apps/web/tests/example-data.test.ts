import { describe, expect, it } from "vitest";
import { EXAMPLE_CHAMPIONS, findChampion, METRICS, MINUTES } from "@/lib/example-data";
import { formatNumber } from "@/lib/format";

describe("datos de ejemplo", () => {
  it("se reconocen como falsos por el nombre y el id", () => {
    for (const champion of EXAMPLE_CHAMPIONS) {
      expect(champion.name).toContain("Ejemplo");
      expect(champion.id).toMatch(/^ejemplo-/);
    }
  });

  it("tienen un valor por minuto en cada métrica, sin bajar (son acumulados)", () => {
    for (const champion of EXAMPLE_CHAMPIONS) {
      for (const { id } of METRICS) {
        const values = champion.curves[id];
        expect(values).toHaveLength(MINUTES.length);
        expect(values).toEqual([...values].sort((a, b) => a - b));
      }
    }
  });

  it("busca por id", () => {
    expect(findChampion("ejemplo-b")?.name).toBe("Campeón Ejemplo B");
    expect(findChampion("no-existe")).toBeUndefined();
  });

  it("formatea los miles en es-CO", () => {
    expect(formatNumber(13100)).toBe("13.100");
  });
});
