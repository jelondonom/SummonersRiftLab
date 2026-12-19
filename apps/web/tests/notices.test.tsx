import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ExampleDataNotice } from "@/components/example-data-notice";
import { SiteFooter } from "@/components/site-footer";

const squash = (text: string) => text.replace(/\s+/g, " ").trim();

describe("avisos", () => {
  it("el footer repite el aviso legal del README raíz", () => {
    const readme = readFileSync(resolve(process.cwd(), "../../README.md"), "utf8");
    const legal = squash(readme.split("## Aviso legal")[1]?.split("\n## ")[0] ?? "");
    const { container } = render(<SiteFooter />);
    expect(legal).not.toBe("");
    expect(squash(container.querySelector("[lang=en]")?.textContent ?? "")).toBe(legal);
  });

  it("los datos se anuncian como falsos", () => {
    const { container } = render(<ExampleDataNotice />);
    expect(container.textContent).toContain("Datos de ejemplo, falsos.");
  });
});
