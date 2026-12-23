import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DataNotice } from "@/components/data-notice";
import { SiteFooter } from "@/components/site-footer";

const squash = (text: string) => text.replace(/\s+/g, " ").trim();
const release = (synthetic: boolean) => ({
  patch: "16.24",
  releaseId: "1624-x",
  games: 1,
  synthetic,
  latest: true,
});

describe("avisos", () => {
  it("el footer repite el aviso legal del README raíz", () => {
    const readme = readFileSync(resolve(process.cwd(), "../../README.md"), "utf8");
    const legal = squash(readme.split("## Aviso legal")[1]?.split("\n## ")[0] ?? "");
    const { container } = render(<SiteFooter />);
    expect(legal).not.toBe("");
    expect(squash(container.querySelector("[lang=en]")?.textContent ?? "")).toBe(legal);
  });

  it("los datos sintéticos se anuncian como falsos", () => {
    const { container } = render(<DataNotice release={release(true)} fallback={false} />);
    expect(container.textContent).toContain("Datos sintéticos, falsos.");
  });

  it("los datos reales no llevan aviso", () => {
    const { container } = render(<DataNotice release={release(false)} fallback={false} />);
    expect(container.textContent).toBe("");
  });

  it("avisa si el parche pedido no existe", () => {
    const { container } = render(<DataNotice release={release(false)} fallback />);
    expect(container.textContent).toContain("Se muestra el 16.24");
  });
});
