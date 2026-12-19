import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CurveGrid } from "@/components/curve-grid";
import { EXAMPLE_CHAMPIONS, findChampion, ROLE_LABELS } from "@/lib/example-data";

// Un id fuera de la lista da 404.
export const dynamicParams = false;

export function generateStaticParams() {
  return EXAMPLE_CHAMPIONS.map((champion) => ({ id: champion.id }));
}

export async function generateMetadata({
  params,
}: PageProps<"/campeones/[id]">): Promise<Metadata> {
  const { id } = await params;
  return { title: findChampion(id)?.name };
}

export default async function ChampionPage({ params }: PageProps<"/campeones/[id]">) {
  const { id } = await params;
  const champion = findChampion(id);
  if (!champion) notFound();

  return (
    <>
      <h1 className="text-2xl font-semibold">{champion.name}</h1>
      <p className="mb-2 text-muted">
        {ROLE_LABELS[champion.role]}. Valores acumulados típicos por minuto.
      </p>
      <p className="mb-8">
        <Link href={`/comparar?a=${champion.id}`} className="underline">
          Comparar con otro campeón
        </Link>
      </p>
      <CurveGrid champions={[champion]} />
    </>
  );
}
