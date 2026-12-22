// @vitest-environment node
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import openapiTS, { astToString } from "openapi-typescript";
import { describe, expect, it } from "vitest";

describe("tipos de la API", () => {
  it("schema.d.ts coincide con services/api/openapi.json (si no: pnpm gen:api)", async () => {
    const contract = pathToFileURL(resolve(process.cwd(), "../../services/api/openapi.json"));
    const expected = astToString(await openapiTS(contract));
    const actual = readFileSync(resolve(process.cwd(), "src/lib/api/schema.d.ts"), "utf8");
    // El CLI antepone un comentario de cabecera; el resto debe ser idéntico.
    expect(actual.replace(/^\/\*\*[\s\S]*?\*\/\s*/, "")).toBe(expected);
  });
});
