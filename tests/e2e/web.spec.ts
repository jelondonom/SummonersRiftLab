// Recorre la web contra la API real. Lo esperado sale de los archivos que escribió `publish`:
// lo que se ve en pantalla tiene que ser lo publicado.
import { readFileSync } from "node:fs";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test as base } from "@playwright/test";

type Segment = { patch: string; role: string; tier: string; platform: string };
type Info = { segment: Segment; sample: { games: number; players: number } };
type Champion = { champion_id: number; name: string; roles: string[] };
type Detail = { champion: Champion; segments: Info[] };
type Point = Record<"minute" | "games" | "p10" | "p25" | "p50" | "p75" | "p90", number>;
type Curve = { champion_id: number; segment: Segment; metric: string; points: Point[]; baseline: Point[] };
type Spike = { label: string; median_minute: number; delta: number; ci_low: number; ci_high: number; sample: { games: number } };
type Spikes = { champion_id: number; segment: Segment; spikes: Spike[] };

function published<T>(name: string): T[] {
  const file = path.join(process.env.SRL_E2E_PUBLISHED!, name);
  return readFileSync(file, "utf-8").split("\n").filter(Boolean).map((line) => JSON.parse(line) as T);
}

const DETAILS = published<Detail>("champions.jsonl");
const CURVES = published<Curve>("curves.jsonl");
const SPIKES = published<Spikes>("spikes.jsonl");
const [RELEASE] = published<{ patch: string; games: number }>("release.json");

const number = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 });
const points = new Intl.NumberFormat("es-CO", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});
const n = (value: number) => number.format(value);
const pp = (value: number) => points.format(value * 100);

const ROLES = { TOP: "Superior", JUNGLE: "Jungla", MIDDLE: "Central", BOTTOM: "Inferior", UTILITY: "Soporte" };
const METRICS = { gold: "Oro total", cs: "Farm (CS)", xp: "Experiencia", damage: "Daño a campeones" };

const key = (s: Segment) => `${s.role}.${s.tier}.${s.platform}`;
/** El grupo que la web muestra por defecto: el de más partidas. */
const byGames = (segments: Info[]) =>
  [...segments].sort((a, b) => b.sample.games - a.sample.games || key(a.segment).localeCompare(key(b.segment)));
const curveOf = (id: number, segment: Segment, metric: string) =>
  CURVES.find((c) => c.champion_id === id && c.metric === metric && key(c.segment) === key(segment))!;
const spikesOf = (id: number, segment: Segment) =>
  SPIKES.find((s) => s.champion_id === id && key(s.segment) === key(segment))!.spikes;

// Ningún test debe dejar errores en el navegador.
const test = base.extend<{ browserErrors: string[] }>({
  browserErrors: [
    async ({ page }, use) => {
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("console", (message) => {
        // El 404 de una página que no existe también sale en consola: es lo esperado.
        if (message.type() === "error" && !message.text().includes("404")) errors.push(message.text());
      });
      await use(errors);
      expect(errors).toEqual([]);
    },
    { auto: true },
  ],
});

const rows = (page: Page, name: string) =>
  page
    .getByRole("table", { name })
    .locator("tbody tr")
    .evaluateAll((list) => list.map((row) => [...row.children].map((cell) => cell.textContent)));

async function expectChampionPage(page: Page, champion: Champion, info: Info) {
  const main = page.getByRole("main");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(champion.name);
  await expect(main).toContainText(`${n(info.sample.games)} partidas de ${n(info.sample.players)} jugadores`);
  await expect(main.getByRole("alert")).toHaveCount(0); // ni 429 ni ningún otro error
  await expect(page.locator(".recharts-line-curve")).toHaveCount(8); // campeón y rol, 4 métricas
  const spikes = spikesOf(champion.champion_id, info.segment);
  if (spikes.length === 0) {
    await expect(main).toContainText("Ningún momento llega a la muestra mínima");
    return;
  }
  expect(await rows(page, "Victorias sobre lo esperado por momento")).toEqual(
    spikes.map((s) => [
      s.label,
      n(s.median_minute),
      `${pp(s.delta)} pp`,
      `de ${pp(s.ci_low)} a ${pp(s.ci_high)} pp`,
      n(s.sample.games),
    ]),
  );
}

test("la lista muestra lo publicado y filtra por cada rol", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText(`Parche ${RELEASE!.patch} · ${n(RELEASE!.games)} partidas`)).toBeVisible();
  await expect(page.getByText("Datos sintéticos, falsos.")).toBeVisible();
  const cards = page.getByRole("main").getByRole("listitem");
  const names = DETAILS.map((d) => d.champion.name).sort((a, b) => a.localeCompare(b, "es", { numeric: true }));
  await expect(cards.locator("span.font-semibold")).toHaveText(names);

  for (const [role, label] of Object.entries(ROLES)) {
    await page.getByLabel("Rol").selectOption({ label });
    await page.getByRole("button", { name: "Filtrar" }).click();
    await expect(page).toHaveURL(new RegExp(`[?&]rol=${role}$`)); // puede ir tras ?parche=
    await expect(cards).toHaveCount(DETAILS.filter((d) => d.champion.roles.includes(role)).length);
  }
});

