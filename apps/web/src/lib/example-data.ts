// DATOS FALSOS Y TEMPORALES. Ningún número sale de una partida.
// Estos tipos NO son el contrato de la API: se reemplazan por los generados desde OpenAPI.

export const ROLES = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"] as const;
export type Role = (typeof ROLES)[number];

export const ROLE_LABELS: Record<Role, string> = {
  TOP: "Superior",
  JUNGLE: "Jungla",
  MIDDLE: "Central",
  BOTTOM: "Inferior",
  UTILITY: "Soporte",
};

export const METRICS = [
  { id: "gold", label: "Oro total", unit: "Oro" },
  { id: "cs", label: "Farm (CS)", unit: "CS" },
  { id: "xp", label: "Experiencia", unit: "XP" },
  { id: "damage", label: "Daño a campeones", unit: "Daño" },
] as const;
export type MetricId = (typeof METRICS)[number]["id"];

export const MINUTES = [0, 5, 10, 15, 20, 25, 30] as const;

export interface ExampleChampion {
  id: string;
  name: string;
  role: Role;
  /** Un valor acumulado por cada entrada de MINUTES. */
  curves: Record<MetricId, number[]>;
}

/** Curva inventada: arranque + ritmo por minuto + aceleración. */
function fakeCurve(start: number, perMinute: number, acceleration: number): number[] {
  return MINUTES.map((m) => Math.round(start + perMinute * m + acceleration * m * m));
}

export const EXAMPLE_CHAMPIONS: ExampleChampion[] = [
  {
    id: "ejemplo-a",
    name: "Campeón Ejemplo A",
    role: "TOP",
    curves: {
      gold: fakeCurve(500, 300, 4),
      cs: fakeCurve(0, 5.5, 0.05),
      xp: fakeCurve(0, 350, 6),
      damage: fakeCurve(0, 250, 14),
    },
  },
  {
    id: "ejemplo-b",
    name: "Campeón Ejemplo B",
    role: "JUNGLE",
    curves: {
      gold: fakeCurve(500, 340, 1),
      cs: fakeCurve(0, 5, 0.02),
      xp: fakeCurve(0, 380, 3),
      damage: fakeCurve(0, 320, 7),
    },
  },
  {
    id: "ejemplo-c",
    name: "Campeón Ejemplo C",
    role: "MIDDLE",
    curves: {
      gold: fakeCurve(500, 280, 6),
      cs: fakeCurve(0, 6, 0.07),
      xp: fakeCurve(0, 360, 5),
      damage: fakeCurve(0, 200, 22),
    },
  },
  {
    id: "ejemplo-d",
    name: "Campeón Ejemplo D",
    role: "BOTTOM",
    curves: {
      gold: fakeCurve(500, 310, 5),
      cs: fakeCurve(0, 6.5, 0.06),
      xp: fakeCurve(0, 300, 4),
      damage: fakeCurve(0, 220, 20),
    },
  },
  {
    id: "ejemplo-e",
    name: "Campeón Ejemplo E",
    role: "UTILITY",
    curves: {
      gold: fakeCurve(500, 220, 1),
      cs: fakeCurve(0, 1, 0.01),
      xp: fakeCurve(0, 260, 4),
      damage: fakeCurve(0, 150, 5),
    },
  },
];

export function findChampion(id: string): ExampleChampion | undefined {
  return EXAMPLE_CHAMPIONS.find((champion) => champion.id === id);
}
