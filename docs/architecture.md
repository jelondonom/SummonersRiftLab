# Arquitectura de SummonersRiftLab

Mapa del sistema. El detalle y el porqué de cada decisión están en `docs/adr/`.

## Flujo de datos

Línea continua: contrato definido. Línea punteada: se define en la ola indicada.

```mermaid
flowchart TD
    subgraph riot["Riot API (solo post-partida)"]
        PLAT["la1 / la2<br/>league-v4"]
        AMER["americas<br/>match-v5, cuota compartida LAN + LAS"]
    end

    subgraph ingesta["Ingesta (agente ingestion)"]
        CLIENT["srl_riot_client<br/>límites, reintentos, errores"]
        CRAWL["srl_ingestion<br/>crawler, redacción de PII"]
        STATE[("state/<br/>SQLite privado")]
    end

    subgraph datos["Datos (agente data)"]
        RAW[("raw/<br/>JSON gzip por documento")]
        QUAR[("quarantine/")]
        DATA["srl_data<br/>limpieza y validación"]
        PARQ[("Parquet + DuckDB<br/>sin PUUID")]
    end

    subgraph modelos["Modelos (agente ml)"]
        FEAT["srl_features<br/>curvas, farm, spikes, stacks"]
        ML["srl_ml<br/>entrenamiento y evaluación"]
        MLFLOW[("MLflow")]
    end

    subgraph producto["Producto"]
        PG[("PostgreSQL<br/>resultados agregados")]
        API["srl_api<br/>FastAPI"]
        WEB["apps/web<br/>Next.js"]
    end

    PLAT --> CLIENT
    AMER --> CLIENT
    CLIENT --> CRAWL
    CRAWL <--> STATE
    CRAWL --> RAW
    CRAWL --> QUAR
    RAW --> DATA
    DATA -. "ola 2" .-> PARQ
    PARQ -. "ola 2" .-> FEAT
    FEAT -. "ola 3" .-> ML
    ML -. "ola 3" .-> MLFLOW
    ML -. "ola 3" .-> PG
    PG -. "ola 3" .-> API
    API -. "ola 4: OpenAPI a tipos TS" .-> WEB
```

`raw/`, `quarantine/` y `state/` cuelgan de la carpeta de datos, `SRL_DATA_DIR` (por defecto, `data/`).

## Dependencias entre paquetes

La flecha significa "importa a". No hay ciclos y no se deben crear.

```mermaid
flowchart LR
    ingestion[srl_ingestion] --> client[srl_riot_client]
    ingestion --> schemas[srl_schemas]
    client --> schemas
    data[srl_data] --> schemas
    features[srl_features] --> data
    ml[srl_ml] --> features
    api[srl_api] --> schemas
```

- `srl_schemas` es la base: no importa ningún otro paquete `srl_*`.
- `srl_ingestion` y `srl_data` no se importan entre sí: se comunican por `raw/`.
- `srl_api` no importa `srl_ml` ni `srl_data`: sirve resultados ya calculados.

## Responsabilidad de cada pieza

| Pieza | Hace | No hace |
|---|---|---|
| `srl_schemas` | Modelos y formato del crudo | Red, disco |
| `srl_riot_client` | Autentica, limita, reintenta, devuelve JSON | Validar modelos, escribir archivos |
| `srl_ingestion` | Decide qué bajar, redacta, guarda, reanuda, verifica | Limpiar, calcular |
| `srl_data` | Valida, limpia, escribe Parquet | Llamar a Riot, escribir en `raw/` |
| `srl_features` | Calcula curvas y variables | Entrenar |
| `srl_ml` | Entrena, evalúa, publica resultados | Servir HTTP |
| `srl_api` | Sirve agregados | Calcular, llamar a Riot |
| `apps/web` | Muestra datos y comparaciones | Dar órdenes al jugador |

## Reglas transversales

- **Solo post-partida.** Ningún componente usa endpoints en vivo.
- **La key solo la conoce `srl_riot_client`**, en el proceso que ejecuta el crawler.
- **El PUUID no pasa de `raw/`, `quarantine/` y `state/`.** Parquet, PostgreSQL, la API y la web no lo
  llevan. Los perfiles individuales exigen opt-in (F7).
- **Sin MMR, ELO ni rankings alternativos.** El tier oficial es solo una etiqueta para segmentar.
- **Los datos no van al repo.** `data/` y `mlruns/` están ignorados por Git.
- **Rutas como parámetro.** Los paquetes reciben la carpeta de datos; solo los puntos de entrada leen
  `SRL_DATA_DIR`.

## Decisiones

| ADR | Tema | Estado |
|---|---|---|
| [0001](adr/0001-monorepo-uv-workspace.md) | Monorepo con uv workspace | aceptado |
| [0002](adr/0002-contratos-ingesta-y-datos.md) | Contratos de ingesta y datos | propuesto |
