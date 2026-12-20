"""Seudónimo de jugador (ADR 0003 §5).

Sirve para contar jugadores distintos y para no repartir a uno entre entrenamiento y prueba.
Es seudónimo, no anónimo: el Parquet sigue siendo dato personal y no se comparte.
"""

import hashlib
import hmac
import secrets
from pathlib import Path

SALT_BYTES = 32


def load_or_create_salt(data_dir: Path) -> bytes:
    """Lee `private/player_salt`. Si no existe, crea 32 bytes aleatorios."""
    path = data_dir / "private" / "player_salt"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(secrets.token_bytes(SALT_BYTES))
    salt = path.read_bytes()
    if len(salt) != SALT_BYTES:
        raise ValueError(f"{path} está dañado: bórralo y reconstruye clean/.")
    return salt


def player_key(puuid: str, salt: bytes) -> str:
    """HMAC-SHA256 del PUUID, primeros 16 caracteres hexadecimales."""
    return hmac.new(salt, puuid.encode("utf-8"), hashlib.sha256).hexdigest()[:16]
