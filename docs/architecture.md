# Arquitectura de SummonersRiftLab

Mapa del sistema. El detalle y el porqué de cada decisión están en `docs/adr/`.

## Flujo de datos

Línea continua: pasan datos. Línea punteada: pasa un contrato, no datos.

```mermaid
flowchart TD
    subgraph riot["Riot API (solo post-partida)"]
        PLAT["la1 / la2<br/>league-v4"]
        AMER["americas<br/>match-v5, cuota compartida LAN + LAS"]
    end
    DD["Data Dragon<br/>público, sin key"]

    subgraph ingesta["Ingesta (agente ingestion)"]
        CLIENT["srl_riot_client<br/>límites, reintentos, errores"]
        CRAWL["srl_ingestion<br/>crawler, redacción de PII"]
        STATIC["srl_ingestion<br/>fetch_static"]
        STATE[("state/<br/>SQLite privado")]
    end

    subgraph datos["Datos (agente data)"]
        RAW[("raw/<br/>JSON gzip por documento")]
        QUAR[("quarantine/")]
        DDRAW[("static/ddragon/")]
        DATA["srl_data<br/>limpieza y validación"]
        CLEAN[("clean/<br/>Parquet sin PUUID")]
    end

    subgraph modelos["Modelos (agente ml)"]
        FEAT["srl_features<br/>curvas, farm, spikes, stacks"]
        FEATP[("features/<br/>Parquet")]
        ML["srl_ml<br/>entrenamiento y evaluación"]
        MLFLOW[("MLflow")]
        REP[("reports/<br/>.xlsx para personas")]
        PUB[("published/<br/>agregados por parche")]
    end

    subgraph producto["Producto"]
        LOAD["srl_api.loader<br/>cargador, a mano"]
        PG[("PostgreSQL<br/>resultados agregados")]
        API["srl_api<br/>FastAPI, solo lectura"]
        WEB["apps/web<br/>Next.js"]
    end

    PLAT --> CLIENT
    AMER --> CLIENT
    CLIENT --> CRAWL
    CRAWL <--> STATE
    CRAWL --> RAW
    CRAWL --> QUAR
    QUAR -->|"revalidate, sin red"| RAW
    DD --> STATIC
    STATIC --> DDRAW
    RAW --> DATA
    DDRAW --> DATA
    DATA --> CLEAN
    CLEAN --> FEAT
    FEAT --> FEATP
    CLEAN --> ML
    FEATP --> ML
    ML --> MLFLOW
    ML -->|"notebooks"| REP
    ML --> PUB
    PUB --> LOAD
    LOAD --> PG
    PG --> API
    API --> WEB
    API -. "OpenAPI a tipos TS" .-> WEB
```

## Carpeta de datos

Todo cuelga de `SRL_DATA_DIR` (por defecto, `data/`). Cada carpeta tiene un solo dueño que escribe.

| Carpeta | Escribe | Contenido | PUUID | Definida en |
|---|---|---|---|---|
| `raw/`, `quarantine/` | `srl_ingestion` | JSON de Riot por documento | sí | ADR 0002 |
| `state/` | `srl_ingestion` | SQLite del crawler | sí | ADR 0002 |
| `static/ddragon/` | `srl_ingestion` | Campeones, ítems y runas por parche | no | ADR 0003 |
| `private/player_salt` | `srl_data` | Sal del seudónimo | no | ADR 0003 |
| `private/forgotten.json` | `srl_ingestion` | Personas excluidas, como HMAC | no, seudónimo | ADR 0003 |
| `clean/`, `rejected/` | `srl_data` | Parquet por plataforma y parche | no, seudónimo | ADR 0003 |
| `features/` | `srl_features` | Variables para modelos | no, seudónimo | ADR 0003 |
| `reports/` | notebooks de `ml` | `.xlsx` con agregados | no | ADR 0003 |
| `published/` | `srl_ml` | Resultados listos para la API | no | ADR 0004 |

DuckDB no guarda nada: consulta los Parquet desde memoria.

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
    ml --> schemas
    api[srl_api] --> schemas
```

- `srl_schemas` es la base: no importa ningún otro paquete `srl_*`.
- `srl_ingestion` y `srl_data` no se importan entre sí: se comunican por `raw/`.
- `srl_api` no importa `srl_ml` ni `srl_data`: sirve resultados ya calculados. Con `srl_ml` se comunica
  por `published/`, con los modelos de `srl_schemas.api`.
- `apps/web` no importa Python: sus tipos se generan desde el OpenAPI.

## Responsabilidad de cada pieza

| Pieza | Hace | No hace |
|---|---|---|
| `srl_schemas` | Modelos de Riot y de la API, formato del crudo | Red, disco |
| `srl_riot_client` | Autentica, limita, reintenta, devuelve JSON | Validar modelos, escribir archivos |
| `srl_ingestion` | Decide qué bajar, redacta, guarda, reanuda, revalida, verifica. Descarga Data Dragon | Limpiar, calcular |
| `srl_data` | Valida, limpia, seudonimiza, escribe Parquet | Llamar a Riot, escribir en `raw/` |
| `srl_features` | Calcula curvas y variables | Entrenar |
| `srl_ml` | Entrena, evalúa, deja resultados en `published/` | Servir HTTP, escribir en PostgreSQL |
| `srl_api` | Carga `published/` en PostgreSQL y sirve agregados | Calcular, llamar a Riot |
| `apps/web` | Muestra datos y comparaciones | Dar órdenes al jugador |

## Reglas transversales

- **Solo post-partida.** Ningún componente usa endpoints en vivo.
- **La key solo la conoce `srl_riot_client`**, en el proceso que ejecuta el crawler.
- **El PUUID no pasa de `raw/`, `quarantine/` y `state/`.** Parquet, PostgreSQL, la API y la web no lo
  llevan. Los perfiles individuales exigen opt-in (F7).
- **`clean/` es seudónimo, no anónimo.** `match_id` y `player_key` no llegan a `reports/`, `published/`,
  PostgreSQL, la API ni la web.
- **Borrar a una persona es definitivo.** `forget` elimina sus datos y el crawler no los vuelve a guardar
  (ADR 0003 §5).
- **Sin muestra suficiente no se publica.** Los mínimos están en el ADR 0004 §4.
- **Sin MMR, ELO ni rankings alternativos.** El tier oficial es solo una etiqueta para segmentar.
- **Los datos no van al repo.** `data/` y `mlruns/` están ignorados por Git.
- **Rutas como parámetro.** Los paquetes reciben la carpeta de datos; solo los puntos de entrada leen
  `SRL_DATA_DIR`.

## Decisiones

| ADR | Tema | Estado |
|---|---|---|
| [0001](adr/0001-monorepo-uv-workspace.md) | Monorepo con uv workspace | aceptado |
| [0002](adr/0002-contratos-ingesta-y-datos.md) | Contratos de ingesta y datos | aceptado, enmendado |
| [0003](adr/0003-almacenamiento.md) | Almacenamiento: Parquet, DuckDB y etapas | aceptado, enmendado |
| [0004](adr/0004-contrato-api.md) | Contrato de la API pública | aceptado |
