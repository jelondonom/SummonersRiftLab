// La web solo ofrece los grupos que la ficha declara con muestra suficiente (ADR 0004).
import type { Segment, SegmentInfo } from "@/lib/api/types";

export const segmentKey = ({ role, tier, platform }: Segment) => `${role}.${tier}.${platform}`;

/** De más a menos partidas: el primero es el grupo por defecto. */
export function sortSegments(segments: SegmentInfo[]): SegmentInfo[] {
  return [...segments].sort(
    (a, b) =>
      b.sample.games - a.sample.games ||
      segmentKey(a.segment).localeCompare(segmentKey(b.segment)),
  );
}

export function pickSegment(segments: SegmentInfo[], requested: string | undefined) {
  const sorted = sortSegments(segments);
  const match = sorted.find((info) => segmentKey(info.segment) === requested);
  return { selected: match ?? sorted[0], fallback: requested !== undefined && !match };
}

/** Grupos que publican los dos campeones. */
export function commonSegments(a: SegmentInfo[], b: SegmentInfo[]): SegmentInfo[] {
  const other = new Set(b.map((info) => segmentKey(info.segment)));
  return sortSegments(a.filter((info) => other.has(segmentKey(info.segment))));
}
