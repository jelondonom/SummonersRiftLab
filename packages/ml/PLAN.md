# Plan de EDA y modelos

- Tarea: W2-02 · Dueño: `ml` · Fecha: 2026-12-19
- Base: `docs/plan-maestro.md` §6 y `docs/adr/0002-contratos-ingesta-y-datos.md`.
  Tablas: `docs/adr/0003-almacenamiento.md` §3. Si cambian, se revisan las secciones 2 y 4.
- Estado (W3-05): features, EDA y publicación listos con datos sintéticos. Falta repetir con datos reales.

## 1. Reglas que no se negocian

- Solo post-partida. Los resultados describen lo que pasó; no dicen qué hacer.
- Split temporal por parche, siempre. Nunca aleatorio.
- Baseline primero. Un modelo complejo entra solo si lo mejora.
- Solo agregados por campeón, rol, elo y parche. Ninguna función recibe un PUUID.
- El tier oficial segmenta. No se crea ninguna puntuación de jugador ni se estima MMR.
- Toda cifra va con su número de partidas. Con muestra insuficiente no se publica.

## 2. Datos que necesito

### 2.1 De `data`

Son necesidades, no un contrato. Los nombres y el layout los fija el ADR de almacenamiento.

| Tabla | Una fila por | Columnas |
|---|---|---|
| partidas | partida | clave de partida, plataforma, cola, parche, duración, equipo ganador |
| participantes | partida × participante | clave, participante (1–10), equipo, campeón, rol, tier, victoria, nivel final, ítems finales, **runas** |
| frames | partida × participante × frame | clave, participante, `timestamp`, oro total y actual, XP, nivel, CS de línea y de jungla, daño a campeones, `championStats` |
| eventos | evento | clave, `timestamp`, tipo y los campos de `TimelineEvent` |

Condiciones:

- **Parche como dos enteros** (o `Patch`), no como texto: `"16.10" < "16.9"`.
- **Sin remakes.** Las filas con rol vacío van marcadas, no borradas.
- **Valores crudos y acumulados.** Los "por minuto" se calculan en `srl_features`.
- **El último frame va marcado.** Coincide con el final de la partida, no con un minuto exacto, y
  distorsiona cualquier tasa.
- **`ITEM_DESTROYED` incluido** junto a compra, venta y deshacer. Sin él no se puede saber qué ítems
  tenía alguien en cada minuto.
- **Tier con la fecha de la foto**, porque es el elo al hacer la foto, no al jugar.
- **Sin seudónimo de jugador.** En v1 basta la clave de partida. Coste: no se corrige que un mismo
  jugador aparezca en varias partidas.

**Hueco detectado: las runas.** El spike resta las runas, pero `MatchParticipant` (ADR 0002 §2) no
modela `perks`. El crudo sí las conserva, así que no hay que descargar de nuevo. Hace falta añadir
runas elegidas y fragmentos (`statPerks`) a `srl_schemas`.

### 2.2 De la ingesta

| Necesidad | Motivo |
|---|---|
| **Al menos 3 parches** | Uno para train, uno para validación y uno para test. Con menos no hay split temporal |
| Reparto parecido entre parches | Un test pequeño no distingue modelos. Orientativo: ≥ 4 000 partidas por parche |
| Parches de la misma temporada | Un cambio de temporada altera el juego entero. Mezclarlo confunde deriva con error del modelo |
| ~2 000 partidas de un solo parche, pronto | Muestra del spike de stacks |

Propuesta: **16.22, 16.23 y 16.24**. Son los tres últimos en Data Dragon a 2026-12-19.

### 2.3 De Data Dragon

Público y sin key. Se usa la versión con el mismo `major.minor` que la partida (`16.24.1` → 16.24) y
se guarda en la carpeta de datos, nunca en el repo.

