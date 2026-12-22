// Una gráfica por métrica (nunca dos ejes Y), con leyenda común.
import { ApiErrorPanel } from "@/components/api-error-panel";
import { CurveChart, type Series } from "@/components/curve-chart";
import { CurveTable } from "@/components/curve-table";
import type { ApiFailure } from "@/lib/api/client";
import type { Metric } from "@/lib/api/types";
import { METRICS } from "@/lib/labels";
import type { TableData } from "@/lib/tables";

export type MetricData = { series: Series[]; table: TableData } | { failure: ApiFailure };

export function CurveGrid({ data }: { data: Record<Metric, MetricData> }) {
  // Las series son las mismas en las cuatro métricas: la leyenda sale de la primera disponible.
  const legend = Object.values(data).find((item) => "series" in item)?.series ?? [];

  return (
    <>
      <ul aria-label="Leyenda" className="mb-4 flex flex-wrap gap-4 text-sm">
        {legend.map((s) => (
          <li key={s.name} className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className="inline-block w-6 border-t-2"
              style={{ borderColor: s.color, borderStyle: s.dash ? "dashed" : "solid" }}
            />
            {s.mark ? `${s.mark}: ` : ""}
            {s.name}
            {s.band ? " (línea: mediana; banda: p25–p75)" : ""}
          </li>
        ))}
      </ul>
      <div className="grid gap-8 md:grid-cols-2">
        {METRICS.map(({ id, label, unit }) => {
          const item = data[id];
          return (
            <section key={id} aria-labelledby={`metric-${id}`} className="min-w-0">
              <h2 id={`metric-${id}`} className="mb-2 font-semibold">
                {label}
              </h2>
              {"failure" in item ? (
                <ApiErrorPanel failure={item.failure} />
              ) : (
                <>
                  <CurveChart label={label} unit={unit} series={item.series} />
                  <CurveTable label={label} table={item.table} />
                </>
              )}
            </section>
          );
        })}
      </div>
    </>
  );
}
