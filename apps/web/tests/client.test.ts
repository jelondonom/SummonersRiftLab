// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";
import { getCurve, getReleases, listChampions } from "@/lib/api/client";
import { CHAMPIONS, DETAILS, meta } from "./fixtures";

const RELEASE = { patch: "16.24", releaseId: "1624-abc-synthetic", games: 1, synthetic: true, latest: true };

const json = (body: unknown, status = 200, headers?: Record<string, string>) =>
  new Response(JSON.stringify(body), { status, headers });

function stubFetch(...responses: (Response | Error)[]) {
  const fetch = vi.fn<(url: URL, init: RequestInit) => Promise<Response>>(async () => {
    const next = responses.shift();
    if (!next || next instanceof Error) throw next ?? new Error("sin respuesta");
    return next;
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

describe("cliente de la API", () => {
  it("lee /v1/meta y marca la publicación sintética por el release_id", async () => {
    const fetch = stubFetch(json(meta("1624-20261220t1-synthetic")));
    expect(await getReleases()).toMatchObject({
      ok: true,
      data: [
        { patch: "16.24", synthetic: true, latest: true },
        { patch: "16.23", synthetic: false, latest: false },
      ],
    });
    expect(String(fetch.mock.calls[0]?.[0])).toBe("http://127.0.0.1:8000/v1/meta");
  });

  it("sin el último parche entre las publicaciones no hay datos", async () => {
    stubFetch(json({ ...meta("1624-x"), latest_patch: "16.25" }));
    expect(await getReleases()).toEqual({ ok: false, code: "not_ready" });
  });

  it("pide con patch explícito y la publicación en la clave de caché", async () => {
    const fetch = stubFetch(json(CHAMPIONS));
    await listChampions(RELEASE);
    const [url, init] = fetch.mock.calls[0]!;
    expect(String(url)).toBe("http://127.0.0.1:8000/v1/champions?patch=16.24");
    expect(init.headers).toEqual({ "X-SRL-Release": RELEASE.releaseId });
    expect(init.cache).toBe("force-cache");
  });

  it("manda el grupo y la métrica de la curva", async () => {
    const fetch = stubFetch(json({}));
    await getCurve(RELEASE, 1, DETAILS[0]!.segments[0]!.segment, "cs");
    expect(String(fetch.mock.calls[0]?.[0])).toBe(
      "http://127.0.0.1:8000/v1/champions/1/curves?metric=cs&role=TOP&tier=emerald&platform=all&patch=16.24",
    );
  });

  it("reintenta un 429 corto", async () => {
    const fetch = stubFetch(json({}, 429, { "retry-after": "0" }), json(CHAMPIONS));
    expect(await listChampions(RELEASE)).toMatchObject({ ok: true });
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it("no espera un 429 largo y devuelve el código y la referencia", async () => {
    const body = { code: "rate_limited", message: "x", request_id: "r-9" };
    const fetch = stubFetch(json(body, 429, { "retry-after": "30" }));
    expect(await listChampions(RELEASE)).toEqual({
      ok: false,
      code: "rate_limited",
      requestId: "r-9",
    });
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("un error que no es ApiError cuenta como fallo interno", async () => {
    stubFetch(new Response("<html>", { status: 502 }));
    expect(await listChampions(RELEASE)).toEqual({ ok: false, code: "internal" });
  });

  it("si no hay conexión lo dice", async () => {
    stubFetch(new TypeError("fetch failed"));
    expect(await listChampions(RELEASE)).toEqual({ ok: false, code: "unreachable" });
  });
});
