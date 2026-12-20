"""`build_clean`: transformaciones, reglas de descarte y reproducibilidad."""

# ruff: noqa: S608 - el SQL de estos tests se arma con nombres de tabla e IDs sintéticos.

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from pydantic import JsonValue
from srl_data.build import BuildError, BuildReport, build_clean
from srl_data.layout import CleanTable, FileInUseError
from srl_data.store import CleanNotReadyError, connect
from srl_schemas.raw import RawKind, RawRecord, dump_raw, load_raw

Edit = Callable[[RawKind, str, Callable[[Any], None]], None]


def _build(data_dir: Path) -> BuildReport:
    """Con tan pocas partidas, una inválida ya supera el 1 %: aquí no se comprueba el umbral."""
    return build_clean(data_dir, max_invalid_ratio=1.0)


def _query(data_dir: Path, sql: str) -> list[tuple[Any, ...]]:
    con = connect(data_dir)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def _rejected(data_dir: Path) -> pd.DataFrame:
    return pd.read_parquet(data_dir / "rejected" / "clean.parquet")


def test_report_and_tables(full_data_dir: Path) -> None:
    report = build_clean(full_data_dir, batch_matches=2)

    assert (report.matches_read, report.matches_kept) == (12, 12)
    assert report.discarded == report.invalid == {}
    assert report.rows["participants"] == 120
    assert report.rows["champions"] == 75
    for table in CleanTable:
        assert report.rows[table.value] > 0
        assert _query(full_data_dir, f"SELECT count(*) FROM clean.{table.value}") == [
            (report.rows[table.value],)
        ]
    assert _query(
        full_data_dir, "SELECT DISTINCT platform, patch_id FROM clean.matches ORDER BY ALL"
    )
    assert _rejected(full_data_dir).empty


def test_same_raw_same_result(data_dir: Path) -> None:
    sql = [
        f"SELECT * FROM clean.{t} ORDER BY ALL"
        for t in ("matches", "participants", "frames", "events")
    ]
    _build(data_dir)
    first = [_query(data_dir, query) for query in sql]
    _build(data_dir)

    assert [_query(data_dir, query) for query in sql] == first


def test_no_puuid_leaves_raw(data_dir: Path) -> None:
    _build(data_dir)

    for path in [*(data_dir / "clean").rglob("*.parquet"), data_dir / "rejected" / "clean.parquet"]:
        frame = pd.read_parquet(path)
        assert "puuid" not in frame.columns
        assert "puuid-sintetico" not in frame.to_json(default_handler=str, date_format="iso")
    assert "puuid" not in (data_dir / "clean" / "_build.json").read_text(encoding="utf-8")


def test_frames_and_events(data_dir: Path) -> None:
    _build(data_dir)

    assert _query(
        data_dir,
        "SELECT count(*) FROM (SELECT match_id, participant_id FROM clean.frames "
        "GROUP BY ALL HAVING count(*) FILTER (is_final) <> 1 "
        "OR arg_max(is_final, frame_index) IS NOT TRUE)",
    ) == [(0,)]
    assert _query(
        data_dir,
        "SELECT count(*) FROM clean.frames WHERE cs <> minions_killed + jungle_minions_killed",
    ) == [(0,)]
    types = {row[0] for row in _query(data_dir, "SELECT DISTINCT type FROM clean.events")}
    assert "WARD_PLACED" not in types
    assert {"ITEM_PURCHASED", "LEVEL_UP", "CHAMPION_KILL", "BUILDING_KILL"} <= types


def test_team_is_always_the_beneficiary(data_dir: Path, first_match: str, edit: Edit) -> None:
    def change(timeline: Any) -> None:
        timeline["info"]["frames"][1]["events"] = [
            {"type": "BUILDING_KILL", "timestamp": 1000, "teamId": 200, "killerId": 1},
            {"type": "ELITE_MONSTER_KILL", "timestamp": 1001, "killerTeamId": 200},
            {"type": "ELITE_MONSTER_KILL", "timestamp": 1002, "killerTeamId": 300, "killerId": 0},
        ]

    edit(RawKind.TIMELINE, first_match, change)
    _build(data_dir)

    assert _query(
        data_dir,
        f"SELECT team_id, killer_id FROM clean.events WHERE match_id = '{first_match}' "
        "AND timestamp_ms IN (1000, 1001, 1002) ORDER BY timestamp_ms",
    ) == [(100, 1), (200, None), (None, None)]


def test_roles_and_runes(data_dir: Path, first_match: str, edit: Edit) -> None:
    def change(match: Any) -> None:
        first, second = match["info"]["participants"][:2]
        first["teamPosition"] = ""
        first["perks"]["styles"].reverse()  # el orden lo da `description`
        del second["perks"]

    edit(RawKind.MATCH, first_match, change)
    _build(data_dir)

    rows = _query(
        data_dir,
        "SELECT role, len(perk_ids), primary_style, sub_style, perk_ids, stat_offense "
        f"FROM clean.participants WHERE match_id = '{first_match}' AND participant_id < 3 "
        "ORDER BY participant_id",
    )
    role, count, primary, sub, perk_ids, _ = rows[0]
    assert (role, count) == (None, 6)
    assert primary != sub
    assert all(primary < perk <= primary + 20 for perk in perk_ids[:4])
    assert rows[1][1:4] == (0, 0, 0)
    assert rows[1][5] == 0


