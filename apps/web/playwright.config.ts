import { defineConfig, devices } from "@playwright/test";

const PORT = 3123;
const baseURL = `http://127.0.0.1:${PORT}`;

// En local se usa el Edge ya instalado: no hay que descargar navegadores.
// En CI se usa el Chromium de Playwright (`playwright install chromium`).
// PW_CHANNEL permite elegir otro (por ejemplo, chrome).
const channel = process.env.PW_CHANNEL ?? (process.env.CI ? undefined : "msedge");

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  use: { baseURL, trace: "retain-on-failure" },
  projects: [{ name: "desktop", use: { ...devices["Desktop Chrome"], channel } }],
  // Prueba el build de producción, no el servidor de desarrollo.
  webServer: {
    command: `pnpm build && pnpm exec next start -p ${PORT} -H 127.0.0.1`,
    url: baseURL,
    reuseExistingServer: false,
    timeout: 180_000,
  },
});
