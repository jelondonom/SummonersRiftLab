# Diccionario de datos

Fuente de verdad de los modelos: `packages/schemas`. Contratos: ADR 0002 (crudo) y ADR 0003 (Parquet).

Hoy documenta la capa **cruda**. Las tablas de `clean/` se añaden con W2-03.

## Cómo leer las tablas

- **Columna**: nombre en nuestro código (`snake_case`). En el JSON de Riot va en `camelCase`
  (`gold_earned` → `goldEarned`).
- **obligatorio**: si falta, el documento no valida y va a cuarentena.
- **`= x`**: valor cuando Riot omite el campo (omite los números en 0 y los textos vacíos).
- Los campos de Riot que no modelamos se ignoran al leer, pero siguen en el crudo.

## Sobre crudo (`RawRecord`)

Un archivo `<data_dir>/raw/<kind>/<platform>/<key>.json.gz` por respuesta. En `quarantine/`, igual.

| Columna | Tipo | Origen | Descripción | Validación |
|---|---|---|---|---|
| `version` | int | nuestro | versión del sobre | `1` |
| `kind` | texto | nuestro | `league_entries`, `league_apex`, `match`, `timeline` | enum `RawKind` |
| `platform` | texto | nuestro | `la1` (LAN) o `la2` (LAS) | enum `Platform` |
| `key` | texto | nuestro | nombre del archivo: ID de partida o de página | `[A-Za-z0-9_-]+` al armar la ruta |
| `fetched_at` | fecha y hora UTC | nuestro | cuándo se descargó (fecha de ingesta) | exige zona horaria; se convierte a UTC |
| `payload` | JSON | Riot | respuesta sin las claves redactadas | según `kind` |

El **parche** no está en el sobre: sale de `game_version`. La fecha de la foto de league-v4 sale de
`fetched_at`.

## match-v5, detalle (`Match`)

| Columna | Tipo | Origen | Descripción | Validación |
|---|---|---|---|---|
| `metadata.match_id` | texto | match-v5 | ID de la partida (`LA1_…`) | obligatorio |
| `info.platform_id` | texto | match-v5 | `LA1` o `LA2` | obligatorio |
| `info.queue_id` | int | match-v5 | 420 Solo/Duo, 440 Flex | obligatorio |
| `info.game_version` | texto | match-v5 | versión completa; sus dos primeras partes son el parche | obligatorio |
| `info.game_start_timestamp` | int | match-v5 | inicio, epoch en ms | obligatorio |
| `info.game_duration` | int | match-v5 | duración en s | obligatorio |
| `info.end_of_game_result` | texto | match-v5 | cómo terminó | `= nulo` |
| `info.participants` | lista | match-v5 | jugadores | obligatorio; que sean 10 lo revisa la limpieza |

### Participante (`MatchParticipant`)

Todos los valores son **finales** (al terminar la partida).

| Columna | Tipo | Origen | Descripción | Validación |
|---|---|---|---|---|
| `participant_id` | int | match-v5 | 1..10; une con el timeline | obligatorio |
| `puuid` | texto | match-v5 | **dato personal**; une con league-v4. No sale de `raw/` | obligatorio |
| `team_id` | int | match-v5 | 100 o 200 | obligatorio |
| `champion_id` | int | match-v5 | ID del campeón | obligatorio |
| `champion_name` | texto | match-v5 | nombre interno del campeón | obligatorio |
| `win` | bool | match-v5 | ganó | obligatorio |
| `game_ended_in_early_surrender` | bool | match-v5 | marca los remakes | obligatorio |
| `time_played` | int | match-v5 | segundos jugados | obligatorio |
| `champ_level` | int | match-v5 | nivel final | obligatorio |
| `team_position` | texto | match-v5 | `TOP`, `JUNGLE`, `MIDDLE`, `BOTTOM`, `UTILITY` | `= ""` sin rol |
| `champ_experience` | int | match-v5 | experiencia total | `= 0` |
| `kills`, `deaths`, `assists` | int | match-v5 | KDA | `= 0` |
| `gold_earned` | int | match-v5 | oro ganado | `= 0` |
| `total_minions_killed` | int | match-v5 | súbditos asesinados | `= 0` |
| `neutral_minions_killed` | int | match-v5 | monstruos de jungla asesinados | `= 0` |
| `total_damage_dealt_to_champions` | int | match-v5 | daño a campeones | `= 0` |
| `item0` … `item6` | int | match-v5 | ítems al final; 0 es casilla vacía | `= 0` |
| `perks.stat_perks.offense`, `.flex`, `.defense` | int | match-v5 | fragmentos de estadística | `= 0` |
| `perks.styles[].style` | int | match-v5 | árbol de runas | obligatorio dentro del árbol |
| `perks.styles[].description` | texto | match-v5 | `primaryStyle` o `subStyle` | `= ""` |
| `perks.styles[].selections[].perk` | int | match-v5 | runa elegida | obligatorio dentro de la selección |

