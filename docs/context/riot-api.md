# Riot API — Referencia para agentes

> Verifica siempre contra https://developer.riotgames.com/apis antes de implementar un endpoint.

## Enrutamiento
| Servidor | Plataforma (host) | Región (host) |
|---|---|---|
| LAN | `la1.api.riotgames.com` | `americas.api.riotgames.com` |
| LAS | `la2.api.riotgames.com` | `americas.api.riotgames.com` |

- Endpoints de **plataforma**: league-v4, summoner-v4, champion-mastery-v4.
- Endpoints **regionales**: account-v1, match-v5.
- LAN y LAS **comparten** el límite de `americas` en match-v5.

## Límites
| Key | Por segundo | Por 2 min | Notas |
|---|---|---|---|
| Development | 20 | 100 | Expira cada 24 h |
| Personal | 20 | 100 | Sin verificación, sin aumentos |
| Production | Mayor | Mayor | Requiere prototipo + revisión |

- Límites por host/región, más límites por método.
- 429 → respetar `Retry-After`. Leer `X-App-Rate-Limit`, `X-App-Rate-Limit-Count`, `X-Method-Rate-Limit`.
- Cabecera de autenticación: `X-Riot-Token`.

## Endpoints que usamos
| Uso | Endpoint | Host |
|---|---|---|
| Jugadores por tier | `/lol/league/v4/entries/{queue}/{tier}/{division}` | plataforma |
| Master+ | `/lol/league/v4/{master,grandmaster,challenger}leagues/by-queue/{queue}` | plataforma |
| IDs de partidas | `/lol/match/v5/matches/by-puuid/{puuid}/ids?queue=420&start=0&count=100` | regional |
| Detalle | `/lol/match/v5/matches/{matchId}` | regional |
| Timeline | `/lol/match/v5/matches/{matchId}/timeline` | regional |
| Riot ID → PUUID | `/riot/account/v1/accounts/by-riot-id/{gameName}/{tagLine}` | regional |

Colas: `420` Ranked Solo/Duo · `440` Ranked Flex. Queue param en league-v4: `RANKED_SOLO_5x5`.

## Timeline (lo esencial)
- `info.frames[]` cada ~60 000 ms.
- `participantFrames[1..10]`: `totalGold`, `currentGold`, `xp`, `level`, `minionsKilled`,
  `jungleMinionsKilled`, `championStats`, `damageStats`, `position`.
- `events[]`: `ITEM_PURCHASED`, `ITEM_SOLD`, `ITEM_UNDO`, `LEVEL_UP`, `SKILL_LEVEL_UP`,
  `CHAMPION_KILL`, `ELITE_MONSTER_KILL`, `BUILDING_KILL`, `WARD_PLACED`, …

## Datos estáticos
- Versiones: `https://ddragon.leagueoflegends.com/api/versions.json`
- Campeones/ítems por versión: `https://ddragon.leagueoflegends.com/cdn/{version}/data/es_MX/champion.json`

## Coste estimado
2 llamadas por partida (detalle + timeline). Con 100 req/2 min ≈ 25 partidas/min como máximo teórico.
