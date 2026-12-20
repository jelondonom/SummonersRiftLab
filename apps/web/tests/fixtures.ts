// Respuestas de API de prueba, tipadas con el contrato generado. Cifras inventadas.
import type { components } from "../src/lib/api/schema";

type S = components["schemas"];

export const PATCH = "16.24";

const segment = (role: S["Role"], tier: S["TierBand"] = "all"): S["Segment"] => ({
  patch: PATCH,
  role,
  tier,
  platform: "all",
});

const champion = (champion_id: number, letter: string, role: S["Role"]): S["Champion"] => ({
  champion_id,
  key: `Prueba${letter}`,
  name: `Campeón de prueba ${letter}`,
  roles: [role],
});

const info = (role: S["Role"], games: number, tier?: S["TierBand"]): S["SegmentInfo"] => ({
  segment: segment(role, tier),
  sample: { games, players: games - 10 },
});

// A y B comparten el grupo superior. C es de jungla. Las curvas de D fallan a propósito.
export const DETAILS: S["ChampionDetail"][] = [
  {
    patch: PATCH,
    champion: champion(1, "A", "TOP"),
    segments: [info("TOP", 150, "emerald"), info("TOP", 400)],
  },
  { patch: PATCH, champion: champion(2, "B", "TOP"), segments: [info("TOP", 300)] },
  { patch: PATCH, champion: champion(3, "C", "JUNGLE"), segments: [info("JUNGLE", 200)] },
  { patch: PATCH, champion: champion(4, "D", "MIDDLE"), segments: [info("MIDDLE", 120)] },
];

export const CHAMPIONS: S["ChampionList"] = {
  patch: PATCH,
  champions: DETAILS.map((detail) => detail.champion),
};

const PER_MINUTE: Record<S["Metric"], number> = { gold: 400, cs: 7, xp: 500, damage: 600 };

export function points(metric: S["Metric"], factor = 1, lastMinute = 30): S["CurvePoint"][] {
  return Array.from({ length: lastMinute + 1 }, (_, minute) => {
    const median = Math.round(PER_MINUTE[metric] * minute * factor);
    return {
      minute,
      games: 400 - minute * 5,
      p10: median * 0.8,
      p25: median * 0.9,
      p50: median,
      p75: median * 1.1,
      p90: median * 1.2,
    };
  });
}

export const curve = (id: number, metric: S["Metric"], of: S["Segment"]): S["Curve"] => ({
  champion_id: id,
  segment: of,
  metric,
  sample: { games: 400, players: 390 },
  points: points(metric, id === 1 ? 1 : 1.2),
  baseline: points(metric, 0.9, 32),
});

export const SPIKES: S["Spike"][] = [
  {
    kind: "level",
    ref_id: 6,
    label: "Nivel 6",
    median_minute: 5.5,
    delta: 0.032,
    ci_low: -0.01,
    ci_high: 0.074,
    sample: { games: 320, players: 300 },
  },
  {
    kind: "item",
    ref_id: 9001,
    label: "Ítem de prueba",
    median_minute: 12,
    delta: -0.021,
    ci_low: -0.05,
    ci_high: 0.008,
    sample: { games: 210, players: 200 },
  },
];

export function meta(releaseId: string): S["Meta"] {
  return {
    latest_patch: PATCH,
    releases: [
      { patch: PATCH, release_id: releaseId, generated_at: "2026-12-20T00:00:00Z", games: 1234 },
    ],
    min_games: 100,
    min_players: 30,
  };
}
