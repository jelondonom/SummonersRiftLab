// Alternativa accesible a la gráfica: los mismos datos en una tabla desplegable.
import type { Series } from "@/components/curve-chart";
import { MINUTES } from "@/lib/example-data";

const format = new Intl.NumberFormat("es-CO");

export function CurveTable({ label, series }: { label: string; series: Series[] }) {
  return (
    <details className="text-sm">
      <summary className="cursor-pointer text-muted">Ver tabla: {label}</summary>
      <div className="overflow-x-auto">
        <table className="mt-2 w-full tabular-nums">
          <caption className="sr-only">{label} por minuto (datos de ejemplo, falsos)</caption>
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="py-1 text-left">
                Minuto
              </th>
              {series.map((s) => (
                <th key={s.name} scope="col" className="py-1 text-right">
                  {s.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {MINUTES.map((minute, i) => (
              <tr key={minute} className="border-b border-line">
                <th scope="row" className="py-1 text-left font-normal">
                  {minute}
                </th>
                {series.map((s) => (
                  <td key={s.name} className="py-1 text-right">
                    {format.format(s.values[i] ?? 0)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
