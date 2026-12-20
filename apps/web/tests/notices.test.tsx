import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DataNotice } from "@/components/data-notice";
import { SiteFooter } from "@/components/site-footer";
import { getCurrentRelease } from "@/lib/api/client";

vi.mock("next/server", () => ({ connection: async () => {} }));
vi.mock("@/lib/api/client", () => ({ getCurrentRelease: vi.fn() }));

const squash = (text: string) => text.replace(/\s+/g, " ").trim();
const release = (synthetic: boolean) => ({
  ok: true as const,
  data: { patch: "16.24", releaseId: "1624-x", games: 1, synthetic },
});

describe("avisos", () => {
  it("el footer repite el aviso legal del README raíz", () => {
    const readme = readFileSync(resolve(process.cwd(), "../../README.md"), "utf8");
    const legal = squash(readme.split("## Aviso legal")[1]?.split("\n## ")[0] ?? "");
    const { container } = render(<SiteFooter />);
    expect(legal).not.toBe("");
    expect(squash(container.querySelector("[lang=en]")?.textContent ?? "")).toBe(legal);
  });

  it("los datos sintéticos se anuncian como falsos", async () => {
    vi.mocked(getCurrentRelease).mockResolvedValue(release(true));
    const { container } = render(await DataNotice());
    expect(container.textContent).toContain("Datos sintéticos, falsos.");
  });

  it("los datos reales no llevan aviso", async () => {
    vi.mocked(getCurrentRelease).mockResolvedValue(release(false));
    expect(await DataNotice()).toBeNull();
  });
});
