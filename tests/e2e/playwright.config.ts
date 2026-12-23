// E2E de la web contra la API real. Se lanza con `tests/e2e/run.py`, que levanta la API y
// define SRL_E2E_*. Usa el Playwright de apps/web.
import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

const PORT = 3125;
const baseURL = `http://127.0.0.1:${PORT}`;
const web = path.join(__dirname, "../../apps/web");

export default defineConfig({
  testDir: ".",
  testMatch: "*.spec.ts",
  outputDir: path.join(web, "test-results/real"),
  forbidOnly: !!process.env.CI,
  // De uno en uno: la API limita por IP y toda la web sale de la misma.
  workers: 1,
  timeout: 180_000,
  // Con el límite de la API, la web espera y reintenta: una ficha puede tardar unos segundos.
  expect: { timeout: 15_000 },
  // En CI los fallos salen como anotaciones, visibles sin descargar el log.
  reporter: process.env.CI ? [["list"], ["github"]] : "list",
  use: { baseURL, trace: "retain-on-failure" },
  projects: [
    {
      name: "real",
      use: {
        ...devices["Desktop Chrome"],
        channel: process.env.PW_CHANNEL ?? (process.env.CI ? undefined : "msedge"),
      },
    },
  ],
  webServer: {
    command: `pnpm build && pnpm exec next start -p ${PORT} -H 127.0.0.1`,
    cwd: web,
    url: baseURL,
    env: {
      SRL_API_URL: process.env.SRL_E2E_API_URL!,
      // Retratos (W4-04): la API local responde 404 y la web sale sin imágenes. Sin ir al CDN.
      SRL_DDRAGON_URL: process.env.SRL_E2E_API_URL!,
    },
    reuseExistingServer: false,
    timeout: 180_000,
  },
});
