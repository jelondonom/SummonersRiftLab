# W2-03 y W2-05 — Revisión de la limpieza y del crawler

Fecha: 2026-12-20. Revisado: `main` en `2c70fde`, con los PR #35 (crawler) y #37 (limpieza) ya fusionados.

**Veredicto: sin hallazgos críticos ni altos en el código.** Uno medio y tres bajos. Ninguno bloquea el
piloto. Lo que sí lo bloquea es anterior: **H-01**, hasta que la key viva solo en un clon aparte (K-01).

## Respuestas

| Pregunta | Respuesta |
|---|---|
| ¿`clean/` tiene PUUID? | **No.** Ni PUUID, ni nombres, ni la sal, ni la key. Tampoco `rejected/` |
| ¿Cómo se genera `player_key`? | HMAC-SHA256 del PUUID con una sal local de 32 bytes (`secrets`), cortado a 16 hexadecimales (64 bits) |
| ¿Es seguro? | **Sí.** Sin la sal no se puede calcular a partir del PUUID. Con 100 000 jugadores, la probabilidad de un choque es de 1 entre 3 700 millones |
| ¿Es anónimo? | **No.** `match_id` es público: con él y la API se vuelve a saber quién jugó. `clean/` no se comparte (ADR 0003 §5) |
| ¿Qué se registra en logs? | Método, código de estado, conteos y rutas con nombres de campo conocidos. Sin PUUID, nombres, IDs de partida ni key |

## Cómo se comprobó

Datos inventados, sin red y sin key real. Se ejecutó la cadena completa: `crawl` → `static` → `verify` →
`revalidate` → `build_clean`. Los jugadores llevaban un PUUID falso de 78 caracteres, nombre, señales de
conducta y puntos de liga.

- **20 casos, cada uno con logs normales y en DEBUG:** sin fallo, PUUID con otro tipo, PUUID como clave de un
  mapa, versión o plataforma con un nombre, campo nuevo, evento desconocido, valor fuera de rango, entrada de
  league rota, IDs de partida maliciosos, red caída, 403, 404, 500, JSON ilegible, disco lleno y otros.
- **Qué se buscó:** PUUID, nombres, conducta, liga, key, sal y `sha256(PUUID)` sin sal.
- **Dónde:** toda la salida del proceso, y filas, esquema y metadatos de cada Parquet de `clean/` y `rejected/`.
- **Control:** la misma búsqueda sí encuentra los PUUID en `raw/`, donde deben estar.

| Punto | Resultado |
|---|---|
| Nombres, conducta y liga se borran antes de tocar disco, también en `quarantine/` | ✅ |
| `player_key` coincide con el HMAC calculado aparte (120 filas, 35 jugadores) | ✅ |
| 403: para en la primera respuesta y sale con código 2 | ✅ |
| Un ID como `../../…` o con salto de línea no llega a una ruta | ✅ |
| Data Dragon: cliente sin key, versión validada antes de ir a la URL | ✅ lectura |
| Un segundo proceso no arranca (candado de SQLite) | ✅ tests |
| DuckDB: nombres de una lista cerrada, rutas escapadas | ✅ lectura |
| `just check` en `main` | ✅ 538 tests, 6 omitidos, cobertura 99 % |

## Hallazgos nuevos

