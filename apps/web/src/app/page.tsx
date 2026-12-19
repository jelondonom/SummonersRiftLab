import Form from "next/form";
import Link from "next/link";
import { EXAMPLE_CHAMPIONS, ROLE_LABELS, ROLES } from "@/lib/example-data";

export default async function ChampionListPage({ searchParams }: PageProps<"/">) {
  const { rol } = await searchParams;
  const selected = ROLES.find((role) => role === rol);
  // Orden alfabético a propósito: la web no hace rankings.
  const champions = EXAMPLE_CHAMPIONS.filter((c) => !selected || c.role === selected).sort(
    (a, b) => a.name.localeCompare(b.name, "es"),
  );

  return (
    <>
      <h1 className="mb-6 text-2xl font-semibold">Campeones</h1>

      <Form action="/" className="mb-6 flex flex-wrap items-end gap-3">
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
        <p>No hay campeones para ese rol.</p>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {champions.map((champion) => (
            <li key={champion.id}>
              <Link
                href={`/campeones/${champion.id}`}
                className="block rounded border border-line p-4 hover:border-series-1"
              >
                <span className="block font-semibold">{champion.name}</span>
                <span className="block text-sm text-muted">{ROLE_LABELS[champion.role]}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