def test_tier_comes_from_the_nearest_photo(data_dir: Path) -> None:
    _build(data_dir)

    tiers = dict(_query(data_dir, "SELECT tier, count(*) FROM clean.participants GROUP BY ALL"))
    assert {"EMERALD", "DIAMOND", None} <= set(tiers)
    assert _query(
        data_dir,
        "SELECT count(*) FROM clean.participants "
        "WHERE (tier IS NULL) <> (tier_gap_days IS NULL) OR tier_gap_days NOT BETWEEN 0 AND 14",
    ) == [(0,)]


def test_bad_league_files_do_not_stop_the_build(data_dir: Path) -> None:
    folder = data_dir / "raw" / "league_entries" / "la1"
    (folder / "roto.json.gz").write_bytes(b"no es gzip")
    (data_dir / "raw" / "league_apex" / "la1" / "roto.json.gz").write_bytes(b"")

    assert _build(data_dir).matches_kept == 2


@pytest.mark.parametrize("kind", [RawKind.LEAGUE_ENTRIES, RawKind.LEAGUE_APEX])
def test_one_bad_league_entry_keeps_the_rest_of_its_page(data_dir: Path, kind: RawKind) -> None:
    sql = "SELECT count(tier) FROM clean.participants"
    _build(data_dir)
    before = _query(data_dir, sql)
    assert before[0][0] > 0
    for path in (data_dir / "raw" / kind.value).rglob("*.json.gz"):
        record = load_raw(path.read_bytes(), RawRecord[JsonValue])
        page: Any = record.payload
        entries = page if kind is RawKind.LEAGUE_ENTRIES else page["entries"]
        entries.insert(0, {"puuid": None})
        path.write_bytes(dump_raw(record))

    _build(data_dir)

    assert _query(data_dir, sql) == before


def test_without_league_photos_tier_is_null(data_dir: Path) -> None:
    shutil.rmtree(data_dir / "raw" / "league_entries")
    shutil.rmtree(data_dir / "raw" / "league_apex")
    _build(data_dir)

    assert _query(data_dir, "SELECT DISTINCT tier FROM clean.participants") == [(None,)]


def _set_queue(match: Any) -> None:
    match["info"]["queueId"] = 450


def _set_abort(match: Any) -> None:
    match["info"]["endOfGameResult"] = "Abort_Unexpected"


def _set_remake(match: Any) -> None:
    match["info"]["participants"][3]["gameEndedInEarlySurrender"] = True


def _drop_player(match: Any) -> None:
    del match["info"]["participants"][9]


def _other_platform(match: Any) -> None:
    match["info"]["platformId"] = "LA2"


def _bad_date(match: Any) -> None:
    match["info"]["gameStartTimestamp"] = -5


def _bad_version(match: Any) -> None:
    match["info"]["gameVersion"] = "beta"


def _no_champion(match: Any) -> None:
    del match["info"]["participants"][0]["championId"]


def _negative_kills(match: Any) -> None:
    match["info"]["participants"][0]["kills"] = -1


def _too_many_kills(match: Any) -> None:
    # No cabe en int16: debe rechazarse, no recortarse.
    match["info"]["participants"][0]["kills"] = 70_000


@pytest.mark.parametrize(
    ("change", "kind", "rule"),
    [
        (_set_queue, "discarded", "cola_no_ranked"),
        (_set_abort, "discarded", "partida_abortada"),
        (_set_remake, "discarded", "remake"),
        (_drop_player, "invalid", "participantes_distintos_de_10"),
        (_other_platform, "invalid", "identificadores_incoherentes"),
        (_bad_date, "invalid", "fecha_imposible"),
        (_bad_version, "invalid", "documento_ilegible"),
        (_no_champion, "invalid", "documento_ilegible"),
        (_negative_kills, "invalid", "esquema"),
        (_too_many_kills, "invalid", "esquema"),
    ],
)
def test_match_rules(
    data_dir: Path,
    first_match: str,
    edit: Edit,
    change: Callable[[Any], None],
    kind: str,
    rule: str,
) -> None:
    edit(RawKind.MATCH, first_match, change)

    report = _build(data_dir)

    assert report.matches_kept == 1
    assert (report.discarded if kind == "discarded" else report.invalid) == {rule: 1}
    assert _rejected(data_dir)[["match_id", "kind", "rule"]].values.tolist() == [
        [first_match, kind, rule]
    ]
    # La partida sale entera de las cuatro tablas.
    for table in ("matches", "participants", "frames", "events"):
        sql = f"SELECT count(*) FROM clean.{table} WHERE match_id = '{first_match}'"
        assert _query(data_dir, sql) == [(0,)]