## match-v5, timeline (`Timeline`)

| Columna | Tipo | Origen | Descripción | Validación |
|---|---|---|---|---|
| `metadata.match_id` | texto | timeline | ID de la partida | obligatorio |
| `info.frame_interval` | int | timeline | ms entre frames (~60 000) | obligatorio |
| `info.frames` | lista | timeline | cortes de la partida | obligatorio |
| `frames[].timestamp` | int | timeline | ms desde el inicio | `= 0` |
| `frames[].participant_frames` | mapa | timeline | clave 1..10 → estado del jugador | `= nulo` |
| `frames[].events` | lista | timeline | eventos del intervalo | `= []` |

### Estado por frame (`ParticipantFrame`)

Valores **acumulados** hasta el frame.

| Columna | Tipo | Origen | Descripción | Validación |
|---|---|---|---|---|
| `participant_id` | int | timeline | 1..10 | obligatorio |
| `level` | int | timeline | nivel | obligatorio |
| `total_gold`, `current_gold` | int | timeline | oro acumulado y sin gastar | `= 0` |
| `xp` | int | timeline | experiencia | `= 0` |
| `minions_killed`, `jungle_minions_killed` | int | timeline | CS por origen | `= 0` |
| `champion_stats.health_max` | int | timeline | vida máxima | obligatorio |
| `champion_stats.ability_power` | int | timeline | AP | `= 0` |
| `champion_stats.armor`, `.magic_resist` | int | timeline | resistencias | `= 0` |
| `champion_stats.attack_damage`, `.attack_speed` | int | timeline | AD y velocidad de ataque | `= 0` |
| `damage_stats.total_damage_done_to_champions` | int | timeline | daño a campeones | `= 0` |

### Evento (`TimelineEvent`)

Modelo plano: lo que no aplica al `type` queda nulo.

| Columna | Tipo | Origen | Descripción | Validación |
|---|---|---|---|---|
| `type` | texto | timeline | tipo de evento; se aceptan tipos nuevos | obligatorio |
| `timestamp` | int | timeline | ms desde el inicio | obligatorio |
| `participant_id` | int | timeline | jugador del evento | `= nulo` |
| `item_id` | int | timeline | ítem comprado, vendido o destruido | `= nulo` |
| `before_id`, `after_id` | int | timeline | ítem antes y después de `ITEM_UNDO` | `= nulo` |
| `level` | int | timeline | nivel alcanzado (`LEVEL_UP`) | `= nulo` |
| `skill_slot`, `level_up_type` | int, texto | timeline | habilidad subida | `= nulo` |
| `killer_id`, `victim_id` | int | timeline | autor y víctima | `= nulo` |
| `assisting_participant_ids` | lista de int | timeline | asistentes | `= nulo` |
| `team_id` | int | timeline | en `BUILDING_KILL` es el **dueño** del edificio | `= nulo` |
| `killer_team_id` | int | timeline | equipo que mató al monstruo | `= nulo` |
| `monster_type`, `monster_sub_type` | texto | timeline | monstruo élite | `= nulo` |
| `building_type`, `tower_type` | texto | timeline | edificio destruido | `= nulo` |

