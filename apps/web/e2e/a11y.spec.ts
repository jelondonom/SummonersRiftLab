import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const PAGES = [
  { path: "/", charts: 0 },
  { path: "/campeones/1", charts: 8 },
  { path: "/comparar", charts: 0 },
  { path: "/comparar?a=1&b=2", charts: 8 },
  { path: "/campeones/4", charts: 0 },
  // Sin datos que mostrar, o con datos de una publicación real: no llevan aviso de sintéticos.
  { path: "/campeones/999", charts: 0, synthetic: false },
  { path: "/campeones/3?parche=16.23", charts: 0, synthetic: false },
];

for (const colorScheme of ["light", "dark"] as const) {
  for (const { path, charts, synthetic = true } of PAGES) {
    test(`axe sin violaciones: ${path} (${colorScheme})`, async ({ page }) => {
      await page.emulateMedia({ colorScheme });
      await page.goto(path);
      await expect(page.locator(".recharts-line-curve")).toHaveCount(charts);
      // El aviso legal va en todas las páginas; el de sintéticos, con los datos sintéticos.
      await expect(page.getByText("Datos sintéticos, falsos.")).toHaveCount(synthetic ? 1 : 0);
      await expect(page.getByText(/isn't endorsed by Riot Games/)).toBeVisible();
      // Tablas abiertas para que axe revise también su contenido.
      for (const summary of await page.locator("summary").all()) await summary.click();

      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
    });
  }
}
