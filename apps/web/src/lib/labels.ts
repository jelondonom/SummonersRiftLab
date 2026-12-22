// Textos en español para los valores del contrato. Si la API añade uno, TypeScript avisa aquí.
import type { Metric, PlatformFilter, Role, Segment, TierBand } from "@/lib/api/types";

export const ROLE_LABELS: Record<Role, string> = {
  TOP: "Superior",
  JUNGLE: "Jungla",
  MIDDLE: "Central",
  BOTTOM: "Inferior",
  UTILITY: "Soporte",
};

export const ROLES = Object.keys(ROLE_LABELS) as Role[];

export const TIER_LABELS: Record<TierBand, string> = {
  all: "Todos los elos",
  emerald: "Esmeralda",
  diamond: "Diamante",
  master_plus: "Maestro o superior",
};

export const PLATFORM_LABELS: Record<PlatformFilter, string> = {
  all: "LAN y LAS",
  la1: "LAN",
  la2: "LAS",
};

const METRIC_TEXT: Record<Metric, { label: string; unit: string }> = {
  gold: { label: "Oro total", unit: "Oro" },
  cs: { label: "Farm (CS)", unit: "CS" },
  xp: { label: "Experiencia", unit: "XP" },
  damage: { label: "Daño a campeones", unit: "Daño" },
};

export const METRICS = (Object.keys(METRIC_TEXT) as Metric[]).map((id) => ({
  id,
  ...METRIC_TEXT[id],
}));

export function segmentLabel({ role, tier, platform }: Segment): string {
  return `${ROLE_LABELS[role]} · ${TIER_LABELS[tier]} · ${PLATFORM_LABELS[platform]}`;
}
