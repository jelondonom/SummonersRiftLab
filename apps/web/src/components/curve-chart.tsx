"use client";

// Una métrica por gráfica. Línea = mediana; banda = p25–p75.
// Tooltip con ratón y con teclado (flechas, tras enfocar la gráfica).
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { CurvePoint } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";

export interface Series {
  name: string;
  points: CurvePoint[];
  color: string;
  dash?: string;
  /** Sombrea el rango p25–p75. */
  band?: boolean;
  /** Letra junto al final de la línea (comparador). */
  mark?: string;
}

const AXIS_TEXT = { fill: "var(--muted)", fontSize: 12 };

/** Separa las etiquetas A/B cuando las dos líneas terminan casi juntas. */
function labelOffsets(series: Series[]): number[] {
  const [a, b] = series.map((s) => s.points.at(-1)?.p50);
  if (a === undefined || b === undefined || Math.abs(a - b) > Math.max(a, b) * 0.08) return [0, 0];
  return a >= b ? [-7, 7] : [7, -7];
}

export function CurveChart({
  label,
  unit,
  series,
}: {
  label: string;
  unit: string;
  series: Series[];
}) {
  const byMinute = series.map((s) => new Map(s.points.map((p) => [p.minute, p])));
  const minutes = [...new Set(series.flatMap((s) => s.points.map((p) => p.minute)))].sort(
    (a, b) => a - b,
  );
  const data = minutes.map((minute) => ({
    minute,
    ...Object.fromEntries(
      byMinute.flatMap((points, index) => {
        const p = points.get(minute);
        return [
          [`s${index}`, p?.p50],
          [`band${index}`, p && [p.p25, p.p75]],
        ];
      }),
    ),
  }));
  const offsets = labelOffsets(series);
  const last = minutes.at(-1) ?? 0;
  const ticks = Array.from({ length: Math.floor(last / 5) + 1 }, (_, i) => i * 5);
  const description = `${label} por minuto. ${series.map((s) => s.name).join(" y ")}.`;

  return (
    <div role="group" aria-label={description} className="h-60 w-full">
      <ResponsiveContainer initialDimension={{ width: 360, height: 240 }}>
        <ComposedChart
          data={data}
          title={description}
          desc="Usa las flechas izquierda y derecha para recorrer los minutos."
          // El margen superior deja sitio a las etiquetas A/B.
          margin={{ top: 16, right: 20, bottom: 20, left: 12 }}
        >
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis
            dataKey="minute"
            type="number"
            domain={[0, "dataMax"]}
            ticks={ticks}
            stroke="var(--line)"
            tick={AXIS_TEXT}
            label={{ value: "Minuto", position: "insideBottom", offset: -12, ...AXIS_TEXT }}
          />
          <YAxis
            width={56}
            stroke="var(--line)"
            tick={AXIS_TEXT}
            tickFormatter={formatNumber}
            niceTicks="snap125"
            label={{ value: unit, angle: -90, position: "insideLeft", offset: -4, ...AXIS_TEXT }}
          />
          <Tooltip
            isAnimationActive={false}
            cursor={{ stroke: "var(--muted)" }}
            content={({ active, label: minute }) =>
              active ? (
                <div className="rounded border border-line bg-surface px-3 py-2 text-sm shadow">
                  <p className="text-muted">Minuto {minute}</p>
                  {series.map((s, index) => {
                    const p = byMinute[index]?.get(Number(minute));
                    return (
                      <p key={s.name} className="flex items-center gap-2">
                        <span
                          aria-hidden="true"
                          className="inline-block w-4 border-t-2"
                          style={{ borderColor: s.color, borderStyle: s.dash ? "dashed" : "solid" }}
                        />
                        <span>{s.name}:</span>
                        <strong className="tabular-nums">{p ? formatNumber(p.p50) : "—"}</strong>
                        {p && (
                          <span className="text-muted">
                            ({formatNumber(p.p25)}–{formatNumber(p.p75)})
                          </span>
                        )}
                      </p>
                    );
                  })}
                </div>
              ) : null
            }
          />
          {series.map((s, index) =>
            s.band ? (
              <Area
                key={`band-${s.name}`}
                dataKey={`band${index}`}
                stroke="none"
                fill={s.color}
                fillOpacity={0.18}
                activeDot={false}
                isAnimationActive={false}
              />
            ) : null,
          )}
          {series.map((s, index) => {
            const end = s.points.at(-1)?.minute;
            return (
              <Line
                key={s.name}
                dataKey={`s${index}`}
                name={s.name}
                stroke={s.color}
                strokeWidth={2}
                strokeDasharray={s.dash}
                dot={false}
                activeDot={{ r: 5, fill: s.color, stroke: "var(--surface)", strokeWidth: 2 }}
                isAnimationActive={false}
                label={
                  s.mark
                    ? ({ x, y, index: point }) =>
                        minutes[Number(point)] === end ? (
                          <text
                            x={Number(x) + 6}
                            y={Number(y) + 4 + (offsets[index] ?? 0)}
                            fill="var(--text)"
                            fontSize={12}
                          >
                            {s.mark}
                          </text>
                        ) : null
                    : false
                }
              />
            );
          })}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
