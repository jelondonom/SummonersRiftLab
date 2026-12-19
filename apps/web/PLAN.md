# Plan de la web (W4-01)

Web de análisis **post-partida**. Muestra datos y comparaciones. No da órdenes.
Las necesidades de datos de este plan **no son un contrato**: el contrato lo define architect.

## 1. Páginas

| Ruta | Página | Pregunta que responde |
|---|---|---|
| `/` | Lista de campeones | ¿Qué campeón quiero mirar? |
| `/campeones/[id]` | Ficha | ¿Cómo escala este campeón? |
| `/comparar?a=&b=` | Comparador | ¿En qué se diferencian dos curvas? |

- Filtros en la URL: se pueden compartir y funcionan sin JavaScript.
- Lista en orden alfabético. **No hay ranking ni tier list.**
- Comparador: sin ganador ni recomendación. Solo las dos curvas y sus valores.
- Sin perfiles de jugador. Exigirían opt-in (RSO, fase F7).

## 2. Componentes

| Componente | Qué hace | Estado |
|---|---|---|
| `SiteHeader`, `SiteFooter` | Navegación y aviso legal de Riot | Hecho |
| `ExampleDataNotice` | Marca visible de datos inventados | Hecho (temporal) |
| `CurveChart` | Curva por minuto, 1 o 2 series (Recharts) | Hecho |
| `CurveTable` | Los mismos datos en tabla | Hecho |
| `CurveGrid` | Título, gráfica y tabla de cada métrica, y leyenda | Hecho |
| `FilterBar` (parche, rol, elo) | Filtros de la ficha y el comparador | Pendiente del contrato |
| Estados de carga, error y "muestra insuficiente" | Al conectar la API | Pendiente |

Todo es componente de servidor. Solo la gráfica interactiva será de cliente.

## 3. Gráficas

- **Una métrica por gráfica.** Nunca dos ejes Y.
- Cuatro métricas: oro, CS, experiencia y daño. Rejilla de 2×2 (1 columna en móvil).
- Ejes rotulados con unidad. Eje Y desde cero.
- Comparador: azul (A) y naranja (B). B además va punteada. Leyenda con nombre.
- Colores validados para daltonismo, con pasos propios para modo oscuro.
- Cada gráfica tiene su tabla desplegable.
- Tooltip con línea vertical y valor de ambas series. También con teclado (flechas).

Más adelante, según los modelos:

| Modelo (plan maestro) | Vista |
|---|---|
| Curvas por cuantiles | Banda p25–p75 alrededor de la mediana |
| Power spikes | Marcas sobre el eje de tiempo |
| Farm | Percentil de CS frente a lo esperado |
| Stacks | Solo si los datos lo permiten. Marcado como inferido |
| Win probability | Línea por minuto de una partida terminada |

Comparar **una partida** contra la curva del campeón (diferenciador) queda fuera de W4-01:
necesita decidir cómo se elige la partida sin exponer jugadores.

## 4. Accesibilidad

- `lang="es"`, un `h1` por página, encabezados en orden, landmarks (`header`, `nav`, `main`, `footer`).
- Enlace "Saltar al contenido". Foco visible.
- Todo usable con teclado. Formularios con `label`.
- El color nunca es la única señal (línea punteada y leyenda).
- Cada gráfica es un grupo con nombre accesible. La tabla es la alternativa completa.
- Contraste AA en claro y oscuro. El modo sigue al sistema.
- axe automatizado en los e2e, en claro y oscuro.
- Pendiente: Lighthouse ≥ 90.

## 5. Datos que se necesitan de la API

**Lista de campeones**
- Identificador estable, nombre y roles con datos.
- Parche de referencia.

**Ficha** (campeón + rol + tramo de elo + parche)
- Por minuto: oro total, CS, experiencia y daño a campeones. Valores **acumulados**.
- Por punto: mediana, p25, p75 y **número de partidas** (la muestra baja con los minutos).
- Parches, roles y tramos disponibles.
- Fecha de cálculo y versión del modelo.
- Indicador de muestra insuficiente (lo decide la API, no la web).

**Comparador**
- Lo mismo que la ficha, para dos campeones con los mismos filtros.
- Misma rejilla de minutos en ambos.

**Transversal**
- OpenAPI publicado, para generar los tipos con `openapi-typescript`.
- Errores distinguibles: no existe, sin datos, fallo del servidor.
- Nada de PUUID, nombres de jugador ni IDs de partida en estas vistas.
- Imágenes de campeones: solo Data Dragon (pendiente; hoy no hay imágenes).

## 6. Temporal (borrar al conectar la API)

- `src/lib/example-data.ts`: campeones y cifras **inventados**.
- `ExampleDataNotice`.
- Los tipos de ese archivo: se sustituyen por los generados desde OpenAPI.

## 7. Siguientes pasos

El contrato ya está propuesto: [ADR 0004](../../docs/adr/0004-contrato-api.md).

1. Tipos generados desde `services/api/openapi.json`, cuando exista.
2. Capa de datos y respuestas simuladas a partir de esos tipos.
3. Filtros de parche, rol, tramo y plataforma; bandas p25–p75 y curva de referencia del rol.
4. Lighthouse y job de CI de la web.
