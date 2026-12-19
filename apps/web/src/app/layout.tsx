import type { Metadata } from "next";
import { ExampleDataNotice } from "@/components/example-data-notice";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "SummonersRiftLab", template: "%s · SummonersRiftLab" },
  description:
    "Análisis post-partida de curvas de escalado en League of Legends ranked (LAN y LAS).",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="es" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <a
          href="#contenido"
          className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:bg-surface focus:p-2"
        >
          Saltar al contenido
        </a>
        <SiteHeader />
        <ExampleDataNotice />
        <main id="contenido" tabIndex={-1} className="mx-auto w-full max-w-5xl flex-1 px-4 py-8">
          {children}
        </main>
        <SiteFooter />
      </body>
    </html>
  );
}
