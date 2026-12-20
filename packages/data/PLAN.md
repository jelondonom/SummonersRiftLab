# Plan de `srl_data` (W2-03)

Sigue el ADR 0003; si este plan y el ADR difieren, manda el ADR. Aquí solo va el **cómo**.

## Objetivo

`raw/` + `static/` → `clean/` en Parquet, sin PUUID, reproducible y consultable con DuckDB.

## Entrega

Implementado en un solo PR (W2-03).

## Módulos

| Módulo | Qué hace |
|---|---|
| `layout.py` | `Stage`, `CleanTable`, `partition_path` |
| `schemas.py` | un `DataFrameSchema` de pandera por tabla: tipos, nulos, rangos y claves |
| `rows.py` | funciones puras: modelos de Riot → filas de cada tabla |
| `rules.py` | reglas `discarded` e `invalid` |
| `static.py` | Data Dragon → `champions` e `items` |
| `elo.py` | foto de league-v4 más cercana (máx. 14 días) |
| `players.py` | sal local y `player_key` (HMAC) |
| `build.py` | orquesta y escribe `BuildReport` y `_build.json` |
| `store.py` | `connect` y `write_features` |
| `testing.py` | `make_raw` y `make_sample` (2 plataformas, 3 parches) |

## Flujo de `build_clean`

1. Borrar `_build.json`.
2. Leer las fotos de league-v4 → `(platform, cola, puuid) → [(fecha, tier)]`.
3. Primera pasada por los `match`: parche y plataforma de cada partida completa (con `timeline`).
4. Comprobar que cada parche tiene sus estáticos; si no, fallar con el nombre del que falta.
5. Por partición (`platform`, `patch_id`): leer por lotes, convertir, validar, apartar partidas
   enteras y escribir en un temporal; `os.replace` al final.
6. Borrar particiones que ya no salen de `raw/`.
7. Si las `invalid` superan el 1 %, fallar sin escribir `_build.json`.
8. Escribir `rejected/clean.parquet` y `_build.json`.

## Detalles que no pueden fallar

- `team_id` en `BUILDING_KILL` se invierte (100 ↔ 200). Con test.
- `is_final` marca el último frame.
- `frame_index` es la posición del frame; `cs` = súbditos + jungla.
- `role` vacío → nulo; no descarta la partida.
- El PUUID no llega a ningún Parquet, informe ni log. Test con un valor canario.
- De `ValidationError` se guarda ruta del campo y tipo de error, nunca el valor.
- Orden fijo de filas y archivos: mismo crudo, mismo resultado.
- Cola → nombre de cola (`420` → `RANKED_SOLO_5x5`, `440` → `RANKED_FLEX_SR`): constante propia.
  `srl_data` no importa el cliente ni la ingesta.

## Pruebas

- Unitarias por regla, con un caso bueno y uno malo.
- `build_clean` de punta a punta sobre un `raw/` sintético en `tmp_path`, dos veces: igual resultado.
- `make_sample` pasa los mismos esquemas que `build_clean`.

## Decidido

- **Runas.** `participants` lleva `perk_ids`, `primary_style`, `sub_style`, `stat_offense`,
  `stat_flex` y `stat_defense`.
- **Seudónimo.** El ADR 0003 pide `player_key`; `packages/ml/PLAN.md` dice que v1 no lo usa. Se sigue
  el ADR.
