# H-19 — Revisión del diseño de `forget`

Fecha: 2026-12-22. Revisado: ADR 0003 §5 en `main` (`7faa1fa`, PR #50). Todavía no hay código.

**Veredicto: me vale.** Filtrar por contenido es mejor que lo que propuse en H-19. Ingestion puede programarlo
con las cinco condiciones de abajo. H-19 sigue abierto hasta que el código pase la prueba de aceptación.

## Por qué el cambio es mejor

| Mi propuesta (H-19) | Diseño del ADR | Valoración |
|---|---|---|
| Marcar sus partidas como `skipped` | Filtrar el contenido de lo que se guarda | **El ADR acierta.** La lista de `skipped` permite reidentificar: se piden esas partidas a la API y se ve quién aparece en todas |
| Excluirla solo de las búsquedas futuras | Excluirla también de las partidas de los otros nueve | **El ADR acierta.** La persona sigue jugando, y sus partidas llegan también a través de otros jugadores. Mi propuesta las habría vuelto a guardar |
| Guardar el HMAC con `player_salt` | Sal propia en `forgotten.json` | **Correcto.** `player_salt` se puede perder sin consecuencias; esta sal no |

También está bien resuelto:
- El HMAC se escribe **antes** de borrar: si se corta, la persona ya está excluida.
- El Riot ID se pide por teclado y no se guarda, y `ForgetReport` solo lleva conteos.
- Si `forgotten.json` está dañado, nada arranca. El SQLite se abre en modo exclusivo.
- `PRAGMA secure_delete=ON`. **Comprobado:** sin él, el PUUID seguía dentro del `.sqlite` tras el `DELETE`;
  con él, desaparece del archivo y de sus auxiliares.
- Se busca en todo el texto, también en `quarantine/` y en los documentos rotos.

## Condiciones antes de programarlo

| # | Severidad | Condición | Dueño |
|---|---|---|---|
| C1 | **Media** | El filtro compara **todas** las cadenas del documento, no solo los campos conocidos | ingestion |
| C2 | **Media** | Si `forgotten.json` desaparece, nada arranca | ingestion |
| C3 | **Media** | El cambio de titular de key necesita la lista de personas | architect + usuario |
| C4 | Baja | `build_clean` no puede reconstruir `clean/` a mitad de un `forget` | ingestion + data |
| C5 | Baja | `forgotten.json` no está en `.gitignore` fuera de `/data` | gerente (el hook ya lo frena, en este PR) |

### C1 — El filtro debe mirar todo el documento
- **Problema:** `forget` busca el PUUID en el texto, porque lo tiene. El filtro de `crawl` y `revalidate` solo tiene
  HMAC, así que no puede buscar texto. El ADR no dice cómo compara. Si solo mira `info.participants[].puuid`,
  un documento con el PUUID en otro sitio pasa: `metadata.participants`, un campo nuevo o una clave de mapa.
- **Arreglo:** calcular el HMAC de cada cadena y cada clave del documento que cumpla `[A-Za-z0-9_-]{60,90}`, a
  cualquier profundidad. Una partida tiene unas veinte: el coste es despreciable. Se aplica a `raw/` y a `quarantine/`.

### C2 — Archivo borrado, exclusión perdida
- **Problema:** el ADR cubre un archivo dañado, pero no uno que falta. Si alguien borra `private/` o restaura un
  backup sin él, el crawler vuelve a guardar a la persona sin avisar.
- **Arreglo:** al crear `forgotten.json`, anotar en `state/ingestion.sqlite` cuántas personas hay. Si el SQLite
  dice que hay alguna y el archivo no está, o tiene menos, `crawl` y `revalidate` se detienen.

### C3 — Cambio de titular de key
- **Problema:** con otra key, los PUUID cambian y hay que repetir `forget` por cada persona. Para eso hace falta
  su Riot ID, que el diseño, con razón, no guarda. Hoy ese paso no se podría hacer.
- **Arreglo, sin guardar datos en la carpeta:** el usuario conserva las peticiones de borrado donde llegaron
  (correo o formulario), fuera del repo y de la carpeta de datos. Esa es la lista. El procedimiento del
  cambio de key, en el ADR, dice: repetir `forget` por cada petición **antes** del primer `crawl`.
- **Además:** si un Riot ID ya no existe, avisar al usuario. La persona pudo cambiar de nombre.

### C4 — Carrera con `build_clean`
- **Problema:** `build_clean` no toma el candado del SQLite. Si se ejecuta entre los pasos 2 y 4 de `forget`, rehace
  `clean/` con los datos de la persona.
- **Arreglo:** que `forget` repita el paso 2 al terminar, o que `build_clean` tome el mismo candado. Lo más simple es
  lo primero.

### C5 — `forgotten.json` fuera de `/data`
- Ya existe la regla para `player_salt`, `*.tmp` y `*.sqlite-*` (H-20). Falta `forgotten.json` en `.gitignore`.
  En este PR, el hook `archivos-prohibidos` ya lo frena.

## Límites aceptados
- **Borrado lógico, no forense.** Windows y los SSD pueden conservar bloques de archivos borrados. Se mitiga
  con el cifrado de disco (riesgo ya aceptado en el threat model).
- **Agregados ya publicados.** La persona sigue contada en `published/` hasta la siguiente publicación. Es
  aceptable por el mínimo de muestra del ADR 0004.
- **Quien tenga la carpeta y su PUUID** puede comprobar si está en la lista. No sirve para descubrir a nadie.
- **Petición falsa.** Cualquiera puede pedir el borrado de otra cuenta. El daño es perder datos de una persona,
  no exponerlos. Se acepta.

## Prueba de aceptación (para el PR de ingestion)
Con un PUUID falso de 78 caracteres y el Riot simulado:
- [ ] 🔴 Tras `forget`, el PUUID no aparece en **ningún** archivo de `data_dir`: SQLite y sus auxiliares, `.tmp`,
      `quarantine/` y `clean/`. `forgotten.json` no cuenta, porque solo guarda el HMAC.
- [ ] 🔴 Un `crawl` posterior no guarda ninguna partida suya, tampoco las que llegan por otro jugador.
- [ ] 🔴 Con el PUUID en un sitio raro, como una clave de mapa o un campo nuevo, el documento tampoco se guarda (C1).
- [ ] 🔴 Sin `forgotten.json` después de un `forget`, `crawl` y `revalidate` se detienen (C2).
- [ ] Repetir `forget` con la misma persona da el mismo resultado.
- [ ] Ni el Riot ID ni el PUUID salen en logs, informes ni tracebacks, con logs en DEBUG.
