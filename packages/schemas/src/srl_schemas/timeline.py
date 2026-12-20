"""match-v5, timeline: un frame por minuto y sus eventos."""

from pydantic import Field

from srl_schemas.base import RiotModel


class ChampionStats(RiotModel):
    """Estadísticas para power spikes y para el spike de stacks."""

    health_max: int
    ability_power: int = 0
    armor: int = 0
    attack_damage: int = 0
    attack_speed: int = 0
    magic_resist: int = 0


class DamageStats(RiotModel):
    """Daño acumulado hasta el frame."""

    total_damage_done_to_champions: int = 0


class ParticipantFrame(RiotModel):
    """Estado de un jugador en un frame. Los valores son acumulados."""

    participant_id: int
    level: int
    champion_stats: ChampionStats
    damage_stats: DamageStats
    total_gold: int = 0
    current_gold: int = 0
    xp: int = 0
    minions_killed: int = 0
    jungle_minions_killed: int = 0


class TimelineEvent(RiotModel):
    """Evento plano: los campos que no aplican a `type` quedan en None.

    `type` es texto libre: Riot añade tipos sin avisar y no deben romper la lectura.
    """

    type: str
    timestamp: int  # ms desde el inicio de la partida
    participant_id: int | None = None
    item_id: int | None = None
    before_id: int | None = None  # ITEM_UNDO
    after_id: int | None = None  # ITEM_UNDO
    level: int | None = None
    skill_slot: int | None = None
    level_up_type: str | None = None
    killer_id: int | None = None
    victim_id: int | None = None
    assisting_participant_ids: list[int] | None = None
    team_id: int | None = None  # en BUILDING_KILL es el dueño del edificio
    killer_team_id: int | None = None
    monster_type: str | None = None
    monster_sub_type: str | None = None
    building_type: str | None = None
    tower_type: str | None = None


class TimelineFrame(RiotModel):
    """Un corte del timeline."""

    timestamp: int = 0  # el primer frame empieza en 0
    participant_frames: dict[int, ParticipantFrame] | None = None  # claves 1..10
    events: list[TimelineEvent] = Field(default_factory=list)


class TimelineMetadata(RiotModel):
    """Identidad de la partida."""

    match_id: str


class TimelineInfo(RiotModel):
    """Frames de la partida."""

    frame_interval: int  # ms, ~60000
    frames: list[TimelineFrame]


class Timeline(RiotModel):
    """Respuesta de `/lol/match/v5/matches/{matchId}/timeline`."""

    metadata: TimelineMetadata
    info: TimelineInfo
