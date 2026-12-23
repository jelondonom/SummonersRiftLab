// Retratos de campeón desde Data Dragon (CDN estático de Riot: sin key). Solo en el servidor.
//
// Son un adorno: si algo falla, la página sale sin imágenes. Solo se enlaza una imagen cuando
// el `key` de la API existe en el champion.json del parche; así no hay peticiones rotas.
import { cache } from "react";

const TIMEOUT_MS = 3_000;
const VERSION = /^\d+(\.\d+)+$/;
const IMAGE_FILE = /^[A-Za-z0-9_]+\.png$/;

async function getJson(url: string, revalidate: number): Promise<unknown> {
  const response = await fetch(url, {
    cache: "force-cache",
    next: { revalidate },
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) throw new Error(`Data Dragon: ${response.status}`);
  return response.json();
}

/** La versión más reciente de un parche (`16.24` -> `16.24.1`). `versions` es un dato externo. */
export function newestVersion(versions: unknown, patch: string): string | undefined {
  if (!Array.isArray(versions)) return undefined;
  return versions
    .filter((v): v is string => typeof v === "string" && VERSION.test(v))
    .filter((v) => v.startsWith(`${patch}.`))
    .sort((a, b) => b.localeCompare(a, "en", { numeric: true }))[0];
}

/** `key` del campeón -> URL de su retrato en ese parche. */
export const championImages = cache(async (patch: string): Promise<Map<string, string>> => {
  const base = process.env.SRL_DDRAGON_URL ?? "https://ddragon.leagueoflegends.com";
  try {
    const version = newestVersion(await getJson(`${base}/api/versions.json`, 3_600), patch);
    if (!version) return new Map();
    const file = (await getJson(`${base}/cdn/${version}/data/es_MX/champion.json`, 86_400)) as {
      data: Record<string, { image: { full: string } }>;
    };
    return new Map(
      Object.entries(file.data)
        .filter(([, champion]) => IMAGE_FILE.test(champion.image.full))
        .map(([key, champion]) => [key, `${base}/cdn/${version}/img/champion/${champion.image.full}`]),
    );
  } catch {
    return new Map();
  }
});
