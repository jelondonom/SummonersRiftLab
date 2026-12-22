// El `message` de la API es para desarrolladores: aquí se muestra un texto propio por código.
import type { ApiFailure } from "@/lib/api/client";

const MESSAGES: Record<ApiFailure["code"], string> = {
  unreachable: "No se pudo conectar con la API. Inténtalo en unos minutos.",
  not_ready: "Todavía no hay datos publicados.",
  rate_limited: "Hay demasiadas peticiones. Espera un momento y recarga.",
  segment_not_available: "No hay muestra suficiente para ese grupo.",
  patch_not_found: "Ese parche ya no está disponible.",
  champion_not_found: "Ese campeón no está en este parche.",
  invalid_request: "La API no aceptó la petición.",
  internal: "La API tuvo un error.",
};

export function ApiErrorPanel({ failure }: { failure: ApiFailure }) {
  return (
    <div role="alert" className="rounded border border-line p-4">
      <p>{MESSAGES[failure.code]}</p>
      <p className="text-sm text-muted">
        Código: {failure.code}
        {failure.requestId ? ` · Referencia: ${failure.requestId}` : ""}
      </p>
    </div>
  );
}
