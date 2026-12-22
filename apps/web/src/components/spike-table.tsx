// Asociación observada entre un momento de la partida y el resultado. Describe, no recomienda.
import type { Spike } from "@/lib/api/types";
import { formatNumber, formatPoints } from "@/lib/format";

const HEADERS = ["Minuto mediano", "Victorias sobre lo esperado", "Intervalo 95 %", "Partidas"];

export function SpikeTable({ spikes }: { spikes: Spike[] }) {
  return (
    <>
      <p className="mb-2 text-sm text-muted">
        Victorias reales menos las esperadas según el estado de la partida justo antes, en puntos
        porcentuales (pp), con su intervalo del 95 %. Si el intervalo incluye el 0, no se distingue
        de lo esperado. Es una asociación, no una causa. En orden de minuto.
      </p>
      {spikes.length === 0 ? (
        <p>Ningún momento llega a la muestra mínima en este grupo.</p>
      ) : (
        <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Tabla de momentos">
          <table className="w-full text-sm tabular-nums">
            <caption className="sr-only">Victorias sobre lo esperado por momento</caption>
            <thead>
              <tr className="border-b border-line">
                <th scope="col" className="px-1 py-1 text-left">
                  Momento
                </th>
                {HEADERS.map((header) => (
                  <th key={header} scope="col" className="px-1 py-1 text-right">
                    {header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {spikes.map((spike) => (
                <tr key={`${spike.kind}-${spike.ref_id}`} className="border-b border-line">
                  <th scope="row" className="px-1 py-1 text-left font-normal">
                    {spike.label}
                  </th>
                  <td className="px-1 py-1 text-right">{formatNumber(spike.median_minute)}</td>
                  <td className="px-1 py-1 text-right">{formatPoints(spike.delta)} pp</td>
                  <td className="px-1 py-1 text-right">
                    de {formatPoints(spike.ci_low)} a {formatPoints(spike.ci_high)} pp
                  </td>
                  <td className="px-1 py-1 text-right">{formatNumber(spike.sample.games)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
