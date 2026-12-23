// Parche elegido en la URL (`?parche=16.23`). Solo vale uno publicado: nunca se reenvía el texto.
import type { PatchRelease } from "@/lib/api/client";

export function pickRelease(
  releases: PatchRelease[],
  requested: string | string[] | undefined,
): { release: PatchRelease; chosen: boolean; fallback: boolean } {
  const match = releases.find((r) => r.patch === requested);
  // `getReleases` garantiza que hay un último parche.
  const release = match ?? releases.find((r) => r.latest)!;
  return {
    release,
    chosen: match !== undefined,
    fallback: requested !== undefined && requested !== "" && !match,
  };
}

/** Parámetros para que un enlace conserve el parche. Vacío si es el último. */
export function patchParams(release: PatchRelease): Record<string, string> {
  return release.latest ? {} : { parche: release.patch };
}

/** Ruta con sus parámetros, sin `?` suelto. */
export function withQuery(path: string, params: Record<string, string>): string {
  const query = new URLSearchParams(params).toString();
  return query ? `${path}?${query}` : path;
}
