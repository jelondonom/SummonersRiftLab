// Retrato decorativo: el nombre siempre va escrito al lado, por eso `alt` está vacío.
import Image from "next/image";

export function ChampionImage({
  src,
  size,
  eager = false,
}: {
  src: string | undefined;
  size: number;
  /** Para las que se ven sin desplazar la página. */
  eager?: boolean;
}) {
  if (!src) return null;
  return (
    // Sin optimizador: el retrato ya es pequeño y lo sirve el CDN de Riot.
    <Image
      src={src}
      alt=""
      width={size}
      height={size}
      unoptimized
      loading={eager ? "eager" : "lazy"}
      className="shrink-0 rounded"
    />
  );
}
