"""Servidores soportados."""

from enum import StrEnum


class Platform(StrEnum):
    """Servidores soportados. Fuente única para todo el monorepo."""

    LAN = "la1"
    LAS = "la2"
