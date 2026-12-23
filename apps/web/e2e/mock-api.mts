// API simulada para los e2e: el CI no necesita PostgreSQL. Imita las reglas del ADR 0004
// que la web debe respetar: `patch` explícito y parámetros válidos.
import { rmSync } from "node:fs";
import { createServer } from "node:http";
import {
  CHAMPIONS,
  curve,
  DDRAGON_CHAMPIONS,
  DDRAGON_VERSIONS,
  DETAILS,
  meta,
  OLD_PATCH,
  PATCH,
  SPIKES,
} from "../tests/fixtures.ts";

const PORT = Number(process.env.MOCK_API_PORT ?? 3124);
// Distinto en cada arranque: Next no reutiliza respuestas de una ejecución anterior.
const RELEASE_ID = `1624-e2e-${Date.now().toString(36)}-synthetic`;

// Cuadrado gris de 1x1 en lugar de los retratos: no se usan assets de Riot.
const PIXEL = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkaPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
);

// Que Next no reutilice un champion.json de una ejecución anterior.
rmSync(".next/cache/fetch-cache", { recursive: true, force: true });

function answer(url: URL): [number, unknown] {
  const error = (status: number, code: string): [number, unknown] => [
    status,
    { code, message: "mock", request_id: "req-prueba-1" },
  ];
  if (url.pathname === "/v1/meta") return [200, meta(RELEASE_ID)];
  if (url.pathname === "/api/versions.json") return [200, DDRAGON_VERSIONS];
  if (url.pathname.endsWith("/data/es_MX/champion.json")) return [200, DDRAGON_CHAMPIONS];

  const patch = url.searchParams.get("patch");
  if (patch !== PATCH && patch !== OLD_PATCH) return error(422, "invalid_request");
  const published = DETAILS.filter((d) => patch === PATCH || d.champion.key !== "PruebaC");
  if (url.pathname === "/v1/champions") {
    return [200, { ...CHAMPIONS, patch, champions: published.map((d) => d.champion) }];
  }

  const match = /^\/v1\/champions\/(\d+)(?:\/(curves|spikes))?$/.exec(url.pathname);
  const detail = published.find((d) => d.champion.champion_id === Number(match?.[1]));
  if (!detail) return error(404, "champion_not_found");
  const id = detail.champion.champion_id;
  const resource = match?.[2];
  if (!resource) return [200, detail];

  const { segments } = detail;
  const found = segments.find(
    ({ segment }) =>
      segment.role === url.searchParams.get("role") &&
      segment.tier === url.searchParams.get("tier") &&
      segment.platform === url.searchParams.get("platform"),
  );
  if (!found) return error(404, "segment_not_available");
  if (resource === "spikes") {
    return [200, { champion_id: id, segment: found.segment, spikes: id === 1 ? SPIKES : [] }];
  }
  if (id === 4) return error(500, "internal");
  const metric = url.searchParams.get("metric");
  if (metric !== "gold" && metric !== "cs" && metric !== "xp" && metric !== "damage") {
    return error(422, "invalid_request");
  }
  return [200, curve(id, metric, found.segment)];
}

createServer((request, response) => {
  const url = new URL(request.url ?? "/", `http://127.0.0.1:${PORT}`);
  if (url.pathname.includes("/img/champion/")) {
    response.writeHead(200, { "content-type": "image/png" });
    response.end(PIXEL);
    return;
  }
  const [status, body] = answer(url);
  response.writeHead(status, { "content-type": "application/json" });
  response.end(JSON.stringify(body));
}).listen(PORT, "127.0.0.1");
