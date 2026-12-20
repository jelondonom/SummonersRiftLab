"""Base común de los DTOs de Riot."""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class RiotModel(BaseModel):
    """Base de todo DTO de Riot.

    - Atributos en `snake_case`; el alias `camelCase` de Riot se genera solo.
    - Los campos que no modelamos se ignoran (el crudo los conserva).
    - `hide_input_in_errors`: el texto del error no repite PUUID ni nombres. Ojo:
      `ValidationError.errors()` sí trae el valor recibido; no se debe registrar.
    """

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )
