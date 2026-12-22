import { describe, expect, it } from "vitest";
import { formatNumber, formatPoints } from "@/lib/format";
import { METRICS, segmentLabel } from "@/lib/labels";
import { commonSegments, pickSegment, segmentKey } from "@/lib/segments";
import { championTable, compareTable } from "@/lib/tables";
import { DETAILS, points } from "./fixtures";

const [a, b, c] = DETAILS;

describe("grupos", () => {
  it("por defecto elige el de más partidas", () => {
    const { selected, fallback } = pickSegment(a!.segments, undefined);
    expect(segmentKey(selected!.segment)).toBe("TOP.all.all");
    expect(fallback).toBe(false);
  });

  it("respeta el pedido si está publicado, y avisa si no", () => {
    expect(pickSegment(a!.segments, "TOP.emerald.all").selected?.sample.games).toBe(150);
    expect(pickSegment(a!.segments, "TOP.diamond.la1").fallback).toBe(true);
  });

  it("al comparar solo ofrece los grupos de los dos", () => {
    expect(commonSegments(a!.segments, b!.segments).map((i) => segmentKey(i.segment))).toEqual([
      "TOP.all.all",
    ]);
    expect(commonSegments(a!.segments, c!.segments)).toEqual([]);
  });

  it("se rotulan en español", () => {
    expect(segmentLabel(a!.segments[0]!.segment)).toBe("Superior · Esmeralda · LAN y LAS");
    expect(METRICS.map((m) => m.id)).toEqual(["gold", "cs", "xp", "damage"]);
  });
});

describe("tablas y formatos", () => {
  it("la ficha lista percentiles y rellena con — donde la curva ya terminó", () => {
    const table = championTable(points("cs", 1, 2), points("cs", 2, 3));
    expect(table.headers).toContain("Mediana del rol");
    expect(table.rows).toHaveLength(4);
    expect(table.rows[2]).toEqual(["2", "390", "11,2", "12,6", "14", "15,4", "16,8", "28"]);
    expect(table.rows[3]?.slice(1, 3)).toEqual(["—", "—"]);
  });

  it("el comparador pone las dos medianas con su rango", () => {
    const table = compareTable([
      { name: "Uno", points: points("cs", 1, 1) },
      { name: "Dos", points: points("cs", 2, 2) },
    ]);
    expect(table.headers).toHaveLength(7);
    expect(table.rows[1]).toEqual(["1", "7", "6,3–7,7", "395", "14", "12,6–15,4", "395"]);
    expect(table.rows[2]?.[1]).toBe("—");
  });

  it("delta va en puntos porcentuales con signo", () => {
    expect(formatPoints(0.032)).toBe("+3,2");
    expect(formatPoints(-0.021)).toBe("-2,1");
    expect(formatPoints(0)).toBe("0,0");
    expect(formatNumber(13100.4)).toBe("13.100,4");
  });
});
