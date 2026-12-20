import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Página no encontrada" };

export default function NotFound() {
  return (
    <>
      <h1 className="mb-4 text-2xl font-semibold">Página no encontrada</h1>
      <Link href="/" className="underline">
        Volver a la lista de campeones
      </Link>
    </>
  );
}
