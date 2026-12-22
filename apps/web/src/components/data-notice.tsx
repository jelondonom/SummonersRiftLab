// Marca los datos sintéticos. La publicación lo declara en el sufijo de `release_id`.
import { connection } from "next/server";
import { getCurrentRelease } from "@/lib/api/client";

export async function DataNotice() {
  await connection(); // se decide en cada petición: el build no necesita la API
  const release = await getCurrentRelease();
  if (!release.ok || !release.data.synthetic) return null;

  return (
    <aside aria-label="Aviso sobre los datos" className="border-b border-line bg-warning-surface">
      <p className="mx-auto max-w-5xl px-4 py-2 text-sm">
        <strong>Datos sintéticos, falsos.</strong> Campeones y cifras generados para pruebas. No
        salen de partidas reales.
      </p>
    </aside>
  );
}
