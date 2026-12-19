// Una gráfica por métrica (nunca dos ejes Y), con leyenda si hay dos series.
import { CurveChart } from "@/components/curve-chart";
import { CurveTable } from "@/components/curve-table";
import { type ExampleChampion, METRICS } from "@/lib/example-data";

export function CurveGrid({ champions }: { champions: ExampleChampion[] }) {
  return (
    <>
      {champions.length > 1 && (
        <ul aria-label="Leyenda" className="mb-4 flex flex-wrap gap-4 text-sm">
          {champions.map((champion, index) => (
            <li key={champion.id} className="flex items-center gap-2">
              <span
                aria-hidden="true"
                className={`inline-block w-6 border-t-2 ${index === 0 ? "border-series-1" : "border-dashed border-series-2"}`}
              />
              {index === 0 ? "A" : "B"}: {champion.name}
            </li>
          ))}
        </ul>
      )}
      <div className="grid gap-8 md:grid-cols-2">
        {METRICS.map((metric) => {
          const series = champions.map((champion) => ({
            name: champion.name,
            values: champion.curves[metric.id],
          }));
          return (
            <section key={metric.id} aria-labelledby={`metric-${metric.id}`}>
              <h2 id={`metric-${metric.id}`} className="mb-2 font-semibold">
                {metric.label}
              </h2>
              <CurveChart label={metric.label} unit={metric.unit} series={series} />
              <CurveTable label={metric.label} series={series} />
            </section>
          );
        })}
      </div>
    </>
  );
}