| ID | Severidad | Hallazgo | Dueño | Cuándo |
|---|---|---|---|---|
| H-18 | Baja | El informe de `verify` puede mostrar texto que envía Riot | ingestion | **resuelto** (`a247c06`, [comprobado](W3-08-zap-trivy.md#h-18-y-h-21)) |
| H-19 | **Media** | Borrar a una persona no es definitivo: el crawler la vuelve a descargar ([diseño revisado](H-19-forget-revision.md)) | architect → ingestion + data | antes de la primera petición de borrado y del producto público |
| H-20 | Baja | La sal y los temporales no están ignorados fuera de `/data` | gerente | con el próximo PR de coordinación |
| H-21 | Baja | Un texto mal formado de Riot deja el crawler sin poder avanzar | ingestion | **resuelto** (`a247c06`, [comprobado](W3-08-zap-trivy.md#h-18-y-h-21)); queda H-22 |

### H-18 — Texto de Riot en el informe de `verify`
- **Evidencia:** `unmodeled_keys` muestra cualquier clave que parezca un nombre de campo: con
  `{"nuevoCampo": {"NombreCanario": 1}}` sale `nuevoCampo.NombreCanario`. Un PUUID se oculta si lleva guion o
  pasa de 64 caracteres. `by_segment` usa el `platformId` del documento, que es texto libre.
- **Impacto:** el código dice que el informe "se puede pegar en un PR", y el repo es público. Solo pasa si
  Riot usa un nombre de jugador como clave; no se conoce ningún caso.
- **Arreglo:** en `by_segment`, usar la plataforma de la carpeta. Cambiar el comentario: una persona lee
  `unmodeled_keys` antes de pegarlo. **En el piloto:** pegar solo los conteos.

### H-19 — El borrado de una persona no es definitivo
- **Evidencia:** el ADR 0003 §5 dice "se borran sus partidas de `raw/` y se reconstruye". Al hacerlo con un
  jugador de prueba, la siguiente ejecución de `crawl` recuperó **3 de 3** partidas. Además, su PUUID seguía
  en `raw/league_entries/` y en `state/ingestion.sqlite`.
- **Impacto:** el usuario ya decidió borrar "a petición". Hoy esa promesa no se cumpliría. También quedan
  copias derivadas en `features/`, hasta que se recalculen.
- **Arreglo:** una orden `forget` que, en un solo paso:
  1. borre `match` y `timeline` de `raw/` y `quarantine/`, y marque esos IDs como `skipped` (el crawler ya
     respeta ese estado);
  2. quite a la persona de las fotos de league y de `player_scan`;
  3. guarde solo el HMAC de su PUUID para excluirla de búsquedas futuras;
  4. reconstruya `clean/` y borre `features/`.
- **Mientras tanto:** si alguien lo pide, no se vuelve a ejecutar el crawler sin avisar a security.

### H-20 — Sal y temporales fuera de `/data`
- **Evidencia:** sin `SRL_DATA_DIR`, la carpeta es `data/` **desde donde se lanza el comando**, no la raíz del
  repo como dicen el ADR 0002 y `.env.example`. Lanzado desde `packages/ingestion/`, Git no ignora
  `private/player_salt`, `*.json.gz.tmp`, `*.parquet.tmp` ni `*.sqlite-journal`.
- **Además:** `.env.example` sugiere poner `SRL_DATA_DIR` en el `.env`, pero el crawler solo la lee del entorno.
  Quien lo haga guardará en otra carpeta sin darse cuenta.
- **Impacto:** un `git add .` podría preparar la sal o un temporal con PUUID.
- **Arreglo:** el hook `archivos-prohibidos` ya los frena (en este PR). Falta añadir `player_salt`, `*.tmp` y
  `*.sqlite-*` a `.gitignore`, y corregir el comentario de `.env.example`.
- **En el piloto:** definir `$env:SRL_DATA_DIR` con una ruta absoluta.

### H-21 — Texto mal formado detiene el crawler
- **Evidencia:** con un carácter Unicode suelto (`\ud800`) en una partida, `build_blob` lanza
  `PydanticSerializationError`. Nadie la captura y la partida sigue pendiente: tres ejecuciones seguidas
  terminaron en el mismo punto. El traceback no muestra datos.
- **Impacto:** una sola partida puede frenar la descarga. Es poco probable: los nombres se borran antes.
- **Arreglo:** capturarla al guardar, marcar la partida como `skipped` con un motivo fijo y seguir.

## Hallazgos anteriores comprobados

| ID | Resultado |
|---|---|
| H-06, H-07 | **Resueltos.** Fusionados, y el crawler los respeta en los 20 casos |
| H-11 | `unmodeled_keys` ya existe. Se cierra al revisar esa lista en el piloto |
| H-12 | **Resuelto.** Patrones en `.gitignore` y plazo decidido. Lo que falta pasa a H-19 y H-20 |
| H-13, H-14, H-15 | **Resueltos.** Rango de `uv`, job de la imagen de la API e `ignore` de saltos mayores |
| H-16, H-17 | **Resueltos.** `repr` sin datos; una key mal copiada falla sin mostrarse |
| H-01 | **Abierto y bloquea el piloto.** Lo cierra K-01 (clon aparte) |
| H-08 | Abierto. `clean/` ya existe: `ml` debe usar solo esa carpeta, nunca `raw/` ni `private/` |

## Antes de lanzar el piloto
- [ ] 🔴 La key está solo en el clon aparte, no en el repo ni en los worktrees (H-01, K-01).
- [ ] 🔴 `SRL_DATA_DIR` apunta a una ruta absoluta fuera del repo (H-20).
- [ ] 🔴 Límite puesto: `--max-matches 200`.
- [ ] Al terminar, leer `unmodeled_keys` antes de pegarlo (H-11, H-18). Si hay un campo personal, se añade a
      `REDACTED_KEYS` y se borra lo descargado: `raw/` no se vuelve a redactar solo.
- [ ] Los agentes reciben una copia de `clean/` y `static/`. Nunca `raw/`, `state/`, `quarantine/` ni `private/`.

## No cubierto
- Respuestas reales de Riot: llegan con el piloto.
- `monster_type`, `building_type` y similares son texto libre de Riot y pasan a `clean/`. Hoy son constantes
  del juego. Una regla `[A-Z_0-9]+` en el esquema lo aseguraría; es opcional.
- `srl_features` y los notebooks (W2-04).
