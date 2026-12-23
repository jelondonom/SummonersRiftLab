import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ChampionImage } from "@/components/champion-image";
import { PatchSelect } from "@/components/patch-select";
import { championImages, newestVersion } from "@/lib/ddragon";
import { patchParams, pickRelease, withQuery } from "@/lib/releases";
import { DDRAGON_CHAMPIONS, DDRAGON_VERSIONS } from "./fixtures";

const release = (patch: string, latest = false) => ({
  patch,
  releaseId: patch,
  games: 1,
  synthetic: false,
  latest,
});
const releases = [release("16.24", true), release("16.23")];

afterEach(() => vi.unstubAllGlobals());

describe("parche elegido", () => {
  it("sin pedir nada usa el último", () => {
    expect(pickRelease(releases, undefined)).toMatchObject({
      release: { patch: "16.24" },
      chosen: false,
      fallback: false,
    });
  });

  it("respeta un parche publicado y lo conserva en los enlaces", () => {
    const picked = pickRelease(releases, "16.23");
    expect(picked).toMatchObject({ chosen: true, fallback: false });
    expect(withQuery("/campeones/1", patchParams(picked.release))).toBe(
      "/campeones/1?parche=16.23",
    );
    expect(withQuery("/campeones/1", patchParams(releases[0]!))).toBe("/campeones/1");
  });

  it("un valor no publicado, o repetido, cae al último y lo avisa", () => {
    for (const bad of ["9.9", "16.23&x=1", ["16.23", "16.24"]]) {
      expect(pickRelease(releases, bad)).toMatchObject({
        release: { patch: "16.24" },
        fallback: true,
      });
    }
  });

  it("el selector marca cuál es el último", () => {
    render(<PatchSelect releases={releases} value="16.23" />);
    expect(screen.getByRole("option", { name: "16.24 (último)" })).toBeTruthy();
    expect((screen.getByLabelText("Parche") as HTMLSelectElement).value).toBe("16.23");
  });
});

describe("Data Dragon", () => {
  const json = (body: unknown) => new Response(JSON.stringify(body));
  const stub = (...bodies: unknown[]) =>
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => json(bodies.shift())),
    );

  it("elige la versión más alta del parche, sin confundir 16.2 con 16.24", () => {
    expect(newestVersion(["16.24.2", "16.24.10", "16.2.1", "lolpatch_7.1"], "16.24")).toBe(
      "16.24.10",
    );
    expect(newestVersion(["16.24.1"], "16.2")).toBeUndefined();
    expect(newestVersion({}, "16.24")).toBeUndefined();
  });

  it("enlaza el retrato por el key del campeón", async () => {
    stub(DDRAGON_VERSIONS, DDRAGON_CHAMPIONS);
    const images = await championImages("16.24");
    expect(images.get("PruebaA")).toBe(
      "https://ddragon.leagueoflegends.com/cdn/16.24.1/img/champion/PruebaA.png",
    );
    expect(images.get("Sintetico1")).toBeUndefined();
  });

  it("descarta nombres de archivo raros", async () => {
    stub(DDRAGON_VERSIONS, { data: { X: { image: { full: "../../x.png" } } } });
    expect((await championImages("16.23")).size).toBe(0);
  });

  it("si falla o no tiene el parche, no hay imágenes pero tampoco error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("", { status: 503 })),
    );
    expect((await championImages("16.22")).size).toBe(0);
    stub(DDRAGON_VERSIONS);
    expect((await championImages("14.1")).size).toBe(0);
  });

  it("la imagen es decorativa y no se pinta sin URL", () => {
    const { container, rerender } = render(<ChampionImage src={undefined} size={48} />);
    expect(container.querySelector("img")).toBeNull();
    rerender(<ChampionImage src="https://example.test/a.png" size={48} />);
    const image = container.querySelector("img")!;
    expect(image.getAttribute("alt")).toBe("");
    expect(image.getAttribute("width")).toBe("48");
  });
});
