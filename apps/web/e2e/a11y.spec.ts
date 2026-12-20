import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const PAGES = [
  { path: "/", charts: 0 },
  { path: "/campeones/1", charts: 8 },
  { path: "/comparar", charts: 0 },
  { path: "/comparar?a=1&b=2", charts: 8 },
  { path: "/campeones/4", charts: 0 },
  { path: "/campeones/999", charts: 0 },
];

for (const colorScheme of ["light", "dark"] as const) {
  for (const { path, charts } of PAGES) {
    test(`axe sin violaciones: ${path} (${colorScheme})`, async ({ page }) => {
      await page.emulateMedia({ colorScheme });
      await page.goto(path);
      await expect(page.locator(".recharts-line-curve")).toHaveCount(charts);
      // Los avisos legal y de datos sintéticos van en todas las páginas.
      await expect(page.getByText("Datos sintéticos, falsos.")).toBeVisible();
      await expect(page.getByText(/isn't endorsed by Riot Games/)).toBeVisible();
      // Tablas abiertas para que axe revise también su contenido.
      for (const summary of await page.locator("summary").all()) await summary.click();

      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
    });
  }
}
