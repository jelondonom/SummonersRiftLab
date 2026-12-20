"""account-v1."""

from pydantic import Field

from srl_schemas.base import RiotModel


class Account(RiotModel):
    """account-v1. Riot puede omitir nombre y tag. No se guarda en disco en F1."""

    puuid: str = Field(repr=False)
    game_name: str | None = Field(default=None, repr=False)
    tag_line: str | None = Field(default=None, repr=False)
