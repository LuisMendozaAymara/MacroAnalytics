# MacroAnalytics

Plataforma web para consultar indicadores macroeconómicos del Banco Central de Reserva del Perú (BCRP) en lenguaje natural o de forma guiada. Los valores numéricos vienen de la API oficial BCRPData.

Stack: FastAPI · PostgreSQL/pgvector · OpenAI · Next.js · TanStack Charts

## Requisitos

- Docker Desktop con Compose v2.20+ (recomendado) o Python 3.11+ y Node.js 20+
- Clave OpenAI opcional (sin ella la app funciona con reglas locales)

## Arranque con Docker

```bash
git clone https://github.com/TU_USUARIO/macro-analytics.git
cd macro-analytics
cp backend/.env.example backend/.env
```

Edita `backend/.env`: define `AUTH_SECRET`, `DATABASE_URL` (Supabase, pooler 6543) y, si quieres IA completa, `OPENAI_API_KEY`.

```bash
docker compose up --build
```

Para usar Postgres local en vez de Supabase, pon `DATABASE_URL=postgresql://macroanalytics:macroanalytics@db:5432/macroanalytics` y levanta el perfil `local-db`:

```bash
docker compose --profile local-db up --build
```

- Frontend: http://localhost:3000
- API: http://localhost:8000

### Catálogo de series

Descarga [Metadatos BCRPData](https://estadisticas.bcrp.gob.pe/estadisticas/series/ayuda/metadatos) como `BCRPData-metadata.csv` y colócalo en `backend/data/`.

```bash
docker compose exec backend python -m scripts.import_metadata_catalog
```

Reindexar RAG (requiere OpenAI):

```bash
docker compose exec backend python -m scripts.reindex_rag
```

## Arranque manual

**Backend**

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
.\start.ps1
```

**Frontend**

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

## Variables de entorno

`backend/.env`: `OPENAI_API_KEY`, `DATABASE_URL`, `AUTH_SECRET`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `CORS_ORIGINS`

`frontend/.env.local`: `NEXT_PUBLIC_API_URL=http://localhost:8000`

Generar `AUTH_SECRET`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Subir a GitHub (primera vez)

Desde la carpeta del proyecto:

```bash
git init
git add .
git status
```

Verifica que **no** aparezcan `.env`, `.env.local` ni `BCRPData-metadata.csv`. Si aparecen, no los subas.

```bash
git commit -m "Initial commit: MacroAnalytics"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/macro-analytics.git
git push -u origin main
```

Pasos previos en GitHub:

1. Entra a https://github.com/new
2. Nombre del repositorio: `macro-analytics`
3. No marques "Add a README" (ya tienes uno local)
4. Crea el repo y usa la URL en `git remote add origin`

Si GitHub pide autenticación, usa un Personal Access Token como contraseña o GitHub CLI (`gh auth login`).

## Despliegue público

Frontend en Vercel y backend en Render (planes gratuitos), con la misma base de Supabase:
ver [docs/despliegue.md](docs/despliegue.md) y el blueprint [render.yaml](render.yaml).

## Seguridad

No subas secretos ni el CSV de metadatos. Cambia `ADMIN_PASSWORD` y `AUTH_SECRET` antes de desplegar.

## Licencia y datos

Los datos económicos son del BCRP. Proyecto académico/demo; verifica las condiciones de uso de BCRPData para despliegues públicos.
