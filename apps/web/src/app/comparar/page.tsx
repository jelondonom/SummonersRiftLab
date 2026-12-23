import type { Metadata } from "next";
import Form from "next/form";
import type { ReactNode } from "react";
import { ApiErrorPanel } from "@/components/api-error-panel";
import { ChampionImage } from "@/components/champion-image";
import { CurveGrid, type MetricData } from "@/components/curve-grid";
import { DataNotice } from "@/components/data-notice";
import { PatchSelect } from "@/components/patch-select";
import { SegmentSelect } from "@/components/segment-select";
import {
  getChampion,
  getCurve,
  getReleases,
  listChampions,
  type PatchRelease,
} from "@/lib/api/client";
import type { Champion, Metric, Segment } from "@/lib/api/types";
import { championImages } from "@/lib/ddragon";
import { METRICS, segmentLabel } from "@/lib/labels";
import { pickRelease } from "@/lib/releases";
import { commonSegments, pickSegment, segmentKey } from "@/lib/segments";
import { compareTable } from "@/lib/tables";

export const metadata: Metadata = { title: "Comparar" };

const STYLES = [
  { color: "var(--series-1)", mark: "A" },
  { color: "var(--series-2)", mark: "B", dash: "6 4" },
];

function ChampionSelect({
  name,
  label,
  value,
  champions,
}: {
  name: string;
  label: string;
  value: string;
  champions: Champion[];
}) {
  return (
    <label className="flex min-w-0 flex-col gap-1 text-sm">
      {label}
      <select
        key={value}
        name={name}
        defaultValue={value}
        required
        className="max-w-full rounded border border-line bg-surface px-3 py-2"
      >
        <option value="">Elige un campeón</option>
        {champions.map((champion) => (
          <option key={champion.champion_id} value={champion.champion_id}>
            {champion.name}
          </option>
        ))}
      </select>
    </label>
  );
}

async function curveData(release: PatchRelease, champions: Champion[], segment: Segment) {
  const entries = await Promise.all(
    METRICS.map(async (metric): Promise<[Metric, MetricData]> => {
      const series = [];
      for (const [i, champion] of champions.entries()) {
        const curve = await getCurve(release, champion.champion_id, segment, metric.id);
        if (!curve.ok) return [metric.id, { failure: curve }];
        series.push({ name: champion.name, points: curve.data.points, ...STYLES[i]! });
      }
      return [metric.id, { series, table: compareTable(series) }];
    }),
  );
  return Object.fromEntries(entries) as Record<Metric, MetricData>;
}

interface Comparison {
  segmentSelect?: ReactNode;
  result: ReactNode;
}

async function comparison(
  release: PatchRelease,
  champions: [Champion, Champion],
  requested: string | undefined,
): Promise<Comparison> {
  const [first, second] = champions;
  const one = await getChampion(release, first.champion_id);
  if (!one.ok) return { result: <ApiErrorPanel failure={one} /> };
  const two = await getChampion(release, second.champion_id);
  if (!two.ok) return { result: <ApiErrorPanel failure={two} /> };

  const segments = commonSegments(one.data.segments, two.data.segments);
  const { selected, fallback } = pickSegment(segments, requested);
  if (!selected) {
    return { result: <p>Estos campeones no comparten ningún grupo con muestra suficiente.</p> };
  }
  const [data, images] = await Promise.all([
    curveData(release, champions, selected.segment),
    championImages(release.patch),
  ]);

  return {
    segmentSelect: <SegmentSelect segments={segments} value={segmentKey(selected.segment)} />,
    result: (
      <>
        <p className="mb-4 text-muted">
          Parche {release.patch} · {segmentLabel(selected.segment)}. Medianas de valores acumulados
          por minuto.
        </p>
        {images.size > 0 && (
          <ul aria-label="Campeones comparados" className="mb-4 flex flex-wrap gap-6">
            {champions.map((champion, i) => (
              <li key={champion.champion_id} className="flex items-center gap-2 font-semibold">
                <ChampionImage src={images.get(champion.key)} size={48} eager />
                {STYLES[i]!.mark}: {champion.name}
              </li>
            ))}
          </ul>
        )}
        {fallback && (
          <p role="status" className="mb-4">
            El grupo pedido no está publicado para los dos. Se muestra otro.
          </p>
        )}
        <CurveGrid data={data} />
      </>
    ),
  };
}

export default async function ComparePage({ searchParams }: PageProps<"/comparar">) {
  const { a, b, segmento, parche } = await searchParams;
  const title = <h1 className="mb-6 text-2xl font-semibold">Comparar campeones</h1>;

  const releases = await getReleases();
  if (!releases.ok) {
    return (
      <>
        {title}
        <ApiErrorPanel failure={releases} />
      </>
    );
  }
  const { release, fallback } = pickRelease(releases.data, parche);
  const list = await listChampions(release);
  if (!list.ok) {
    return (
      <>
        {title}
        <ApiErrorPanel failure={list} />
      </>
    );
  }

  const champions = [...list.data.champions].sort((x, y) =>
    x.name.localeCompare(y.name, "es", { numeric: true }),
  );
  const first = champions.find((c) => String(c.champion_id) === a);
  const second = champions.find((c) => String(c.champion_id) === b);

  let shown: Comparison;
  if ((a && !first) || (b && !second)) {
    shown = {
      result: <p>Uno de los campeones no tiene datos en el parche {release.patch}.</p>,
    };
  } else if (!first || !second) {
    shown = { result: <p>Elige dos campeones para ver sus curvas.</p> };
  } else if (first === second) {
    shown = { result: <p>Elige dos campeones distintos.</p> };
  } else {
    shown = await comparison(
      release,
      [first, second],
      typeof segmento === "string" ? segmento : undefined,
    );
  }

  return (
    <>
      <DataNotice release={release} fallback={fallback} />
      {title}
      <Form action="/comparar" className="mb-8 flex flex-wrap items-end gap-3">
        <PatchSelect releases={releases.data} value={release.patch} />
        <ChampionSelect
          name="a"
          label="Campeón A"
          value={first ? String(first.champion_id) : ""}
          champions={champions}
        />
        <ChampionSelect
          name="b"
          label="Campeón B"
          value={second ? String(second.champion_id) : ""}
          champions={champions}
        />
        {shown.segmentSelect}
        <button type="submit" className="rounded border border-line px-4 py-2">
          Comparar
        </button>
      </Form>
      {shown.result}
    </>
  );
}