test("todas las fichas cargan desde la lista, con el límite de la API puesto", async ({ page }) => {
  await page.goto("/");
  for (const { champion, segments } of DETAILS) {
    const name = page.getByText(champion.name, { exact: true }); // "… 1" no es "… 10"
    await page.getByRole("main").getByRole("link").filter({ has: name }).click();
    await expectChampionPage(page, champion, byGames(segments)[0]!);
    await page.getByRole("navigation", { name: "Principal" }).getByRole("link", { name: "Campeones" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Campeones");
  }
});

test("cada grupo de una ficha muestra sus cifras, y las tablas son las publicadas", async ({ page }) => {
  const { champion, segments } = DETAILS[0]!;
  const id = champion.champion_id;
  await page.goto(`/campeones/${id}`);
  await expect(page.getByLabel("Grupo").locator("option")).toHaveCount(segments.length);

  for (const info of byGames(segments)) {
    await page.goto(`/campeones/${id}?segmento=${key(info.segment)}`);
    await expectChampionPage(page, champion, info);
    for (const [metric, label] of Object.entries(METRICS)) {
      const curve = curveOf(id, info.segment, metric);
      const role = new Map(curve.baseline.map((p) => [p.minute, p]));
      const own = new Map(curve.points.map((p) => [p.minute, p]));
      const minutes = [...new Set([...own.keys(), ...role.keys()])].sort((a, b) => a - b);
      await page.getByText(`Ver tabla: ${label}`).click();
      expect(await rows(page, `${label} por minuto`)).toEqual(
        minutes.map((minute) => {
          const p = own.get(minute);
          const values = p ? [p.games, p.p10, p.p25, p.p50, p.p75, p.p90].map(n) : Array(6).fill("—");
          const median = role.get(minute);
          return [String(minute), ...values, median ? n(median.p50) : "—"];
        }),
      );
    }
  }
});

test("el comparador enfrenta las curvas publicadas de los dos", async ({ page }) => {
  const [first, second] = DETAILS.filter((d) => d.champion.roles.includes("TOP"));
  const shared = new Set(second!.segments.map((i) => key(i.segment)));
  const info = byGames(first!.segments.filter((i) => shared.has(key(i.segment))))[0]!;

  await page.goto("/comparar");
  await page.getByLabel("Campeón A").selectOption({ label: first!.champion.name });
  await page.getByLabel("Campeón B").selectOption({ label: second!.champion.name });
  await page.getByRole("button", { name: "Comparar" }).click();

  await expect(page.getByLabel("Grupo")).toHaveValue(key(info.segment));
  await expect(page.getByRole("list", { name: "Leyenda" })).toContainText(`B: ${second!.champion.name}`);
  await expect(page.locator(".recharts-line-curve")).toHaveCount(8);
  await page.getByText(`Ver tabla: ${METRICS.gold}`).click();
  const [a, b] = [first!, second!].map(
    (d) => new Map(curveOf(d.champion.champion_id, info.segment, "gold").points.map((p) => [p.minute, p])),
  );
  const minutes = [...new Set([...a!.keys(), ...b!.keys()])].sort((x, y) => x - y);
  expect(await rows(page, `${METRICS.gold} por minuto`)).toEqual(
    minutes.map((minute) => [
      String(minute),
      ...[a!, b!].flatMap((curve) => {
        const p = curve.get(minute);
        return p ? [n(p.p50), `${n(p.p25)}–${n(p.p75)}`, n(p.games)] : ["—", "—", "—"];
      }),
    ]),
  );
});

test("sin grupo común se explica, y un campeón que no existe da 404", async ({ page }) => {
  const of = (role: string) => DETAILS.find((d) => d.champion.roles.join() === role)!.champion.champion_id;
  await page.goto(`/comparar?a=${of("TOP")}&b=${of("UTILITY")}`);
  await expect(page.getByText(/no comparten ningún grupo/)).toBeVisible();

  const response = await page.goto("/campeones/999");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Página no encontrada");
});

test("con datos reales de la API: axe sin violaciones y sin desborde en móvil", async ({ page }) => {
  const [first, second] = DETAILS;
  const paths = ["/", `/campeones/${first!.champion.champion_id}`,
    `/comparar?a=${first!.champion.champion_id}&b=${second!.champion.champion_id}`];
  for (const width of [1280, 375]) {
    await page.setViewportSize({ width, height: 812 });
    for (const target of paths) {
      await page.goto(target);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0); // con datos, no un error
      for (const summary of await page.locator("summary").all()) await summary.click();
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map((v) => `${v.id}: ${v.nodes.map((node) => node.target).join(" ")}`), target).toEqual([]);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
      expect(overflow, target).toBe(false);
    }
  }
});