def test_detail_names_the_field_not_the_value(data_dir: Path, first_match: str, edit: Edit) -> None:
    def change(match: Any) -> None:
        match["info"]["participants"][0]["puuid"] = ["puuid-canario"]

    edit(RawKind.MATCH, first_match, change)
    _build(data_dir)

    detail = _rejected(data_dir)["detail"].iloc[0]
    assert detail == "string_type payload.info.participants.*.puuid"


def _missing_player_frame(timeline: Any) -> None:
    del timeline["info"]["frames"][2]["participantFrames"]["4"]


def _other_match(timeline: Any) -> None:
    timeline["metadata"]["matchId"] = "LA1_9999999999"


def _bad_level(timeline: Any) -> None:
    timeline["info"]["frames"][2]["participantFrames"]["4"]["level"] = 0


def _bad_frame_key(timeline: Any) -> None:
    timeline["info"]["frames"][2]["participantFrames"]["puuid-canario"] = {}


def _no_frames(timeline: Any) -> None:
    timeline["info"]["frames"] = []


def _impossible_assist(timeline: Any) -> None:
    timeline["info"]["frames"][1]["events"] = [
        {"type": "CHAMPION_KILL", "timestamp": 1000, "assistingParticipantIds": [500]}
    ]


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        (_impossible_assist, "esquema"),
        (_missing_player_frame, "frames_incompletos"),
        (_no_frames, "frames_incompletos"),
        (_other_match, "identificadores_incoherentes"),
        (_bad_level, "esquema"),
        (_bad_frame_key, "documento_ilegible"),
    ],
)
def test_timeline_rules(
    data_dir: Path, first_match: str, edit: Edit, change: Callable[[Any], None], rule: str
) -> None:
    edit(RawKind.TIMELINE, first_match, change)

    report = _build(data_dir)

    assert report.invalid == {rule: 1}
    assert "puuid-canario" not in str(_rejected(data_dir)["detail"].iloc[0])


@pytest.mark.parametrize("kind", ["match", "timeline"])
def test_incomplete_and_unreadable(data_dir: Path, first_match: str, kind: str) -> None:
    path = data_dir / "raw" / kind / "la1" / f"{first_match}.json.gz"
    path.write_bytes(b"no es gzip")
    assert _build(data_dir).invalid == {"documento_ilegible": 1}

    path.unlink()
    assert _build(data_dir).discarded == {"falta_match_o_timeline": 1}


def test_too_many_invalid_blocks_the_build(data_dir: Path, first_match: str, edit: Edit) -> None:
    build_clean(data_dir)
    edit(RawKind.MATCH, first_match, _negative_kills)

    with pytest.raises(BuildError, match="1 de 2"):
        build_clean(data_dir)

    assert not (data_dir / "clean" / "_build.json").exists()
    assert (data_dir / "rejected" / "clean.parquet").exists()
    with pytest.raises(CleanNotReadyError):
        connect(data_dir)


def test_missing_static_fails(full_data_dir: Path) -> None:
    (full_data_dir / "static" / "ddragon" / "1624" / "item.json").unlink()

    with pytest.raises(BuildError, match=r"item\.json"):
        build_clean(full_data_dir)


def test_unknown_attack_damage_growth_is_null(full_data_dir: Path) -> None:
    path = full_data_dir / "static" / "ddragon" / "1624" / "champion.json"
    content = json.loads(path.read_text(encoding="utf-8"))
    for champion in content["data"].values():
        champion["stats"]["attackdamageperlevel"] = 0
    path.write_text(json.dumps(content), encoding="utf-8")
    _build(full_data_dir)

    assert _query(
        full_data_dir,
        "SELECT patch_id, count(attack_damage_per_level) FROM clean.champions "
        "GROUP BY ALL ORDER BY ALL",
    ) == [(1622, 25), (1623, 25), (1624, 0)]


def test_stale_partitions_are_removed(data_dir: Path) -> None:
    _build(data_dir)
    old = data_dir / "clean" / "matches" / "platform=la1" / "patch_id=1500" / "data.parquet"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"restos")
    for path in (data_dir / "raw").rglob("LA2_*.json.gz"):
        path.unlink()

    _build(data_dir)

    assert not old.parent.exists()
    assert not list((data_dir / "clean").rglob("platform=la2"))
    assert _query(data_dir, "SELECT DISTINCT platform FROM clean.frames") == [("la1",)]


def test_empty_raw_gives_queryable_empty_tables(tmp_path: Path) -> None:
    report = build_clean(tmp_path)

    assert report.matches_read == 0
    for table in CleanTable:
        assert _query(tmp_path, f"SELECT count(*), count(patch_id) FROM clean.{table.value}") == [
            (0, 0)
        ]


def test_open_file_gives_a_clear_error(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def locked(*_: object) -> None:
        raise PermissionError

    monkeypatch.setattr("os.replace", locked)

    with pytest.raises(FileInUseError, match="ciérralo"):
        build_clean(data_dir)

    assert not (data_dir / "clean" / "_build.json").exists()
