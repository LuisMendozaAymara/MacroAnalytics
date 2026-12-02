# MacroAnalytics

Plataforma web para explorar los indicadores macroeconómicos del Banco Central de Reserva del Perú (BCRP) con preguntas en
lenguaje natural. Combina generación aumentada por recuperación (RAG) para encontrar las series del catálogo, un selector de
visualizaciones basado en reglas y un asistente que explica los conceptos. Todas las cifras se obtienen de la API oficial
BCRPData, nunca del modelo de lenguaje.

Es el producto de la tesis *Plataforma web para la exploración de indicadores macroeconómicos del BCRP basada en RAG con
generación dinámica de visualizaciones* (Escuela Profesional de Ingeniería de Sistemas, Universidad Nacional Mayor de San
Marcos, 2026), de Luis Ernesto Mendoza Aymara, con la asesoría del Mg. Percy Edwin De La Cruz Vélez de Villa.

**Demo:** https://macro-analytics-bay.vercel.app (el backend corre en el equipo del autor, así que solo responde cuando
está encendido; ver [docs/despliegue.md](docs/despliegue.md)).

[![Abrir los resultados en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/LuisMendozaAymara/MacroAnalytics/blob/main/evaluaciones/MacroAnalytics_resultados.ipynb)

## Qué hace

1. **Entiende la pregunta.** Un planificador en cuatro etapas identifica los conceptos (con moneda, frecuencia y
   departamento), el periodo y el tipo de análisis; recupera candidatas del catálogo de 16 922 series con búsqueda híbrida
   (BM25 y búsqueda densa con índice HNSW, fusionadas por rango recíproco); elige la serie principal y hasta cuatro lecturas
   alternativas, y valida cada código contra el catálogo. Una guardia de dominio rechaza los temas ajenos y la asesoría
   financiera personal, y las consultas demasiado breves reciben una pregunta de aclaración.
2. **Descarga los datos oficiales.** Los valores se piden a BCRPData y, cuando la pregunta lo requiere, a fuentes
   complementarias: Banco Mundial, FMI, MEF e indicadores construidos con microdatos del INEI.
3. **Arma los gráficos.** Un selector basado en reglas (R1 a R12) elige entre tres y seis vistas según el perfil del usuario
   (ciudadano, estudiante o profesional) y las acompaña con descripciones calculadas desde los datos.
4. **Explica.** Un asistente educativo responde preguntas conceptuales con contexto recuperado del glosario y de las notas
   metodológicas, y un informe del analista, generado en segundo plano, cita las cifras de la consulta.
5. **Deja rastro.** Cada consulta registra la pregunta, el plan, los documentos recuperados, los tiempos y el costo.

## Resultados

Evaluación sobre 100 consultas de prueba congeladas antes de las mejoras (golden set v3) y 30 preguntas conceptuales.

| Objetivo | Métrica | Resultado | Línea base o meta |
|---|---|---|---|
| OE1 · Localización de series | Serie principal pertinente | **80,0 %** (68 de 85) | BM25: 17,6 % (McNemar p < ,001) |
| OE2 · Automatización de gráficos | Consultas con 3 a 6 vistas sin error | **97,4 %** (75 de 77) | Meta 100 % |
| OE2 | Reglas del selector y transformaciones | **100 %** | Meta 100 % |
| OE3 · Explicación | Fidelidad / prudencia con RAG (1 a 5) | **4,63 / 4,80** | Sin RAG: 4,00 / 4,17 (Holm < ,05) |
| OE4 · Trazabilidad | Cifras incorrectas en gráficos y descripciones | **0 de 7 403** | Meta 0 % |
| OE4 | Cifra puntual correcta | **75,0 %** (21 de 28) | gpt-4o-mini sin la plataforma: 3,6 % |
| OE4 | Fuente atribuida | **100 %** | Meta 100 % |

Los archivos de resultados y un cuaderno que recalcula todas las tablas desde las respuestas registradas están en
[`evaluaciones/`](evaluaciones/). El arnés que los produjo está en [`evaluation/`](evaluation/).

## Arquitectura

```
Navegador ──► Frontend · Next.js 16, React, TypeScript, Tailwind CSS, TanStack Charts
                 │ HTTP/JSON con token JWT
                 ▼
             Backend · FastAPI (Python 3.11)
               guardia de dominio · planificador en cuatro etapas · RAG híbrido · selector de vistas
               asistente e informe · clientes de datos · trazas y administración
                 │
       ┌─────────┼──────────────────────────┬──────────────────────────┐
       ▼         ▼                          ▼                          ▼
   Supabase   BCRPData (API oficial)    Banco Mundial, FMI,        OpenAI (gpt-4o-mini,
   PostgreSQL                           MEF e INEI                 text-embedding-3-small)
   + pgvector
```

Sin clave de OpenAI la plataforma sigue funcionando con la ruta basada en reglas y la búsqueda léxica.

## Estructura del repositorio

| Carpeta | Contenido |
|---|---|
| [`backend/`](backend/) | API FastAPI: `app/nlq` (planificador, guardia de dominio y recuperación), `app/charts` (selector de vistas), `app/analysis` (asistente, corpus RAG e informe), `app/bcrp` y `app/sources` (BCRPData, Banco Mundial, FMI, MEF, INEI), `app/fuentes` (ingesta de fuentes documentales), `app/catalog`, `app/security`, `app/admin`, `app/tracking`; pruebas en `tests/` |
| [`frontend/`](frontend/) | Aplicación Next.js: consulta, panel de vistas, asistente, informe y panel de administración |
| [`evaluaciones/`](evaluaciones/) | Resultados finales de la evaluación y cuaderno de Colab que los visualiza |
| [`evaluation/`](evaluation/) | Arnés de evaluación: conjuntos de consultas, scripts por objetivo, métricas y todas las corridas |
| [`docs/`](docs/) | Despliegue, fuentes de datos, fuentes documentales del corpus, análisis de errores del plan y rendimiento |

## Puesta en marcha

### Con Docker

Requiere Docker Desktop con Compose v2.20 o superior.

```bash
git clone https://github.com/LuisMendozaAymara/MacroAnalytics.git
cd MacroAnalytics
cp backend/.env.example backend/.env
```

Edita `backend/.env`: define `AUTH_SECRET`, `DATABASE_URL` (Supabase, pooler 6543) y, para usar el modelo de lenguaje,
`OPENAI_API_KEY`.

```bash
docker compose up --build
```

Para usar PostgreSQL local en vez de Supabase, pon
`DATABASE_URL=postgresql://macroanalytics:macroanalytics@db:5432/macroanalytics` y levanta el perfil `local-db`:

```bash
docker compose --profile local-db up --build
```

- Frontend: http://localhost:3000
- API: http://localhost:8000 (documentación en `/docs`)

### Sin Docker

Requiere Python 3.11 o superior y Node.js 20 o superior.

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
./start.sh            # Windows: .\start.ps1
```

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

### Catálogo de series y corpus

Descarga los [metadatos de BCRPData](https://estadisticas.bcrp.gob.pe/estadisticas/series/ayuda/metadatos) como
`backend/data/BCRPData-metadata.csv` e impórtalos:

```bash
docker compose exec backend python -m scripts.import_metadata_catalog
docker compose exec backend python -m scripts.reindex_rag   # índice vectorial; requiere OPENAI_API_KEY
```

## Variables de entorno

- `backend/.env`: `OPENAI_API_KEY`, `DATABASE_URL`, `AUTH_SECRET`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `CORS_ORIGINS`.
  La lista completa, con los límites de uso y las tareas programadas, está en `backend/.env.example`.
- `frontend/.env.local`: `NEXT_PUBLIC_API_URL=http://localhost:8000`.

Para generar `AUTH_SECRET`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Despliegue

El frontend está en Vercel y el backend corre en el equipo del autor, expuesto con un túnel de Cloudflare, porque el
cortafuegos de BCRPData rechaza las peticiones que salen de servidores en la nube. Los pasos y la alternativa con Render
están en [docs/despliegue.md](docs/despliegue.md).

## Seguridad

No subas `.env`, `.env.local` ni el CSV de metadatos (ya están en `.gitignore`). Cambia `ADMIN_PASSWORD` y `AUTH_SECRET`
antes de desplegar.

## Datos y licencia

Los datos económicos pertenecen al BCRP y a las demás fuentes citadas en cada gráfico. Este es un proyecto académico;
revisa las condiciones de uso de BCRPData antes de un despliegue público.
