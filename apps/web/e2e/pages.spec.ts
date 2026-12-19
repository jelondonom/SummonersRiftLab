import { expect, type Page, test } from "@playwright/test";

/** Gráfica de una métrica; la primera es la de oro. */
const goldChart = (page: Page) => page.getByRole("group", { name: /^Oro total por minuto/ });

test("la lista filtra por rol", async ({ page }) => {
  await page.goto("/");
  const cards = page.getByRole("main").getByRole("listitem");
  await expect(cards).toHaveCount(5);

  await page.getByLabel("Rol").selectOption({ label: "Jungla" });
  await page.getByRole("button", { name: "Filtrar" }).click();

  await expect(page).toHaveURL(/\?rol=JUNGLE$/);
  await expect(cards).toHaveCount(1);
  await expect(cards).toContainText("Campeón Ejemplo B");
});

test("de la lista a la ficha, con tooltip al pasar el ratón", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: /Campeón Ejemplo A/ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Campeón Ejemplo A");
  await expect(page.locator(".recharts-line-curve")).toHaveCount(4);

  await goldChart(page).locator(".recharts-surface").hover();
  await expect(goldChart(page)).toContainText(/Minuto \d+Campeón Ejemplo A:[\d.]+/);
});

test("el tooltip también funciona con teclado", async ({ page }) => {
  await page.goto("/campeones/ejemplo-a");
  const chart = goldChart(page);
  await chart.locator("[tabindex='0']").focus();
  await page.keyboard.press("ArrowRight");
  await expect(chart).toContainText("Minuto 5Campeón Ejemplo A:2.100");
});

test("la tabla desplegable tiene los mismos datos", async ({ page }) => {
  await page.goto("/campeones/ejemplo-a");
  await page.getByText("Ver tabla: Oro total").click();
  await expect(page.getByRole("table", { name: /Oro total/ })).toContainText("2.100");
});

test("el comparador se envía con el formulario y muestra las dos series", async ({ page }) => {
  await page.goto("/comparar");
  await page.getByLabel("Campeón A").selectOption({ label: "Campeón Ejemplo A" });
  await page.getByLabel("Campeón B").selectOption({ label: "Campeón Ejemplo C" });
  await page.getByRole("button", { name: "Comparar" }).click();

  await expect(page).toHaveURL(/a=ejemplo-a&b=ejemplo-c/);
  await expect(page.getByRole("list", { name: "Leyenda" })).toContainText("B: Campeón Ejemplo C");
  await expect(page.locator(".recharts-line-curve")).toHaveCount(8);

  await goldChart(page).locator(".recharts-surface").hover();
  await expect(goldChart(page)).toContainText("Campeón Ejemplo C:");
});

test("el comparador no compara un campeón consigo mismo", async ({ page }) => {
  await page.goto("/comparar?a=ejemplo-a&b=ejemplo-a");
  await expect(page.getByText("Elige dos campeones distintos.")).toBeVisible();
});

test("un campeón que no existe da 404", async ({ page }) => {
  const response = await page.goto("/campeones/no-existe");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Página no encontrada");
});

test("en móvil no hay desborde horizontal", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  for (const path of ["/", "/campeones/ejemplo-a", "/comparar?a=ejemplo-a&b=ejemplo-c"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(overflow, path).toBe(false);
  }
});
