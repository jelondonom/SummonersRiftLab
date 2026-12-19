import Link from "next/link";

export function SiteHeader() {
  return (
    <header className="border-b border-line">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 px-4 py-4">
        <Link href="/" className="font-semibold">
          SummonersRiftLab
        </Link>
        <nav aria-label="Principal">
          <ul className="flex gap-4">
            <li>
              <Link href="/" className="hover:underline">
                Campeones
              </Link>
            </li>
            <li>
              <Link href="/comparar" className="hover:underline">
                Comparar
              </Link>
            </li>
          </ul>
        </nav>
      </div>
    </header>
  );
}