| Archivo | Uso | Límite comprobado en 16.24.1 |
|---|---|---|
| `champion.json` | Estadística base y crecimiento por nivel | — |
| `item.json` | AP, AD, vida y armadura de cada ítem | `stats` coincide con la descripción en los ítems del mapa 11, salvo una variante de Redemption (323107). No incluye los efectos de pasivas |
| `runesReforged.json` | Nombre e ID de runas | **Los valores solo vienen en texto.** Harán falta a mano, por parche. Tampoco trae los fragmentos |

Lo descarga `ingestion` (ADR 0003 §6).

## 3. EDA

Un notebook, `notebooks/01_eda.ipynb`. Imports en la celda 0.2, ruta por `SRL_DATA_DIR`, tablas a
`.xlsx` en la carpeta de datos. La lógica reutilizable vive en `srl_features` con tests.

El EDA que decide modelos usa **solo los parches de train y validación**. Del parche de test se miran
únicamente conteos y calidad.

| # | Pregunta | Salida |
|---|---|---|
| E1 | ¿Cuántas partidas hay por parche, servidor, cola, rol y tier? | Tabla de cobertura; qué celdas tienen muestra |
| E2 | ¿Los datos cuadran? Acumulados que bajan, frames que faltan, eventos fuera de la partida | Tabla de anomalías para `data` |
| E3 | ¿Cómo crecen oro, CS, XP y daño por minuto, por rol? | Curvas con mediana y percentiles 10–90 |
| E4 | ¿Cuánto cambian por campeón, tier, servidor y cola? | Qué segmentos se pueden unir |
| E5 | ¿Cuánto cambian entre parches? | Deriva esperable en el test |
| E6 | ¿Cuánto sesga la duración? | Curvas de todas las partidas vs solo las que superan el minuto 30 |
| E7 | ¿Qué diferencias de equipo acompañan a la victoria en cada minuto? | Variables candidatas para win probability |

**Sesgo de supervivencia (E6).** En el minuto 35 solo quedan partidas largas. Cada curva muestra su
número de partidas por minuto y se corta donde la muestra no alcanza.

**Tamaño esperado.** 20 000 partidas son 200 000 filas de participante. Entre 173 campeones salen unas
1 150 por campeón; entre 3 parches y 3 grupos de tier, unas **130 por celda**, y los campeones poco
jugados tendrán muchas menos. Por eso:

- Tiers agrupados en Emerald, Diamond y Master+ (la descarga empieza en Emerald).
- Mínimo propuesto: 100 partidas por celda. Si no llega, se unen tiers; si aún no llega, no se publica.
- Modelos que comparten información entre campeones, no uno aislado por celda.

## 4. Spike de stacks (ADR 0002 §8)

`notebooks/02_spike_stacks.ipynb`. Un notebook y un PR. El ADR con los veredictos lo escribe
`architect` con estos resultados.

### 4.1 Método

`residuo = observado − base por nivel − ítems − runas`

1. Un parche, sin remakes, sin el último frame parcial.
2. Reconstruir el inventario por frame y comprobarlo contra los ítems finales. Si no cuadra, la
   partida se excluye y se cuenta.
3. Calcular la base por nivel. Validar la fórmula de crecimiento en los frames iniciales de los
   controles, donde casi no hay otras fuentes.
4. Restar ítems y runas. Los multiplicadores van aparte: en 16.24.1 Rabadon sube el AP **total** un
   30 %, así que primero se divide y luego se resta.
5. Medir el residuo en los controles. Si ahí no es ~0, el método falla para esa estadística.
6. Aplicar los tres criterios del ADR a cada caso del grupo A.
7. En el grupo B, medir solo la relación con CS, tiempo y asesinatos.

Los frames de una partida no son independientes. Se resume primero por partida y después entre partidas.

### 4.2 Casos

| Grupo | Casos | Estadística |
|---|---|---|
| A | Veigar, Dark Seal, Mejai's | AP |
| A | Cho'Gath, Sion, Heartsteel | Vida máxima |
| A | Thresh | Armadura y AP |
| A | Senna | AD |
| B | Nasus, Smolder, Aurelion Sol, Kindred, Bard | Ninguna visible |

