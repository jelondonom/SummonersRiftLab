# Glosario LoL ↔ datos

| Término | Significado | Fuente en datos |
|---|---|---|
| CS / farm | Súbditos + monstruos asesinados | `minionsKilled + jungleMinionsKilled` por frame |
| CS/min | Farm por minuto | derivado |
| Oro total | Oro acumulado | `totalGold` por frame |
| Escalado | Cómo crece el impacto de un campeón con el tiempo/oro | curvas por minuto |
| Power spike | Momento en que un campeón gana fuerza (ítem, nivel 6/11/16) | `ITEM_PURCHASED`, `LEVEL_UP` |
| Stacks | Contadores que crecen durante la partida | **casi nunca en la API**: inferir |
| Rol | TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY | `teamPosition` en match-v5 |
| Elo / tier | Iron → Challenger | league-v4 |
| Parche | Versión del juego (p. ej. 16.24) | `gameVersion` |

## Campeones con stacks (punto de partida para F1)
Nasus (Q), Veigar (pasiva), Senna (almas), Smolder (Q), Cho'Gath (R), Kindred (marcas),
Thresh (almas), Bard (campanillas), Sion (vida pasiva), Aurelion Sol (polvo estelar).
Ítems con stacks: Mejai's Soulstealer, Heartsteel, Dark Seal.
Tarea del agente ml + ingestion: confirmar qué se puede inferir y documentar límites.
