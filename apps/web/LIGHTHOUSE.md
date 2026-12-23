# Lighthouse (W4-04, 2026-12-22)

## Condiciones
- Lighthouse 13.9.1 con Edge 159, en local. Una pasada por celda, navegador sin caché.
- Build de producción (`pnpm build`, `next start`).
- **La API fue un sustituto local**, no la real: servía dos publicaciones sintéticas con la forma del
  contrato. Nombres y retratos reales de Data Dragon.
- "Móvil" es el perfil por defecto (red y CPU simuladas). "Escritorio", `--preset=desktop`.
- En local no hay latencia de red hacia la web. En un despliegue los tiempos serán mayores.

## Resultados

| Página | Perfil | Rend. | Acces. | Buenas pr. | SEO | LCP | TBT | CLS | Peso |
|---|---|---|---|---|---|---|---|---|---|
| `/` (25 campeones) | móvil | 100 | 100 | 100 | 100 | 0,8 s | 50 ms | 0 | 849 KiB |
| `/` | escritorio | 100 | 100 | 100 | 100 | 0,2 s | 0 ms | 0 | 849 KiB |
| `/campeones/1` | móvil | 94 | 100 | 100 | 100 | 0,9 s | 300 ms | 0 | 327 KiB |
| `/campeones/1` | escritorio | 100 | 100 | 100 | 100 | 0,3 s | 20 ms | 0 | 327 KiB |
| `/comparar?a=1&b=2` | móvil | 96 | 100 | 100 | 100 | 0,9 s | 210 ms | 0 | 354 KiB |
| `/comparar?a=1&b=2` | escritorio | 100 | 100 | 100 | 100 | 0,2 s | 10 ms | 0 | 354 KiB |

El rendimiento móvil de las páginas con gráficas varía entre pasadas: en otra dio 91 y 92.

## Hallazgos

| Hallazgo | Efecto | Qué hacer |
|---|---|---|
| Retratos PNG de 120 px mostrados a 48 px | Unos 650 KiB de más en la lista | Activar el optimizador de imágenes de Next para Data Dragon. Cuesta CPU y caché en el servidor |
| Retratos con caché corta (la fija Riot) | Se vuelven a pedir en visitas posteriores | El optimizador también lo resuelve |
| Bloqueo del hilo en móvil (210–300 ms) | Baja el rendimiento a 91–96 | Cargar las gráficas al acercarse a la pantalla |
| JavaScript sin usar (30–85 KiB) y "legacy" (14 KiB) | Menor | Viene de Recharts y Next |
| Sin caché de atrás/adelante | Menor | Las páginas son dinámicas (`no-store`). Sin cambio |

## Repetir
Con la API y la web levantadas:

```bash
npx lighthouse@13.9.1 http://127.0.0.1:3000/ --view
npx lighthouse@13.9.1 http://127.0.0.1:3000/ --preset=desktop --view
```
