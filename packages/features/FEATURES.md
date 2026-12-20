# Diccionario de features

- Dueño: `ml` · Entrada: tablas `clean.*` (ADR 0003 §3) · Esquemas: `srl_features/schemas.py`
- Cada función recibe una conexión DuckDB y devuelve un DataFrame ya validado. No escribe en disco.

```python
from srl_features.curves import curves
from srl_features.synthetic import synthetic_clean

con = synthetic_clean(1200)  # con datos reales: srl_data.store.connect(data_dir)
table = curves(con, min_games=100, min_players=30, min_games_per_point=50)
```

Reglas comunes:

- **Sin fugas**: una fila del minuto `t` solo usa frames y eventos hasta `t`. Hay un test que borra el
  futuro y comprueba que nada cambia.
- **Solo minutos completos**: el último frame (`is_final`) no entra.
- **Sin `player_key`**: solo se usa para contar jugadores distintos.
- **Tier**: `emerald`, `diamond` o `master_plus`. Es el elo al hacer la foto, no al jugar.

## `curves` — cuantiles por minuto

Una fila por segmento, métrica y minuto.
Clave: `patch_id`, `platform`, `tier`, `role`, `champion_id`, `metric`, `minute`.

| Columna | Significado |
|---|---|
| `platform`, `tier` | valor concreto o `all` (incluye a quien no tiene tier conocido) |
| `champion_id` | **nulo**: todos los campeones del rol, la referencia |
| `metric` | `gold`, `cs`, `xp` o `damage`, acumulados hasta ese minuto |
| `games` | partidas que **llegaron** a ese minuto |
| `segment_games`, `segment_players` | partidas y jugadores distintos del segmento |
| `p10` … `p90` | cuantiles de la métrica |

Los mínimos de muestra son argumentos obligatorios. Los valores viven en `srl_schemas.api` (ADR 0004),
no aquí.

## `farm_percentiles` — CS frente al rol

Una fila por partida, participante y minuto (10, 15 y 20 por defecto).
Clave: `match_id`, `participant_id`, `minute`.

| Columna | Significado |
|---|---|
| `cs` | súbditos y monstruos hasta ese minuto |
| `cs_percentile` | 0 a 1, dentro del mismo parche, rol, tier y minuto. Los empates comparten valor |
| `reference_rows` | tamaño de ese grupo. Con pocos, el percentil no es fiable |

Deja fuera a los soportes y a quien no tiene rol o tier conocido. Es una tabla interna: solo se publica
agregada por campeón.

## `match_minutes` — estado de la partida

Una fila por partida y minuto, desde el minuto 1. Clave: `match_id`, `minute`.

| Columna | Significado |
|---|---|
| `gold_diff`, `xp_diff`, `cs_diff` | azul menos rojo en ese minuto |
| `kills_diff` | asesinatos. Una ejecución no suma a nadie |
| `towers_diff`, `inhibitors_diff` | estructuras destruidas |
| `dragons_diff`, `elders_diff`, `barons_diff` | monstruos. El dragón anciano va aparte |
| `blue_win` | **objetivo**, no variable |
| `weight` | 1 / minutos de la partida. Solo para ponderar: **no es variable**, revela la duración |

## `spike_events` — momentos clave

Una fila por participante y momento. Clave: `match_id`, `participant_id`, `kind`, `ref_id`.

| Columna | Significado |
|---|---|
| `kind`, `ref_id` | `item` con el id del ítem, o `level` con 6, 11 o 16 |
| `timestamp_ms` | primera vez que ocurrió. Las compras deshechas no cuentan |
| `minute_before` | último minuto completo **anterior**. De ahí salen las variables para comparar |

**Ítem completo**: tiene receta, cuesta 2000 de oro o más y está en la Grieta. Comprobado con Data Dragon
16.24.1. Deja fuera botas e ítems de soporte. También las transformaciones, como Muramana, que no se compran.

## Calidad

`quality.coverage` cuenta partidas y jugadores por segmento. `quality.anomalies` cuenta partidas que
incumplen cada comprobación.

## Datos sintéticos

`synthetic_clean` inventa partidas con las tablas del ADR 0003. Campeones e ítems son ficticios, a
propósito: nadie debe confundir sus cifras con el juego real. Incluye tres parches, porque el split
temporal necesita tres, y una señal conocida que los tests comprueban. Es más rápido que
`srl_data.testing.make_sample`, que en cambio pasa por la limpieza real y trae todas las columnas.

Solo lleva las columnas que se usan. Faltan las runas, las estadísticas base y los valores planos de los
ítems: para eso, `make_sample`.
