// Filas de las tablas que acompañan a cada gráfica. Funciones puras.
import type { CurvePoint } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";

export interface TableData {
  headers: string[];
  /** La primera celda de cada fila es el minuto. */
  rows: string[][];
}

const cell = (value: number | undefined) => (value === undefined ? "—" : formatNumber(value));

function minutesOf(...curves: CurvePoint[][]): number[] {
  return [...new Set(curves.flat().map((p) => p.minute))].sort((a, b) => a - b);
}

/** Ficha: percentiles del campeón y mediana del rol. */
export function championTable(points: CurvePoint[], baseline: CurvePoint[]): TableData {
  const own = new Map(points.map((p) => [p.minute, p]));
  const role = new Map(baseline.map((p) => [p.minute, p]));
  return {
    headers: ["Minuto", "Partidas", "p10", "p25", "Mediana", "p75", "p90", "Mediana del rol"],
    rows: minutesOf(points, baseline).map((minute) => {
      const p = own.get(minute);
      return [
        String(minute),
        cell(p?.games),
        cell(p?.p10),
        cell(p?.p25),
        cell(p?.p50),
        cell(p?.p75),
        cell(p?.p90),
        cell(role.get(minute)?.p50),
      ];
    }),
  };
}

/** Comparador: mediana, rango central y partidas de cada campeón. */
export function compareTable(champions: { name: string; points: CurvePoint[] }[]): TableData {
  const byMinute = champions.map((c) => new Map(c.points.map((p) => [p.minute, p])));
  return {
    headers: [
      "Minuto",
      ...champions.flatMap(({ name }) => [
        `${name}: mediana`,
        `${name}: p25–p75`,
        `${name}: partidas`,
      ]),
    ],
    rows: minutesOf(...champions.map((c) => c.points)).map((minute) => [
      String(minute),
      ...byMinute.flatMap((points) => {
        const p = points.get(minute);
        return [cell(p?.p50), p ? `${cell(p.p25)}–${cell(p.p75)}` : "—", cell(p?.games)];
      }),
    ]),
  };
}
