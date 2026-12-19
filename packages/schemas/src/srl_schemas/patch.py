"""Parche del juego: la clave del split temporal de ML."""

import re
from typing import NamedTuple, Self

# "16.24" o "16.24.712.1234"; solo dígitos ASCII.
_GAME_VERSION = re.compile(r"(\d+)\.(\d+)(?:\.\d+)*", re.ASCII)


class Patch(NamedTuple):
    """Parche. Se ordena como números: 16.9 va antes que 16.10 (como texto, no)."""

    major: int
    minor: int

    @classmethod
    def from_game_version(cls, game_version: str) -> Self:
        """`"16.24.712.1234"` -> `Patch(16, 24)`. ValueError si no tiene ese formato."""
        found = _GAME_VERSION.fullmatch(game_version)
        # Con minor > 99, `patch_id` chocaría con el del parche mayor siguiente.
        if found is None or int(found[2]) > 99:
            raise ValueError(f"gameVersion no válida: {game_version!r}")
        return cls(int(found[1]), int(found[2]))

    @classmethod
    def from_id(cls, patch_id: int) -> Self:
        """Inversa de `patch_id`: 1609 -> `Patch(16, 9)`."""
        return cls(*divmod(patch_id, 100))

    @property
    def patch_id(self) -> int:
        """Entero ordenable para particionar y filtrar: 16.9 -> 1609 (ADR 0003)."""
        return self.major * 100 + self.minor

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}"
