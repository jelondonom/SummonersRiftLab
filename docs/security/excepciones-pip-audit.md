# Excepciones de pip-audit

Cada alerta se ignora por separado, con su motivo y una fecha de revisión. Nunca en bloque.
Están en `.github/workflows/security.yml`, en el job `dependencies`.

| Alerta | Paquete | Desde | Revisar | Dueño |
|---|---|---|---|---|
| GHSA-fhjh-xqqj-cjf5 (CVE-2026-92786) | lightgbm 4.7.0 | 2026-12-22 | **2027-01-22** | security |
| GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940) | pillow 13.0.0 | 2026-12-22 | **2027-01-22** | security |

Ambas son las últimas versiones en PyPI y no tienen versión corregida.

## GHSA-fhjh-xqqj-cjf5 — lightgbm
- **Fallo:** al leer un modelo en formato texto, LightGBM no comprueba las referencias entre nodos. Un modelo
  manipulado escribe fuera de la memoria al calcular las contribuciones SHAP (`pred_contrib`).
- **Para explotarlo hace falta:** cargar un modelo de otra persona y pedir SHAP sobre él.
- **Por qué no nos afecta hoy:**
  - Ningún código importa `lightgbm` todavía: el modelo 5 empieza con una logística (`srl_ml/win_probability.py`).
  - Nunca se cargan modelos ajenos (T21).
  - La imagen de la API no incluye `srl-ml` ni `lightgbm` (`uv sync --package srl-api`).
- **Condición:** cuando `ml` use LightGBM, solo se cargan modelos entrenados por el proyecto. Nunca uno
  descargado, adjunto a un PR o recibido de un usuario.

## GHSA-rr9w-vmjp-9cg9 — pillow
- **Fallo:** `ImageMath` no controla `INT32_MIN / -1`. Una imagen TIFF manipulada tumba el proceso al dividir o
  calcular el módulo.
- **Para explotarlo hace falta:** abrir una imagen ajena y operar sobre ella con `ImageMath`.
- **Por qué no nos afecta hoy:**
  - Pillow solo llega por `matplotlib`, que la usa para **guardar** gráficos.
  - Ningún código del repo importa `PIL`, abre imágenes ni usa `ImageMath`. Tampoco `matplotlib` ni otra
    dependencia instalada usan `ImageMath`.
  - La API no la instala. El impacto máximo sería que se cierre un proceso, no una fuga de datos.
- **Condición:** no abrir imágenes de terceros con Pillow, y no usar `ImageMath`.

## Comprobaciones (2026-12-22, `main` en `52df9e4`)
- Sin excepciones, `pip-audit` encuentra exactamente estas dos alertas en 160 paquetes.
- Con las dos excepciones, no encuentra ninguna. Si se quita cualquiera de las dos, vuelve a fallar: ninguna sobra.
- Búsqueda de `lightgbm`, `Booster`, `model_from_string`, `pred_contrib`, `pickle`, `joblib`, `PIL`,
  `ImageMath` e `Image.open` en `packages/`, `services/`, `notebooks/` y `tests/`: sin resultados.
- zizmor sobre `security.yml`: sin hallazgos.

## Cómo se revisa
1. Si existe una versión corregida: Dependabot la propone. Al fusionarla, se borra la excepción y su fila.
2. Si en la fecha sigue sin versión corregida: repetir las comprobaciones y mover la fecha un mes.
3. Si cambia una condición, se quita la excepción ese mismo día. Por ejemplo: `ml` carga modelos de fuera o
   alguien abre imágenes ajenas.
4. No caduca sola: el aviso es la fecha de esta tabla. La revisión semanal del lunes avisa si aparece otra alerta.
