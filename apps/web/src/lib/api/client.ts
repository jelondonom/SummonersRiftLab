// Cliente de la API (ADR 0004). Solo se usa en el servidor: el navegador nunca llama a la API.
//
// Todo el tráfico de la web sale de una sola IP y la API permite 120 peticiones por minuto.
// Por eso: caché de Next por publicación, y reintento corto si llega un 429.
import { cache } from "react";
import type {
  ApiErrorBody,
  ChampionDetail,
  ChampionList,
  Curve,
  ErrorCode,
  Meta,
  Metric,
  Segment,
  SpikeList,
} from "./types";

const META_TTL_SECONDS = 300;
const DATA_TTL_SECONDS = 86_400;
const TIMEOUT_MS = 5_000;
const MAX_RETRIES = 4;
const MAX_WAIT_SECONDS = 2;

export interface ApiFailure {
  ok: false;
  code: ErrorCode | "unreachable";
  requestId?: string;
}
export type ApiResult<T> = { ok: true; data: T } | ApiFailure;

/** Una publicación: de aquí salen el `patch` explícito y la clave de caché. */
export interface PatchRelease {
  patch: string;
  releaseId: string;
  games: number;
  synthetic: boolean;
  /** Es `latest_patch`: el que se muestra si no se pide otro. */
  latest: boolean;
}

type FetchOptions = RequestInit & { next: { revalidate: number } };

const sleep = (seconds: number) => new Promise((done) => setTimeout(done, seconds * 1000));

async function failure(response: Response): Promise<ApiFailure> {
  try {
    const body = (await response.json()) as ApiErrorBody;
    if (body.code) return { ok: false, code: body.code, requestId: body.request_id };
  } catch {
    // El cuerpo no es un ApiError (por ejemplo, la página de un proxy).
  }
  return { ok: false, code: response.status === 429 ? "rate_limited" : "internal" };
}

async function request<T>(path: string, options: FetchOptions): Promise<ApiResult<T>> {
  const base = process.env.SRL_API_URL ?? "http://127.0.0.1:8000";
  for (let attempt = 0; ; attempt++) {
    try {
      const response = await fetch(new URL(path, base), {
        ...options,
        cache: "force-cache", // Next solo guarda las respuestas 200
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
      if (response.ok) return { ok: true, data: (await response.json()) as T };

      const wait = Number(response.headers.get("retry-after") ?? 1);
      if (response.status === 429 && attempt < MAX_RETRIES && wait <= MAX_WAIT_SECONDS) {
        await sleep(wait);
        continue;
      }
      return await failure(response);
    } catch {
      return { ok: false, code: "unreachable" };
    }
  }
}

/** `/v1/meta` va primero: el resto de peticiones usa uno de sus parches. */
export const getReleases = cache(async (): Promise<ApiResult<PatchRelease[]>> => {
  const meta = await request<Meta>("/v1/meta", { next: { revalidate: META_TTL_SECONDS } });
  if (!meta.ok) return meta;
  const releases = meta.data.releases.map((r) => ({
    patch: r.patch,
    releaseId: r.release_id,
    games: r.games,
    synthetic: r.release_id.endsWith("-synthetic"),
    latest: r.patch === meta.data.latest_patch,
  }));
  if (!releases.some((r) => r.latest)) return { ok: false, code: "not_ready" };
  return { ok: true, data: releases };
});

function published<T>(
  release: PatchRelease,
  path: string,
  params: Record<string, string> = {},
): Promise<ApiResult<T>> {
  const query = new URLSearchParams({ ...params, patch: release.patch });
  return request<T>(`${path}?${query}`, {
    next: { revalidate: DATA_TTL_SECONDS },
    // La API ignora la cabecera. Sirve para que Next no reutilice datos de otra publicación.
    headers: { "X-SRL-Release": release.releaseId },
  });
}

const segmentParams = ({ role, tier, platform }: Segment) => ({ role, tier, platform });

export const listChampions = cache((release: PatchRelease) =>
  published<ChampionList>(release, "/v1/champions"),
);

export const getChampion = cache((release: PatchRelease, id: number) =>
  published<ChampionDetail>(release, `/v1/champions/${id}`),
);

export function getCurve(release: PatchRelease, id: number, segment: Segment, metric: Metric) {
  return published<Curve>(release, `/v1/champions/${id}/curves`, {
    metric,
    ...segmentParams(segment),
  });
}

export function getSpikes(release: PatchRelease, id: number, segment: Segment) {
  return published<SpikeList>(release, `/v1/champions/${id}/spikes`, segmentParams(segment));
}
