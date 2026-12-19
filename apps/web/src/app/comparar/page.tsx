import type { Metadata } from "next";
import Form from "next/form";
import { CurveGrid } from "@/components/curve-grid";
import { EXAMPLE_CHAMPIONS, findChampion } from "@/lib/example-data";

export const metadata: Metadata = { title: "Comparar" };

function ChampionSelect({ name, label, value }: { name: string; label: string; value: string }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      {label}
      <select
        key={value}
        name={name}
        defaultValue={value}
        required
        className="rounded border border-line bg-surface px-3 py-2"
      >
        <option value="">Elige un campeón</option>
        {EXAMPLE_CHAMPIONS.map((champion) => (
          <option key={champion.id} value={champion.id}>
            {champion.name}
          </option>
        ))}
      </select>
    </label>
  );
}

export default async function ComparePage({ searchParams }: PageProps<"/comparar">) {
  const { a, b } = await searchParams;
  const first = typeof a === "string" ? findChampion(a) : undefined;
  const second = typeof b === "string" ? findChampion(b) : undefined;

  return (
    <>
      <h1 className="mb-6 text-2xl font-semibold">Comparar campeones</h1>

      <Form action="/comparar" className="mb-8 flex flex-wrap items-end gap-3">
        <ChampionSelect name="a" label="Campeón A" value={first?.id ?? ""} />
        <ChampionSelect name="b" label="Campeón B" value={second?.id ?? ""} />
        <button type="submit" className="rounded border border-line px-4 py-2">
          Comparar
        </button>
      </Form>

      {!first || !second ? (
        <p>Elige dos campeones para ver sus curvas.</p>
      ) : first.id === second.id ? (
        <p>Elige dos campeones distintos.</p>
      ) : (
        <CurveGrid champions={[first, second]} />
      )}
    </>
  );
}
