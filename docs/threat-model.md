# Threat model (STRIDE) — v0

| Amenaza | Activo | Riesgo | Mitigación |
|---|---|---|---|
| Spoofing | API pública | Abuso de endpoints | Rate limiting propio; auth en F7 (RSO) |
| Tampering | Datos ingeridos | Datos corruptos | Validación pandera/Pydantic en cada etapa |
| Repudiation | Acciones admin | Sin trazabilidad | Logs estructurados con request id |
| Information disclosure | Riot API key | Ban de la key | `.env`, secretos, gitleaks, solo backend |
| Information disclosure | PUUID/nombres | Privacidad | Minimizar PII; opt-in para perfiles |
| Denial of service | API / cuota Riot | Caída, 429 | Caché, colas, backoff respetando Retry-After |
| Elevation of privilege | Dependencias | Supply chain | Dependabot, pip-audit, CodeQL, Trivy |

Revisar al cerrar cada fase.