Controles candidatos, por confirmar en el parche: Lux, Orianna y Annie (AP); Ashe, Caitlyn y Lux
(vida); Ashe, Caitlyn y Ezreal (armadura y AD).

### 4.3 Qué puede ensuciar el residuo

| Fuente | Afecta a | Tratamiento |
|---|---|---|
| Runas que también acumulan vida (Overgrowth, Grasp of the Undying) | Cho'Gath, Sion, Heartsteel | Excluir esas partidas; su valor no es observable |
| Gathering Storm, Conditioning | AP, AD, armadura | Restar según el minuto |
| Conqueror, Absolute Focus, elixires, Barón | AP, AD, vida | Temporales: excluir partidas o frames afectados |
| Dragones | Según el tipo | Restar con los eventos de monstruos, o excluir si no hay valor fiable |
| Heartsteel en Cho'Gath o Sion | Vida | Dos contadores en una misma cifra: excluir |
| Redondeo a enteros | Todas | Tolerancia de 1 unidad |

Pasar de "AP extra" a "número de stacks" exige el valor por stack. No está como dato en Data Dragon
para los campeones; saldrá de las notas del parche, con su fuente.

**Comprobación extra.** Dark Seal y Mejai's tienen tope conocido (en 16.24.1: 10 stacks de 4 AP y 25
de 5 AP). Un residuo por encima de ese tope delata una fuente sin restar.

### 4.4 Riesgos

- **Muestra justa.** 30 partidas de 2 000 exigen que el campeón aparezca en el 1,5 % de ellas, antes
  de excluir nada. Algún caso puede acabar en "muestra insuficiente". Salida: ampliar con más partidas
  **del mismo parche** cuando avance la descarga.
- **Criterio 1 del ADR con AP.** Un error relativo no está definido cuando la estadística vale 0.
  Resuelto: ver sección 9.

## 5. Modelos

| # | Modelo | Baseline | Candidato | Métrica principal |
|---|---|---|---|---|
| 1 | Curva de escalado | Cuantiles empíricos por minuto y rol | Regresión por cuantiles con splines | Pinball loss y cobertura |
| 2 | Power spikes | Diferencia simple antes/después | Comparación emparejada | Diferencia con IC 95 % |
| 3 | Eficiencia de farm | Percentil empírico | Cuantiles del modelo 1 aplicados a CS | Cobertura por percentil |
| 4 | Stacks | CS y tiempo | Stacks estimados, solo casos inferibles | Mejora sobre el baseline |
| 5 | Win probability | Tasa base; después, logística con oro | LightGBM | Brier por minuto |
| 6 | Arquetipos | Grupos por rol | K-means sobre curvas | Estabilidad |

Orden: 1 → 3 → 5 → 2 → 6. El 4 depende del spike.

### 5.1 Curva de escalado

- **Objetivo**: cuantiles 10, 25, 50, 75 y 90 de oro, CS, XP y daño en cada minuto.
- **Entradas**: minuto, campeón, rol, grupo de tier. El parche separa los datos; no es una variable,
  porque el modelo no conoce los futuros.
- **Cobertura**: cerca del 80 % de los casos del test debe caer entre los cuantiles 10 y 90.
- **GAM**: solo si los splines no bastan. Se prefiere `statsmodels`, que ya cubre la regresión por
  cuantiles, antes que sumar pyGAM.
- **Límite**: describe partidas que llegaron a ese minuto, no el potencial del campeón.

### 5.2 Power spikes

- **Pregunta**: tras completar un ítem o llegar a nivel 6, 11 o 16, ¿qué cambia en los minutos siguientes?
- **Trampa**: quien completa antes un ítem suele ir ganando. Comparar sin más mide la ventaja, no el spike.
- **Método**: emparejar con partidas del mismo campeón, rol y minuto, con una win probability previa
  similar y que aún no tienen el ítem. Comparar cambio de oro y de win probability.
