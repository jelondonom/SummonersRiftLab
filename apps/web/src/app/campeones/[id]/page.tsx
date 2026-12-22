import type { Metadata } from "next";
import Form from "next/form";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ApiErrorPanel } from "@/components/api-error-panel";
import { CurveGrid, type MetricData } from "@/components/curve-grid";
import { SegmentSelect } from "@/components/segment-select";
import { SpikeTable } from "@/components/spike-table";
import {
  type ApiFailure,
  getChampion,
  getCurrentRelease,
  getCurve,
  getSpikes,
  listChampions,
} from "@/lib/api/client";
import type { Metric } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";
import { METRICS, segmentLabel } from "@/lib/labels";
import { pickSegment, segmentKey, sortSegments } from "@/lib/segments";
import { championTable } from "@/lib/tables";

/** Busca en la lista (una sola petición en caché): un id inventado no llega a la API. */
async function findChampion(param: string) {
  const release = await getCurrentRelease();
  if (!release.ok) return release;
  const list = await listChampions(release.data);
  if (!list.ok) return list;
  const champion = list.data.champions.find((c) => String(c.champion_id) === param);
  return { ok: true as const, release: release.data, champion };
}

export async function generateMetadata({
  params,
}: PageProps<"/campeones/[id]">): Promise<Metadata> {
  const found = await findChampion((await params).id);
  if (!found.ok) return { title: "Campeón" };
  return { title: found.champion?.name ?? "Página no encontrada" };
}

function Failure({ failure }: { failure: ApiFailure }) {
  return (
    <>
      <h1 className="mb-4 text-2xl font-semibold">Campeón</h1>
      <ApiErrorPanel failure={failure} />
    </>
  );
}

export default async function ChampionPage({ params, searchParams }: PageProps<"/campeones/[id]">) {
  const found = await findChampion((await params).id);
  if (!found.ok) return <Failure failure={found} />;
  const { release, champion } = found;
  if (!champion) notFound();

  const id = champion.champion_id;
  const detail = await getChampion(release, id);
  if (!detail.ok) return <Failure failure={detail} />;

  const { segmento } = await searchParams;
  const { selected, fallback } = pickSegment(
    detail.data.segments,
    typeof segmento === "string" ? segmento : undefined,
  );
  if (!selected) return <Failure failure={{ ok: false, code: "segment_not_available" }} />;
  const { segment, sample } = selected;

  const [curves, spikes] = await Promise.all([
    Promise.all(
      METRICS.map(async (metric): Promise<[Metric, MetricData]> => {
        const curve = await getCurve(release, id, segment, metric.id);
        if (!curve.ok) return [metric.id, { failure: curve }];
        const { points, baseline } = curve.data;
        return [
          metric.id,
          {
            series: [
              { name: champion.name, points, color: "var(--series-1)", band: true },
              { name: "Mediana del rol", points: baseline, color: "var(--muted)", dash: "6 4" },
            ],
            table: championTable(points, baseline),
          },
        ];
      }),
    ),
    getSpikes(release, id, segment),
  ]);

  return (
    <>
      <h1 className="text-2xl font-semibold">{champion.name}</h1>
      <p className="mb-4 text-muted">
        Parche {release.patch} · {segmentLabel(segment)} · {formatNumber(sample.games)} partidas de{" "}
        {formatNumber(sample.players)} jugadores. Valores acumulados por minuto.
      </p>

      <Form action={`/campeones/${id}`} className="mb-4 flex flex-wrap items-end gap-3">
        <SegmentSelect segments={sortSegments(detail.data.segments)} value={segmentKey(segment)} />
        <button type="submit" className="rounded border border-line px-4 py-2">
          Ver grupo
        </button>
      </Form>
      {fallback && (
        <p role="status" className="mb-4">
          Ese grupo no tiene muestra suficiente. Se muestra el de arriba.
        </p>
      )}
      <p className="mb-8">
        <Link
          href={`/comparar?a=${id}&segmento=${segmentKey(segment)}`}
          prefetch={false}
          className="underline"
        >
          Comparar con otro campeón
        </Link>
      </p>

      <CurveGrid data={Object.fromEntries(curves) as Record<Metric, MetricData>} />

      <section aria-labelledby="spikes" className="mt-10">
        <h2 id="spikes" className="mb-2 font-semibold">
          Victorias sobre lo esperado, por momento
        </h2>
        {spikes.ok ? (
          <SpikeTable spikes={spikes.data.spikes} />
        ) : (
          <ApiErrorPanel failure={spikes} />
        )}
      </section>
    </>
  );
}
