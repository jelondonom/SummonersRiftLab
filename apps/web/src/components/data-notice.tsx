// Avisos sobre la publicación que se está mostrando. Cada página pasa la del parche elegido.
import type { PatchRelease } from "@/lib/api/client";

export function DataNotice({ release, fallback }: { release: PatchRelease; fallback: boolean }) {
  return (
    <>
      {release.synthetic && (
        // La publicación lo declara con el sufijo `-synthetic` en `release_id`.
        <p role="note" className="mb-6 rounded border border-line bg-warning-surface px-4 py-2 text-sm">
          <strong>Datos sintéticos, falsos.</strong> Campeones y cifras generados para pruebas. No
          salen de partidas reales.
        </p>
      )}
      {fallback && (
        <p role="status" className="mb-6">
          El parche pedido no está publicado. Se muestra el {release.patch}.
        </p>
      )}
    </>
  );
}