- **Versión actual** (`srl_ml.spike_effects`): victorias reales menos las esperadas en el minuto anterior.
  Lo esperado sale de una regresión logística entrenada solo con parches anteriores. Descuenta la ventaja
  del equipo, pero no empareja por campeón ni rol: eso queda para los datos reales.
- **Control**: en datos sintéticos sin ningún efecto, el IC del 95 % incluye el 0 en el 94,9 % de los casos.
- **Muchas comparaciones**: con cientos de momentos, 1 de cada 20 saldrá "significativo" por azar.
- **Orden temporal**: las variables de emparejamiento salen del frame **anterior** al evento.
- **Cómo se cuenta**: asociación, no causa. "Suele ganar X", nunca "compra X".

### 5.3 Eficiencia de farm

- CS de la partida frente al percentil esperado de su rol, grupo de tier y minuto.
- Jungla separada: otra fuente de CS. Soporte fuera: su CS no mide farm.
- Se publica la distribución por campeón. Comparar a un jugador concreto espera al opt-in (F7).

### 5.4 Stacks

Solo los casos con veredicto "inferible", con el nombre "stacks estimados" y su error. Los indirectos
usan CS o tiempo con su propio nombre.

### 5.5 Win probability

- **Fila**: una por partida y minuto, desde el lado azul. Dos filas espejo duplicarían la muestra.
- **Entradas**: diferencias de oro, XP, CS, asesinatos, torres y monstruos hasta ese minuto, y el minuto.
- **Peso al entrenar**: 1 / filas de la partida, para que las largas no dominen.
- **Uso**: solo análisis de partidas terminadas. No se sirve ningún cálculo para partidas en curso.

Fugas que se evitan:

| Fuga | Prevención |
|---|---|
| Datos finales de la partida | Solo eventos con `timestamp` ≤ el del frame |
| Duración total o "queda poco" | No es variable; se excluye el último frame |
| Tier de una foto posterior a la partida | No es variable; solo segmenta informes |
| Tasa de victoria por campeón | Si se usa, se calcula solo con parches de train |
| Calibrador ajustado con el test | Se ajusta en validación |

### 5.6 Arquetipos

- **Entradas**: forma de la curva de cada campeón y rol (pendientes temprana y tardía, reparto de daño).
- **Número de grupos**: por silhouette y por estabilidad entre remuestreos y entre parches.
- **Salida**: grupos con nombre descriptivo. No es una tier list ni ordena campeones.

## 6. Evaluación

### 6.1 Utilidades ya disponibles

| Función | Módulo | Qué hace |
|---|---|---|
| `temporal_split` | `srl_ml.split` | Últimos parches a test, anteriores a validación, resto a train |
| `brier_score` | `srl_ml.metrics` | Error cuadrático medio de la probabilidad |
| `calibration_table` | `srl_ml.metrics` | Predicho vs ocurrido, por tramos |
| `expected_calibration_error` | `srl_ml.metrics` | Resumen de la tabla en una cifra |

Son Python puro, sin dependencias. `temporal_split` acepta cualquier clave ordenable; cuando exista
`Patch`, funcionará sin cambios. AUC y pinball loss vendrán de scikit-learn.

### 6.2 Protocolo

1. `temporal_split` por parche: train → validación → test.
2. Elegir variables, parámetros y calibrador con train y validación.
3. Mirar el test **una sola vez**, con todo decidido.
4. Informar Brier, AUC y calibración, junto al baseline.

- **Por minuto**: métricas en los minutos 5, 10, 15, 20, 25 y 30. Así cada partida cuenta una vez por
  corte. La cifra de resumen es la media de esos cortes.
- **Incertidumbre**: bootstrap **por partida**, no por fila.
- **Por segmento**: servidor, cola y grupo de tier, para detectar fallos que la media esconde.
- **Regla de entrada**: un candidato reemplaza al baseline si baja el Brier de validación y el IC 95 %
  de la diferencia no incluye 0. Si empatan, gana el simple.
