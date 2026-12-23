import type { Metadata } from "next";
import Form from "next/form";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ApiErrorPanel } from "@/components/api-error-panel";
import { ChampionImage } from "@/components/champion-image";
import { CurveGrid, type MetricData } from "@/components/curve-grid";
import { DataNotice } from "@/components/data-notice";
import { PatchSelect } from "@/components/patch-select";
import { SegmentSelect } from "@/components/segment-select";
import { SpikeTable } from "@/components/spike-table";
import {
  type ApiFailure,
  getChampion,
  getCurve,
  getReleases,
  getSpikes,
  listChampions,
} from "@/lib/api/client";
import type { Metric } from "@/lib/api/types";
import { championImages } from "@/lib/ddragon";
import { formatNumber } from "@/lib/format";
import { METRICS, segmentLabel } from "@/lib/labels";
import { patchParams, pickRelease, withQuery } from "@/lib/releases";
import { pickSegment, segmentKey, sortSegments } from "@/lib/segments";
import { championTable } from "@/lib/tables";

type Props = PageProps<"/campeones/[id]">;

/** Busca en la lista (una sola petición en caché): un id inventado no llega a la API. */
async function findChampion(param: string, patch: string | string[] | undefined) {
  const releases = await getReleases();
  if (!releases.ok) return releases;
  const picked = pickRelease(releases.data, patch);
  const list = await listChampions(picked.release);
  if (!list.ok) return list;
  const champion = list.data.champions.find((c) => String(c.champion_id) === param);
  return { ok: true as const, releases: releases.data, ...picked, champion };
}

export async function generateMetadata({ params, searchParams }: Props): Promise<Metadata> {
  const [{ id }, { parche }] = await Promise.all([params, searchParams]);
  const found = await findChampion(id, parche);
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

export default async function ChampionPage({ params, searchParams }: Props) {
  const [{ id: param }, { parche, segmento }] = await Promise.all([params, searchParams]);
  const found = await findChampion(param, parche);
  if (!found.ok) return <Failure failure={found} />;
  const { releases, release, chosen, fallback: patchFallback, champion } = found;

  if (!champion) {
    // Sin parche pedido es una URL que no existe. Con parche, puede estar en otro.
    if (!chosen) notFound();
    return (
      <>
        <DataNotice release={release} fallback={false} />
        <h1 className="mb-4 text-2xl font-semibold">Campeón</h1>
        <p className="mb-4">Este campeón no tiene datos en el parche {release.patch}.</p>
        <Form action={`/campeones/${encodeURIComponent(param)}`} className="flex items-end gap-3">
          <PatchSelect releases={releases} value={release.patch} />
          <button type="submit" className="rounded border border-line px-4 py-2">
            Ver
          </button>
        </Form>
      </>
    );
  }

  const id = champion.champion_id;
  const [detail, images] = await Promise.all([
    getChampion(release, id),
    championImages(release.patch),
  ]);
  if (!detail.ok) return <Failure failure={detail} />;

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
      <DataNotice release={release} fallback={patchFallback} />
      <div className="mb-4 flex items-center gap-4">
        <ChampionImage src={images.get(champion.key)} size={64} eager />
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold">{champion.name}</h1>
          <p className="text-muted">
            Parche {release.patch} · {segmentLabel(segment)} · {formatNumber(sample.games)} partidas
            de {formatNumber(sample.players)} jugadores. Valores acumulados por minuto.
          </p>
        </div>
      </div>

      <Form action={`/campeones/${id}`} className="mb-4 flex flex-wrap items-end gap-3">
        <PatchSelect releases={releases} value={release.patch} />
        <SegmentSelect segments={sortSegments(detail.data.segments)} value={segmentKey(segment)} />
        <button type="submit" className="rounded border border-line px-4 py-2">
          Ver
        </button>
      </Form>
      {fallback && (
        <p role="status" className="mb-4">
          Ese grupo no tiene muestra suficiente. Se muestra el de arriba.
        </p>
      )}
      <p className="mb-8">
        <Link
          href={withQuery("/comparar", {
            a: String(id),
            segmento: segmentKey(segment),
            ...patchParams(release),
          })}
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
