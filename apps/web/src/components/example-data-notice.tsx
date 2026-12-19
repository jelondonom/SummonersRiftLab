// Temporal: se borra cuando las páginas lean datos reales de la API.
export function ExampleDataNotice() {
  return (
    <div role="note" className="border-b border-line bg-warning-surface">
      <p className="mx-auto max-w-5xl px-4 py-2 text-sm">
        <strong>Datos de ejemplo, falsos.</strong> Campeones y cifras inventados. No salen de
        partidas reales.
      </p>
    </div>
  );
}