- **Calibración**: objetivo orientativo, ECE ≤ 0,03 con 10 tramos. El ECE solo no basta: predecir
  siempre la tasa base también calibra bien.

### 6.3 Publicación

```powershell
uv run python -m srl_ml.publish <carpeta de datos>                 # publica el último parche
uv run python -m srl_ml.publish <carpeta nueva> --sample 2400      # antes crea una muestra sintética
```

- Escribe `published/patch_id=<id>/` (ADR 0004 §5). `release.json` va al final: sin él, está incompleta.
- Con datos sintéticos, el `release_id` termina en `-synthetic`.
- Muestra sintética: con 900 partidas solo llega al mínimo el segmento `all`. Con 2400 aparecen también
  tiers y servidores por separado; crearla tarda unos minutos.
- **Sin spikes** si no hay parches anteriores o si el modelo no mejora a la tasa base. Las curvas sí salen.
- Cada segmento de la ficha tiene su lista de spikes, aunque esté vacía.

### 6.4 Reproducibilidad

- Una semilla fija por experimento. El split no usa azar.
- MLflow registra commit, parches de cada parte, semilla, parámetros, métricas y versión de Data Dragon.
- No se registran filas de datos ni claves de partida.

## 7. Dependencias futuras

Ninguna en esta tarea. Se pedirán al gerente cuando empiece cada bloque.

| Paquete | Para | Cuándo |
|---|---|---|
| `numpy`, `pandas` | Tablas y cálculo | EDA |
| `matplotlib` | Gráficas | EDA |
| `openpyxl` | Exportes `.xlsx` | EDA |
| `ipykernel` (desarrollo) | Ejecutar notebooks | EDA |
| `scikit-learn` | AUC, logística, pinball, k-means | Modelos |
| `statsmodels` | Regresión por cuantiles | Modelo 1 |
| `lightgbm` | Win probability | Modelo 5 |
| `mlflow` | Experimentos; versión compatible con el servidor (3.18.2) | Modelos |

- DuckDB y Parquet deberían llegar por `srl_data`, del que ya depende `srl_features`.
- **Versión de Python.** El proyecto pide 3.12, pero sin `.python-version` `uv` tomó 3.15 en este PC.
  Los paquetes numéricos pueden no tener instalador para una versión tan nueva. Conviene fijar 3.12.
- `mypy --strict` necesitará `pandas-stubs` y una excepción para los paquetes sin tipos.

## 8. Orden de trabajo

| Paso | Necesita | Termina cuando |
|---|---|---|
| 1. Utilidades de evaluación | — | Hecho en W2-02 |
| 2. Features y notebook de EDA | Datos sintéticos | Hecho en W2-04 |
| 2a. Publicación de resultados | Datos sintéticos | Hecho en W3-05 |
| 2b. EDA de calidad (E1, E2) | Parquet del piloto (200 partidas) | Anomalías entregadas a `data` |
| 3. Spike de stacks | ~2 000 partidas de un parche, runas, Data Dragon | 13 casos con veredicto |
| 4. EDA completo (E3–E7) | ≥ 3 parches | Segmentos y mínimos de muestra decididos |
| 5. Modelos 1 y 3 | Paso 4 | Superan al baseline, o se documenta que no |
| 6. Modelo 5 | Paso 4 | Brier, AUC y calibración en test |
| 7. Modelos 2 y 6 | Pasos 5 y 6 | Resultados con IC y límites |
| 8. Modelo 4 | Paso 3 | Solo casos inferibles, o se descarta |

## 9. Preguntas resueltas

Detalle en `docs/coordination/decisions.md`.

1. **Criterio 1 del spike con estadística ~0**: solo frames con un valor mínimo (50 en AP).
2. **Data Dragon**: lo descarga `ingestion` (ADR 0003 §6).
3. **Runas**: `perks` entra en `MatchParticipant`.

Pendiente del usuario: qué parches descargar. Recomendado: tres consecutivos.
