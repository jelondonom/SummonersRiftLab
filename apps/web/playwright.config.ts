import { defineConfig, devices } from "@playwright/test";

const PORT = 3123;
const API_PORT = 3124;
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
  // Prueba el build de producción contra una API simulada (e2e/mock-api.mts).
  webServer: [
    {
      command: "node e2e/mock-api.mts",
      url: `http://127.0.0.1:${API_PORT}/v1/meta`,
      reuseExistingServer: false,
    },
    {
      command: `pnpm build && pnpm exec next start -p ${PORT} -H 127.0.0.1`,
      url: baseURL,
      env: {
        SRL_API_URL: `http://127.0.0.1:${API_PORT}`,
        SRL_DDRAGON_URL: `http://127.0.0.1:${API_PORT}`,
      },
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
});
