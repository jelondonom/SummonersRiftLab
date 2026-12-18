# SummonersRiftLab — Plan maestro (v0.3)

Copia de trabajo para agentes. Si cambia, el gerente la actualiza vía PR `chore(coord)`.

## 1. Visión
Plataforma web de análisis **post-partida** para LoL ranked (LAN + LAS).
Modela curvas de escalado, power spikes, eficiencia de farm y stacks por campeón.
Portafolio + aprendizaje + ocio. Diseñada para poder volverse producto público.

**Diferenciador:** OP.GG, LoLalytics y Mobalytics muestran win/pick/ban rates.
Casi nadie modela *cómo escala* cada campeón ni compara una partida contra esa curva.

## 2. Restricciones
Ver `docs/context/riot-policy.md`. Resumen: solo post-partida, sin MMR/ELO,
mostrar datos (no órdenes), opt-in para perfiles individuales, aviso legal visible.

## 3. Datos
Ver `docs/context/riot-api.md`. LAN `la1`, LAS `la2`, ambos por `americas` en match-v5.
Flujo: league-v4 (Emerald+) → PUUIDs → IDs (cola 420/440) → detalle + timeline → Data Dragon.
**Riesgo abierto:** la mayoría de stacks no vienen en la API. Spike en F1.

## 4. Stack
- Python 3.12, `uv` workspace, `ruff`, `mypy --strict`, `pytest` (cobertura ≥ 80 %).
- Datos: Pydantic v2, pandera, Parquet + DuckDB (analítica), PostgreSQL (servicio).
- ML: scikit-learn, LightGBM, statsmodels/pyGAM, MLflow.
- Backend: FastAPI + SQLAlchemy 2 + Alembic.
- Frontend: Next.js + TypeScript + Tailwind + Recharts/visx (pnpm).
- Infra: Docker. Deploy candidato: Vercel (web) + Fly.io/Render (API) + Neon/Supabase (Postgres). **Decide el usuario.**

## 5. Equipo
Gerente (sesión principal) + 9 agentes: architect, data, ingestion, ml, backend,
frontend, qa, security, devops. Detalle en `CLAUDE.md` y `.claude/agents/`.

## 6. Modelos
1. Curva de escalado por campeón (oro/CS/XP/daño por minuto; cuantiles o GAM) por parche, rol y elo.
2. Power spikes: cambio en win prob condicional tras ítems/niveles clave.
3. Eficiencia de farm: CS real vs percentil esperado.
4. Stacks: proxy inferido vs resultado (si los datos lo permiten).
5. Win probability por minuto (LightGBM), solo post-partida.
6. Clustering de arquetipos de campeón.

Validación: split temporal por parche. AUC + Brier + calibración. Nunca split aleatorio.

## 7. Fases
| Fase | Entregable | Criterio de salida |
|---|---|---|
| F0 Setup | Monorepo, CI, agentes, docs | CI verde en `main` |
| F1 Ingesta | `riot_client` + crawler LAN/LAS | 20k partidas sin duplicados; spike de stacks resuelto |
| F2 Datos + EDA | Parquet limpio, diccionario, EDA | Validaciones pandera pasan |
| F3 Modelos v1 | Escalado + farm + win prob | Métricas en MLflow |
| F4 API | Endpoints de campeón y curvas | Integración + ZAP sin altos |
| F5 Web | Ficha de campeón, comparador | e2e + Lighthouse ≥ 90 |
| F6 Deploy | Staging + producción | Registro del producto en Riot |
| F7 Producto | RSO opt-in, production key | Aprobación de Riot |
