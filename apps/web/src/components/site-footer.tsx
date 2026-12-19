export function SiteFooter() {
  return (
    <footer className="border-t border-line text-sm text-muted">
      <div className="mx-auto max-w-5xl space-y-2 px-4 py-6">
        <p>Solo análisis post-partida.</p>
        {/* Texto literal del README raíz: no traducir ni resumir. */}
        <p lang="en">
          SummonersRiftLab isn&apos;t endorsed by Riot Games and doesn&apos;t reflect the views or
          opinions of Riot Games or anyone officially involved in producing or managing Riot Games
          properties. Riot Games, and all associated properties are trademarks or registered
          trademarks of Riot Games, Inc.
        </p>
      </div>
    </footer>
  );
}
