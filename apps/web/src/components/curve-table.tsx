// Alternativa accesible a la gráfica: los mismos datos en una tabla desplegable.
import type { TableData } from "@/lib/tables";

export function CurveTable({ label, table }: { label: string; table: TableData }) {
  return (
    <details className="text-sm">
      <summary className="cursor-pointer text-muted">Ver tabla: {label}</summary>
      {/* Enfocable para poder desplazarla con el teclado cuando no cabe. */}
      <div
        className="max-h-96 overflow-auto"
        tabIndex={0}
        role="region"
        aria-label={`Tabla de ${label}`}
      >
        <table className="mt-2 w-full tabular-nums">
          <caption className="sr-only">{label} por minuto</caption>
          <thead>
            <tr className="border-b border-line">
              {table.headers.map((header, i) => (
                <th
                  key={header}
                  scope="col"
                  className={`px-1 py-1 ${i ? "text-right" : "text-left"}`}
                >
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {table.rows.map(([minute, ...cells]) => (
              <tr key={minute} className="border-b border-line">
                <th scope="row" className="px-1 py-1 text-left font-normal">
                  {minute}
                </th>
                {cells.map((value, i) => (
                  <td key={i} className="px-1 py-1 text-right">
                    {value}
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
