"use client";

// Una métrica por gráfica. Tooltip con ratón y con teclado (flechas, tras enfocar la gráfica).
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { MINUTES } from "@/lib/example-data";
import { formatNumber } from "@/lib/format";

export interface Series {
  name: string;
  /** Un valor por cada entrada de MINUTES. */
  values: number[];
}

// El color sigue a la posición (A, B). La serie B además va punteada.
const STYLES = [
  { color: "var(--series-1)", dash: undefined, mark: "A" },
  { color: "var(--series-2)", dash: "6 4", mark: "B" },
] as const;

const AXIS_TEXT = { fill: "var(--muted)", fontSize: 12 };

/** Separa las etiquetas A/B cuando las dos líneas terminan casi juntas. */
function labelOffsets(series: Series[]): number[] {
  const [a, b] = series.map((s) => s.values.at(-1) ?? 0);
  if (a === undefined || b === undefined) return [0];
  if (Math.abs(a - b) > Math.max(a, b) * 0.08) return [0, 0];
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
  const data = MINUTES.map((minute, i) => ({
    minute,
    ...Object.fromEntries(series.map((s, index) => [`s${index}`, s.values[i] ?? 0])),
  }));
  const offsets = labelOffsets(series);
  const description = `${label} por minuto. ${series.map((s) => s.name).join(" y ")}.`;

  return (
    <div role="group" aria-label={description} className="h-60 w-full">
      <ResponsiveContainer initialDimension={{ width: 360, height: 240 }}>
        <LineChart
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
            ticks={[...MINUTES]}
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
            content={({ active, payload, label: minute }) =>
              active && payload?.length ? (
                <div className="rounded border border-line bg-surface px-3 py-2 text-sm shadow">
                  <p className="text-muted">Minuto {minute}</p>
                  {series.map((s, index) => (
                    <p key={s.name} className="flex items-center gap-2">
                      <span
                        aria-hidden="true"
                        className={`inline-block w-4 border-t-2 ${index === 0 ? "border-series-1" : "border-dashed border-series-2"}`}
                      />
                      <span>{s.name}:</span>
                      <strong className="tabular-nums">
                        {formatNumber(Number(payload[index]?.value))}
                      </strong>
                    </p>
                  ))}
                </div>
              ) : null
            }
          />
          {series.map((s, index) => {
            const style = STYLES[index] ?? STYLES[0];
            return (
              <Line
                key={s.name}
                dataKey={`s${index}`}
                name={s.name}
                stroke={style.color}
                strokeWidth={2}
                strokeDasharray={style.dash}
                dot={{ r: 4, fill: style.color, stroke: "var(--surface)", strokeWidth: 2 }}
                activeDot={{ r: 6, fill: style.color, stroke: "var(--surface)", strokeWidth: 2 }}
                isAnimationActive={false}
                label={
                  series.length > 1
                    ? ({ x, y, index: point }) =>
                        point === MINUTES.length - 1 ? (
                          <text
                            x={Number(x) + 8}
                            y={Number(y) + 4 + (offsets[index] ?? 0)}
                            fill="var(--text)"
                            fontSize={12}
                          >
                            {style.mark}
                          </text>
                        ) : null
                    : false
                }
              />
            );
          })}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
