"""Punto de entrada FastAPI: `uvicorn srl_api.main:app`."""

from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from srl_api import __version__
from srl_api.config import Settings
from srl_api.errors import ErrorResponse, register_error_handlers
from srl_api.logs import configure_logging
from srl_api.middleware import ErrorBoundaryMiddleware, RequestContextMiddleware

DOCS_PATH = "/docs"


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construye la app. Los tests pasan sus propios ajustes."""
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)
    local = settings.environment == "local"

    app = FastAPI(
        title="SummonersRiftLab API",
        version=__version__,
        # La documentación interactiva solo existe en local.
        docs_url=DOCS_PATH if local else None,
        redoc_url=None,
        openapi_url="/openapi.json" if local else None,
        swagger_ui_oauth2_redirect_url=None,
        # Un solo modelo de error en OpenAPI (y en los tipos TS generados).
        responses={"default": {"model": ErrorResponse, "description": "Error"}},
    )
    register_error_handlers(app)

    # El último middleware añadido es el más externo.
    app.add_middleware(ErrorBoundaryMiddleware)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=list(settings.allowed_hosts),
        www_redirect=False,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET"],
        allow_headers=[],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(
        RequestContextMiddleware,
        hsts=not local,
        # Swagger UI necesita scripts externos que la CSP bloquearía.
        csp_exempt_paths=frozenset({DOCS_PATH}) if local else frozenset(),
    )

    @app.get("/health")
    def health() -> HealthResponse:
        """Comprobación de vida para despliegue y monitoreo."""
        return HealthResponse()

    return app


app = create_app()
