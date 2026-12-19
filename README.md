# SummonersRiftLab

Análisis ML **post-partida** de League of Legends ranked (LAN + LAS).
Curvas de escalado, power spikes, eficiencia de farm y stacks por campeón.

## Estructura
```
packages/      librerías Python (uv workspace)
  schemas/       contratos Pydantic compartidos
  riot_client/   cliente Riot API + rate limiting
  ingestion/     crawler de partidas
  data/          limpieza, validación, Parquet + DuckDB
  features/      curvas, spikes, stacks
  ml/            modelos y evaluación
services/api/  FastAPI
apps/web/      Next.js (fase F5)
infra/         Docker
docs/          plan, ADRs, contexto, coordinación de agentes
.claude/agents/ agentes por dominio
```

## Inicio rápido
Requisitos: [uv](https://docs.astral.sh/uv/), [just](https://github.com/casey/just), Docker, Git.

```bash
just setup                # dependencias + hooks
just check                # lint + tipos + tests
just api                  # http://localhost:8000/health
```

**Riot API key:** no la pongas en un `.env` dentro de la carpeta donde trabajan los agentes.
Las llamadas reales se hacen desde un clon aparte. Sin key, se trabaja con datos sintéticos.

## Roadmap
F0 Setup · F1 Ingesta · F2 Datos/EDA · F3 Modelos · F4 API · F5 Web · F6 Deploy · F7 Producto

## Aviso legal
SummonersRiftLab isn't endorsed by Riot Games and doesn't reflect the views or opinions of
Riot Games or anyone officially involved in producing or managing Riot Games properties.
Riot Games, and all associated properties are trademarks or registered trademarks of
Riot Games, Inc.
