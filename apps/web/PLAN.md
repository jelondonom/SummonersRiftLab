# Plan de la web (W4-01)

Web de análisis **post-partida**. Muestra datos y comparaciones. No da órdenes.
Las necesidades de datos de este plan **no son un contrato**: el contrato lo define architect.

## 1. Páginas

| Ruta | Página | Pregunta que responde |
|---|---|---|
| `/?parche=&rol=` | Lista de campeones | ¿Qué campeón quiero mirar? |
| `/campeones/[id]?parche=&segmento=` | Ficha | ¿Cómo escala este campeón? |
| `/comparar?parche=&a=&b=&segmento=` | Comparador | ¿En qué se diferencian dos curvas? |

- `parche` solo admite uno publicado. Si no existe, se muestra el último y se avisa.
- El menú superior vuelve al último parche; los enlaces dentro de las páginas lo conservan.
- `segmento` es `rol.elo.servidor`. Solo se ofrecen los grupos con muestra suficiente.
- Lista en orden de nombre. **No hay ranking ni tier list.**
- Comparador: sin ganador ni recomendación.
- Sin perfiles de jugador. Exigirían opt-in (RSO, fase F7).

## 2. Componentes

| Componente | Qué hace |
|---|---|
| `SiteHeader`, `SiteFooter` | Navegación y aviso legal de Riot |
| `DataNotice` | Marca los datos sintéticos (`release_id` acabado en `-synthetic`) |
| `PatchSelect`, `SegmentSelect` | Parche; grupo de rol, elo y servidor |
| `ChampionImage` | Retrato de Data Dragon. Decorativo: `alt` vacío |
| `CurveGrid`, `CurveChart`, `CurveTable` | Una gráfica y su tabla por métrica |
| `SpikeTable` | Victorias sobre lo esperado, con intervalo |
| `ApiErrorPanel` | Texto propio por cada código de error |

Solo `CurveChart` es de cliente.

## 3. Gráficas

- Una métrica por gráfica. Nunca dos ejes Y. Eje Y desde cero.
- Línea: mediana. Ficha: banda p25–p75 y mediana del rol punteada.
- Comparador: azul (A) y naranja punteada (B), con leyenda y letra al final.
- Tooltip con ratón y teclado (flechas). Tabla desplegable con todos los valores.

## 4. Datos y límite de peticiones

- Primero `/v1/meta`. Todo lo demás lleva `patch` explícito.
- La web entera comparte una IP: 120 peticiones por minuto.
- Caché de Next: `meta` 5 min; datos 24 h, con `release_id` en la clave.
- Un id que no está en la lista da 404 sin consultar la ficha.
- Los enlaces a fichas no hacen prefetch. Un 429 corto se reintenta.
- En frío, una ficha son 6 peticiones; el comparador, hasta 10.

## 5. Accesibilidad

- `lang="es"`, un `h1` por página, landmarks, enlace "Saltar al contenido", foco visible.
- El color nunca es la única señal. La tabla es la alternativa a cada gráfica.
- axe automatizado en los e2e, en claro y oscuro.
- Lighthouse ≥ 90 en las tres páginas: [LIGHTHOUSE.md](LIGHTHOUSE.md).

## 6. Pendiente

- Retratos redimensionados (ver [LIGHTHOUSE.md](LIGHTHOUSE.md)).
- Bloqueo del hilo en móvil con las gráficas.
- e2e contra la API real en CI (W3-07).
