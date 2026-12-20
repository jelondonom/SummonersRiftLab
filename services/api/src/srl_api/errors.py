"""Errores de la API: siempre `ApiError` (ADR 0004), sin detalles internos ni eco de la entrada."""

import logging
from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from srl_schemas.api import ApiError, ErrorCode
from starlette.exceptions import HTTPException

from srl_api.logs import request_id_var

logger = logging.getLogger("srl_api.db")

MESSAGES = {
    ErrorCode.INVALID_REQUEST: "Invalid request",
    ErrorCode.PATCH_NOT_FOUND: "Patch not found",
    ErrorCode.CHAMPION_NOT_FOUND: "Champion not found",
    ErrorCode.SEGMENT_NOT_AVAILABLE: "Segment not available",
    ErrorCode.RATE_LIMITED: "Too many requests",
    ErrorCode.NOT_READY: "Data not available yet",
    ErrorCode.INTERNAL: "Internal error",
}


class ContractError(Exception):
    """Error previsto por el contrato."""

    def __init__(self, status: int, code: ErrorCode) -> None:
        super().__init__(code.value)
        self.status = status
        self.code = code


def error_response(
    status: int,
    code: ErrorCode | None = None,
    *,
    message: str | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Construye la respuesta. Sin `code` (404 de ruta, 405...) se elige según el estado."""
    if message is None:
        message = MESSAGES[code] if code else HTTPStatus(status).phrase
    if code is None:
        code = ErrorCode.INTERNAL if status >= 500 else ErrorCode.INVALID_REQUEST
    body = ApiError(code=code, message=message, request_id=request_id_var.get())
    return JSONResponse(body.model_dump(mode="json"), status_code=status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    """Sustituye los manejadores por defecto de FastAPI."""

    @app.exception_handler(ContractError)
    async def api_error(request: Request, exc: ContractError) -> JSONResponse:
        return error_response(exc.status, exc.code)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        # `exc.detail` se ignora a propósito: podría llevar información interna.
        return error_response(exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Solo nombres de parámetros declarados (`query.patch`), nunca el valor recibido.
        where = ", ".join(sorted({".".join(map(str, err["loc"])) for err in exc.errors()}))
        message = f"{MESSAGES[ErrorCode.INVALID_REQUEST]}: {where}"
        return error_response(422, ErrorCode.INVALID_REQUEST, message=message)

    async def database_down(request: Request, exc: Exception) -> JSONResponse:
        # Solo el tipo: el mensaje lleva host y usuario.
        logger.warning("database_unavailable: %s", type(exc).__name__)
        return error_response(503, ErrorCode.NOT_READY)

    # Base caída, consulta cortada por tiempo o sin conexiones libres.
    app.add_exception_handler(OperationalError, database_down)
    app.add_exception_handler(PoolTimeoutError, database_down)