## league-v4 (`LeagueEntry`, `ApexLeague`)

No se modelan puntos de liga, victorias ni derrotas. El elo solo segmenta.

| Columna | Tipo | Origen | Descripción | Validación |
|---|---|---|---|---|
| `LeagueEntry.puuid` | texto | entries | **dato personal** | obligatorio |
| `LeagueEntry.queue_type` | texto | entries | `RANKED_SOLO_5x5` o `RANKED_FLEX_SR` | obligatorio |
| `LeagueEntry.tier`, `.rank` | texto | entries | elo y división | obligatorio |
| `ApexLeague.tier` | texto | ligas apex | `MASTER`, `GRANDMASTER`, `CHALLENGER` | obligatorio |
| `ApexLeague.queue` | texto | ligas apex | cola | obligatorio |
| `ApexLeague.entries[].puuid` | texto | ligas apex | **dato personal** | obligatorio |

## account-v1 (`Account`)

No se guarda en disco en F1.

| Columna | Tipo | Origen | Descripción | Validación |
|---|---|---|---|---|
| `puuid` | texto | account-v1 | **dato personal** | obligatorio |
| `game_name`, `tag_line` | texto | account-v1 | **dato personal** | `= nulo` |

## Privacidad

Se quitan antes de escribir en disco (`redact`, a cualquier profundidad):

- Identidad: `gameName`, `tagLine`, `riotIdGameName`, `riotIdName`, `riotIdTagline`, `summonerId`,
  `summonerName`, `summonerLevel`, `profileIcon`.
- Conducta: `PlayerBehavior`, `causedGameEndFromIGNBSurrender`, `wasPremadeWithIGNBGameEndCauser`,
  `wasPremadeWithSevereTransgressor`, `wasSevereTransgressor`.
- Resultados de liga: `leaguePoints`, `wins`, `losses`. Sin ellos no hay base para un ranking propio.

El crudo **conserva** el PUUID y lo que no modelamos.

El `repr` de los modelos no muestra `puuid`, `game_name`, `tag_line` ni el `payload` del sobre.

El texto de los errores de validación no muestra el valor recibido. `ValidationError.errors()` **sí**:
nunca se registra ni se pega en un PR.

## API y publicación (`srl_schemas.api`, ADR 0004)

Solo agregados. Un campo de más es un error. `srl_ml` publica y `srl_api` responde con los mismos modelos.

| Modelo | Qué es | Validación |
|---|---|---|
| `Segment` | `patch`, `role`, `tier` (`all`, `emerald`, `diamond`, `master_plus`), `platform` (`all`, `la1`, `la2`) | `patch` con forma `16.24` |
| `Sample` | partidas y jugadores distintos del segmento | `games` ≥ 100, `players` ≥ 30 |
| `SegmentInfo` | segmento disponible con su muestra | |
| `Champion` | `champion_id`, `key` (Data Dragon), `name`, `roles` con muestra | |
| `ChampionList`, `ChampionDetail` | lista y ficha de un parche | |
| `CurvePoint` | `minute` y percentiles `p10`, `p25`, `p50`, `p75`, `p90` | `games` ≥ 50, `minute` ≥ 0 |
| `Curve` | curva de un campeón y la de su rol (`baseline`); `metric` es `gold`, `cs`, `xp` o `damage` | al menos un punto en cada una |
| `Spike`, `SpikeList` | cambio observado de probabilidad de victoria tras un ítem o nivel, con intervalo del 95 % | `delta` y límites entre -1 y 1 |
| `Release`, `Meta` | publicaciones disponibles y mínimos vigentes | `release_id` con `[a-z0-9-]{8,40}` |
| `ApiError` | único formato de error: `code`, `message`, `request_id` | enum `ErrorCode` |

Los valores de las curvas son **acumulados** hasta el minuto.
