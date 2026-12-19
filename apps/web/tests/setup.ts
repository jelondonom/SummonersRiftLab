import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom no tiene ResizeObserver: Recharts dibuja con su tamaño inicial. No hace falta simularlo.
afterEach(cleanup);
