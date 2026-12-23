// Contra la API simulada de mock-api.mts.
import { expect, type Page, test } from "@playwright/test";

/** Gráfica de una métrica; la primera es la de oro. */
const goldChart = (page: Page) => page.getByRole("group", { name: /^Oro total por minuto/ });

test("la lista muestra el parche, marca los datos sintéticos y filtra por rol", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Parche 16.24 · 1.234 partidas")).toBeVisible();
  await expect(page.getByText("Datos sintéticos, falsos.")).toBeVisible();
  const cards = page.getByRole("main").getByRole("listitem");
  await expect(cards).toHaveCount(4);

  await page.getByLabel("Rol").selectOption({ label: "Jungla" });
  await page.getByRole("button", { name: "Filtrar" }).click();

  await expect(page).toHaveURL(/\?parche=16\.24&rol=JUNGLE$/);
  await expect(cards).toHaveCount(1);
  await expect(cards).toContainText("Campeón de prueba C");
});

test("de la lista a la ficha, con banda, rol de referencia y tooltip", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: /Campeón de prueba A/ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Campeón de prueba A");
  await expect(page.getByText(/400 partidas de 390 jugadores/)).toBeVisible();
  await expect(page.locator(".recharts-line-curve")).toHaveCount(8);
  await expect(page.locator(".recharts-area-area")).toHaveCount(4);

  await goldChart(page).locator(".recharts-surface").hover();
  await expect(goldChart(page)).toContainText(/Minuto \d+Campeón de prueba A:[\d.]+/);
});

test("delta se rotula como victorias sobre lo esperado, con su intervalo", async ({ page }) => {
  await page.goto("/campeones/1");
  await expect(
    page.getByRole("columnheader", { name: "Victorias sobre lo esperado" }),
  ).toBeVisible();
  await expect(page.getByRole("row", { name: /Nivel 6/ })).toContainText("de -1,0 a +7,4 pp");
});

test("se cambia de grupo, y uno sin muestra cae al de por defecto", async ({ page }) => {
  await page.goto("/campeones/1");
  await page.getByLabel("Grupo").selectOption({ label: "Superior · Esmeralda · LAN y LAS" });
  await page.getByRole("button", { name: "Ver", exact: true }).click();
  await expect(page.getByText(/150 partidas de 140 jugadores/)).toBeVisible();

  await page.goto("/campeones/1?segmento=TOP.diamond.la1");
  await expect(page.getByRole("status")).toContainText("no tiene muestra suficiente");
});

test("tooltip con teclado y tabla desplegable", async ({ page }) => {
  await page.goto("/campeones/1");
  const chart = goldChart(page);
  await chart.locator("[tabindex='0']").focus();
  await page.keyboard.press("ArrowRight");
  await expect(chart).toContainText("Minuto 1Campeón de prueba A:400");

  await page.getByText("Ver tabla: Oro total").click();
  await expect(page.getByRole("table", { name: /Oro total/ })).toContainText("12.000");
});

test("el comparador se envía con el formulario", async ({ page }) => {
  await page.goto("/comparar");
  await page.getByLabel("Campeón A").selectOption({ label: "Campeón de prueba A" });
  await page.getByLabel("Campeón B").selectOption({ label: "Campeón de prueba B" });
  await page.getByRole("button", { name: "Comparar" }).click();

  await expect(page).toHaveURL(/a=1&b=2/);
  await expect(page.getByRole("list", { name: "Leyenda" })).toContainText("B: Campeón de prueba B");
  await expect(page.getByLabel("Grupo")).toHaveValue("TOP.all.all");
  await expect(page.locator(".recharts-line-curve")).toHaveCount(8);
});

test("el comparador explica cuando no puede comparar", async ({ page }) => {
  await page.goto("/comparar?a=1&b=1");
  await expect(page.getByText("Elige dos campeones distintos.")).toBeVisible();
  await page.goto("/comparar?a=1&b=3");
  await expect(page.getByText(/no comparten ningún grupo/)).toBeVisible();
});

test("un error de la API se explica con su código y referencia", async ({ page }) => {
  await page.goto("/campeones/4");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Campeón de prueba D");
  await expect(page.getByText("La API tuvo un error.")).toHaveCount(4);
  await expect(page.getByText("Referencia: req-prueba-1").first()).toBeVisible();
});

test("un campeón que no existe da 404", async ({ page }) => {
  for (const path of ["/campeones/999", "/campeones/no-existe"]) {
    const response = await page.goto(path);
    expect(response?.status(), path).toBe(404);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Página no encontrada");
  }
});

test("en móvil no hay desborde horizontal", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  for (const path of ["/", "/campeones/1", "/comparar?a=1&b=2"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    for (const summary of await page.locator("summary").all()) await summary.click();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(overflow, path).toBe(false);
  }
});

test("el selector de parche cambia los datos y se conserva al navegar", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Parche").selectOption("16.23");
  await page.getByRole("button", { name: "Filtrar" }).click();
  await expect(page.getByText("Parche 16.23 · 999 partidas")).toBeVisible();
  // Ese parche es una publicación real: sin aviso de datos sintéticos.
  await expect(page.getByRole("note")).toHaveCount(0);

  await page.getByRole("link", { name: /Campeón de prueba A/ }).click();
  await expect(page).toHaveURL(/\/campeones\/1\?parche=16\.23$/);
  await expect(page.getByText(/^Parche 16\.23 · /)).toBeVisible();
  await expect(page.getByRole("link", { name: "Comparar con otro campeón" })).toHaveAttribute(
    "href",
    /parche=16\.23/,
  );
});

test("un campeón sin datos en un parche se puede volver a cambiar", async ({ page }) => {
  await page.goto("/campeones/3?parche=16.23");
  await expect(page.getByText("no tiene datos en el parche 16.23")).toBeVisible();
  await page.getByLabel("Parche").selectOption("16.24");
  await page.getByRole("button", { name: "Ver" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Campeón de prueba C");

  await page.goto("/comparar?parche=16.23&a=1&b=3");
  await expect(page.getByText("Uno de los campeones no tiene datos")).toBeVisible();
});

test("un parche que no existe muestra el último y lo dice", async ({ page }) => {
  await page.goto("/?parche=9.9");
  await expect(page.getByRole("status")).toContainText("Se muestra el 16.24");
});

test("los retratos salen de Data Dragon, y sin retrato no hay imagen rota", async ({ page }) => {
  await page.goto("/");
  const images = page.getByRole("main").locator("img");
  await expect(images).toHaveCount(3);
  await expect(images.first()).toHaveAttribute("src", /\/cdn\/16\.24\.1\/img\/champion\/PruebaA\.png$/);
  for (const image of await images.all()) {
    await expect.poll(() => image.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBe(1);
  }

  await page.goto("/campeones/1?parche=16.23");
  await expect(page.getByRole("main").locator("img")).toHaveAttribute("src", /16\.23\.1/);
  await page.goto("/comparar?a=1&b=2");
  await expect(page.getByRole("list", { name: "Campeones comparados" }).locator("img")).toHaveCount(2);
});
