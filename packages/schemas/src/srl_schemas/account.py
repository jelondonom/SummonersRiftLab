"""account-v1."""

from srl_schemas.base import RiotModel


class Account(RiotModel):
    """account-v1. Riot puede omitir nombre y tag. No se guarda en disco en F1."""

    puuid: str
    game_name: str | None = None
    tag_line: str | None = None
