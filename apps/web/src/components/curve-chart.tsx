// Gráfica de líneas en SVG, sin dependencias. Provisional hasta aprobar Recharts.
import { MINUTES } from "@/lib/example-data";

export interface Series {
  name: string;
  /** Un valor por cada entrada de MINUTES. */
  values: number[];
}

const WIDTH = 360;
const HEIGHT = 220;
const PLOT = { left: 56, right: 340, top: 10, bottom: 172 };
const Y_TICKS = 4;

// El color sigue a la posición (A, B). La serie B además va punteada.
const STYLES = [
  { color: "var(--series-1)", dash: undefined, mark: "A" },
  { color: "var(--series-2)", dash: "6 4", mark: "B" },
] as const;

const format = new Intl.NumberFormat("es-CO");

/** Redondea hacia arriba a un máximo de eje legible (1, 2, 2.5 o 5 × 10^n). */
function niceMax(value: number): number {
  const step = value / Y_TICKS || 1;
  const magnitude = 10 ** Math.floor(Math.log10(step));
  const nice = [1, 2, 2.5, 5, 10].find((n) => n * magnitude >= step) ?? 10;
  return nice * magnitude * Y_TICKS;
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
  const yMax = niceMax(Math.max(...series.flatMap((s) => s.values)));
  const lastMinute = MINUTES[MINUTES.length - 1] ?? 1;
  const x = (minute: number) => PLOT.left + (minute / lastMinute) * (PLOT.right - PLOT.left);
  const y = (value: number) => PLOT.bottom - (value / yMax) * (PLOT.bottom - PLOT.top);

  // Etiquetas A/B al final de cada línea, separadas si las líneas terminan juntas.
  const endY = series.map((s) => y(s.values[s.values.length - 1] ?? 0));
  const [endA, endB] = endY;
  if (endA !== undefined && endB !== undefined && Math.abs(endA - endB) < 12) {
    const middle = (endA + endB) / 2;
    const direction = endA <= endB ? 1 : -1;
    endY[0] = middle - 6 * direction;
    endY[1] = middle + 6 * direction;
  }

  return (
    <svg
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      role="img"
      aria-label={`${label} por minuto. ${series.map((s) => s.name).join(" y ")}. Valores en la tabla.`}
      className="h-auto w-full text-[11px]"
    >
      {Array.from({ length: Y_TICKS + 1 }, (_, i) => (yMax / Y_TICKS) * i).map((tick) => (
        <g key={tick}>
          <line x1={PLOT.left} x2={PLOT.right} y1={y(tick)} y2={y(tick)} stroke="var(--line)" />
          <text x={PLOT.left - 6} y={y(tick) + 4} textAnchor="end" fill="var(--muted)">
            {format.format(tick)}
          </text>
        </g>
      ))}
      {MINUTES.map((minute) => (
        <text key={minute} x={x(minute)} y={PLOT.bottom + 16} textAnchor="middle" fill="var(--muted)">
          {minute}
        </text>
      ))}
      <text x={(PLOT.left + PLOT.right) / 2} y={HEIGHT - 8} textAnchor="middle" fill="var(--muted)">
        Minuto
      </text>
      <text
        transform={`translate(10 ${(PLOT.top + PLOT.bottom) / 2}) rotate(-90)`}
        textAnchor="middle"
        fill="var(--muted)"
      >
        {unit}
      </text>

      {series.map((s, index) => {
        const style = STYLES[index] ?? STYLES[0];
        const points = MINUTES.map((minute, i) => ({ minute, value: s.values[i] ?? 0 }));
        return (
          <g key={s.name}>
            <polyline
              points={points.map((p) => `${x(p.minute)},${y(p.value)}`).join(" ")}
              fill="none"
              stroke={style.color}
              strokeWidth={2}
              strokeDasharray={style.dash}
            />
            {points.map((p) => (
              <g key={p.minute}>
                <circle
                  cx={x(p.minute)}
                  cy={y(p.value)}
                  r={4}
                  fill={style.color}
                  stroke="var(--surface)"
                  strokeWidth={2}
                />
                {/* Zona de hover más grande que el punto, con tooltip nativo. */}
                <circle cx={x(p.minute)} cy={y(p.value)} r={10} fill="transparent">
                  <title>{`${s.name} · minuto ${p.minute}: ${format.format(p.value)}`}</title>
                </circle>
              </g>
            ))}
            {series.length > 1 && (
              <text x={PLOT.right + 8} y={(endY[index] ?? 0) + 4} fill="var(--text)">
                {style.mark}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
