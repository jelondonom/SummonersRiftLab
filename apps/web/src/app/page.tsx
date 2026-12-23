import Form from "next/form";
import Link from "next/link";
import { ApiErrorPanel } from "@/components/api-error-panel";
import { ChampionImage } from "@/components/champion-image";
import { DataNotice } from "@/components/data-notice";
import { PatchSelect } from "@/components/patch-select";
import { getReleases, listChampions } from "@/lib/api/client";
import { championImages } from "@/lib/ddragon";
import { formatNumber } from "@/lib/format";
import { ROLE_LABELS, ROLES } from "@/lib/labels";
import { patchParams, pickRelease, withQuery } from "@/lib/releases";

export default async function ChampionListPage({ searchParams }: PageProps<"/">) {
  // Leer la URL primero: así el build no llama a la API.
  const { rol, parche } = await searchParams;
  const selected = ROLES.find((role) => role === rol);
  const title = <h1 className="mb-2 text-2xl font-semibold">Campeones</h1>;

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
  const [list, images] = await Promise.all([
    listChampions(release),
    championImages(release.patch),
  ]);
  if (!list.ok) {
    return (
      <>
        {title}
        <ApiErrorPanel failure={list} />
      </>
    );
  }

  // Orden por nombre a propósito: la web no hace rankings.
  const champions = list.data.champions
    .filter((c) => !selected || c.roles.includes(selected))
    .sort((a, b) => a.name.localeCompare(b.name, "es", { numeric: true }));

  return (
    <>
      <DataNotice release={release} fallback={fallback} />
      {title}
      <p className="mb-6 text-muted">
        Parche {release.patch} · {formatNumber(release.games)} partidas
      </p>

      <Form action="/" className="mb-6 flex flex-wrap items-end gap-3">
        <PatchSelect releases={releases.data} value={release.patch} />
        <label className="flex flex-col gap-1 text-sm">
          Rol
          <select
            key={selected ?? "todos"}
            name="rol"
            defaultValue={selected ?? ""}
            className="rounded border border-line bg-surface px-3 py-2"
          >
            <option value="">Todos</option>
            {ROLES.map((role) => (
              <option key={role} value={role}>
                {ROLE_LABELS[role]}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="rounded border border-line px-4 py-2">
          Filtrar
        </button>
      </Form>

      {champions.length === 0 ? (
        <p>No hay campeones con muestra suficiente para ese rol.</p>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {champions.map((champion, index) => (
            <li key={champion.champion_id}>
              {/* Sin prefetch: cada ficha gasta peticiones del límite de la API. */}
              <Link
                href={withQuery(`/campeones/${champion.champion_id}`, patchParams(release))}
                prefetch={false}
                className="flex items-center gap-3 rounded border border-line p-4 hover:border-series-1"
              >
                <ChampionImage src={images.get(champion.key)} size={48} eager={index < 6} />
                <span className="min-w-0">
                  <span className="block font-semibold">{champion.name}</span>
                  <span className="block text-sm text-muted">
                    {champion.roles.map((role) => ROLE_LABELS[role]).join(", ")}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
