# Despliegue público de MacroAnalytics (planes gratuitos)

Arquitectura:

```
Navegador ──► Vercel (frontend Next.js, carpeta frontend/)
                 │  NEXT_PUBLIC_API_URL
                 ▼
             Render (backend FastAPI en Docker, carpeta backend/, plan Free)
                 │  DATABASE_URL (pooler 6543)          │  OPENAI_API_KEY
                 ▼                                      ▼
             Supabase (PostgreSQL + pgvector, ya existe)   OpenAI (gpt-4o-mini)
                                                        BCRPData (API pública)
```

Todo es gratuito salvo el consumo de OpenAI, que ya existía. Los límites de uso
(`RATE_LIMIT_*`) acotan ese gasto.

## Por qué estas plataformas

| Pieza | Plataforma | Plan | Limitaciones del plan gratuito |
|---|---|---|---|
| Frontend | Vercel | Hobby | Uso no comercial (válido para una tesis). |
| Backend | Render | Free | 512 MB de RAM y 0,1 CPU; se duerme tras 15 min sin tráfico y tarda ~1–2 min en despertar; disco efímero; 750 h/mes. |
| Base de datos | Supabase | Free (ya existe) | Se pausa tras 7 días sin actividad: reactívala desde el panel. |

Medición local (Windows, nov. 2026): el backend ocupa ~340 MB tras arrancar y ~370 MB
tras una consulta con gráficos e informe, dentro de los 512 MB de Render Free.
Fly.io y Railway ya no ofrecen plan gratuito permanente, y los Spaces de Hugging Face
con Docker dejaron de ser claramente gratuitos; por eso se eligió Render.

## Archivos de despliegue

- `render.yaml` — Blueprint de Render (servicio Docker, health check `/health`, variables).
- `backend/Dockerfile` — escucha en `$PORT` (Render usa 10000; en local sigue 8000).
- `backend/app/security/rate_limit.py` — límites de uso por IP y tope diario global.
- `backend/.env.example` — todas las variables, sin valores secretos.
- El frontend no necesita archivo de configuración en Vercel: basta con la carpeta raíz
  `frontend` y la variable `NEXT_PUBLIC_API_URL`.

## Variables de entorno del backend (Render)

Secretas (se escriben en el panel de Render, nunca en el repositorio):

| Variable | Valor |
|---|---|
| `OPENAI_API_KEY` | Tu clave de OpenAI (la misma de `backend/.env`). |
| `DATABASE_URL` | Cadena del **Transaction pooler** de Supabase (puerto 6543). |
| `ADMIN_PASSWORD` | Contraseña propia del administrador, 12+ caracteres. |
| `AUTH_SECRET` | La genera Render (`generateValue`). |
| `CORS_ORIGINS` | URL exacta del frontend, p. ej. `https://macroanalytics.vercel.app` (sin `/` final; varias separadas por coma). |
| `CORS_ORIGIN_REGEX` | Opcional: vistas previas de Vercel, p. ej. `https://macroanalytics-[a-z0-9-]+\.vercel\.app`. |

Fijas (ya vienen en `render.yaml`):

| Variable | Valor | Motivo |
|---|---|---|
| `APP_ENV` | `production` | La API no arranca si `AUTH_SECRET` es débil o `ADMIN_PASSWORD` es la de por defecto. |
| `RATE_LIMIT_ENABLED` | `1` | Activa los límites (en local quedan desactivados). |
| `RATE_LIMIT_QUERY_PER_MIN` / `_PER_DAY` | `6` / `60` | Consultas costosas por IP (`/query`, `/ask`, `/report`, `/visualize`). |
| `RATE_LIMIT_GLOBAL_PER_DAY` | `600` | Tope diario entre todas las IP: acota el gasto de OpenAI. |
| `SOURCES_CATALOG_INTERVAL_HOURS`, `DOC_INGEST_INTERVAL_HOURS` | `0` | El disco es efímero: estas tareas volverían a correr (y a gastar embeddings) en cada arranque. |
| `INEI_MICRODATOS` | `0` | Igual que lo anterior. |
| `BCRP_METADATA_AUTO_IMPORT` | `0` | El catálogo se lee de Supabase (`series_metadata`); el CSV no va en la imagen. |
| `DB_SSL` | `require` | Supabase exige SSL. |

Otros límites opcionales: `RATE_LIMIT_SUGGEST_PER_MIN` (40), `RATE_LIMIT_SUGGEST_PER_DAY`
(1500), `RATE_LIMIT_REGISTER_PER_DAY` (5), `RATE_LIMIT_IP_HEADER` (`x-forwarded-for`).

## Variables del frontend (Vercel)

| Variable | Valor |
|---|---|
| `NEXT_PUBLIC_API_URL` | URL pública del backend, p. ej. `https://macroanalytics-api.onrender.com` (sin `/` final). |

Es una variable de **compilación**: si cambia, hay que volver a desplegar el frontend.

## Pasos

### 0. Preparación (una vez)

1. Confirma que el catálogo y el índice RAG ya están en Supabase: en local,
   `GET http://127.0.0.1:8000/` debe mostrar `"catalog_source": "Supabase · series_metadata"`.
2. Sube la rama de despliegue a GitHub (el repositorio puede seguir siendo privado):
   `git push -u origin despliegue`.
3. Anota la región de tu proyecto Supabase (Supabase → Project Settings → General) para
   elegir la región de Render más cercana. Si no es `oregon`, cambia `region` en
   `render.yaml` antes de crear el servicio.

### 1. Backend en Render

1. Crea una cuenta en <https://render.com> (con GitHub) y autoriza el acceso al
   repositorio `MacroAnalytics`.
2. **New → Blueprint**, elige el repositorio y la rama `despliegue`; Render lee `render.yaml`.
3. Rellena las variables secretas (`OPENAI_API_KEY`, `DATABASE_URL`, `ADMIN_PASSWORD`).
   En `CORS_ORIGINS` pon de momento `http://localhost:3000`; se cambia en el paso 3.
4. **Apply**. La primera compilación tarda ~5 min. Al terminar, abre
   `https://<servicio>.onrender.com/health` → `{"status":"ok","db_available":true}` y
   `https://<servicio>.onrender.com/` → `catalog_series` ≈ 16 900 y `llm_configured: true`.

### 2. Frontend en Vercel

1. Crea una cuenta en <https://vercel.com> (con GitHub), **Add New → Project** e importa
   `MacroAnalytics`.
2. **Root Directory**: `frontend`. Framework: Next.js (se detecta solo).
3. **Environment Variables**: `NEXT_PUBLIC_API_URL = https://<servicio>.onrender.com`.
4. En **Settings → Git → Production Branch** elige `despliegue` (o despliega esa rama).
5. **Deploy**. Anota la URL de producción (p. ej. `https://macroanalytics.vercel.app`).

### 3. Cerrar el CORS

1. En Render → servicio → **Environment**, cambia `CORS_ORIGINS` a la URL de Vercel
   (sin `/` final). Opcional: `CORS_ORIGIN_REGEX` para las vistas previas.
2. Guarda; Render redepliega solo (~1 min).

### 4. Comprobación final

1. Abre la URL de Vercel. Si el backend dormía, la primera carga puede tardar 1–2 min.
2. Regístrate con un usuario nuevo e inicia sesión.
3. Consulta en lenguaje natural, p. ej. *«¿Cómo evolucionó la inflación en el Perú en los
   últimos 5 años?»* → deben aparecer los gráficos (KPI, línea, variación…) y el informe.
4. Entra con `admin` y tu `ADMIN_PASSWORD` para comprobar el panel de administración.

## Operación

- **Arranque en frío**: tras 15 min sin tráfico Render duerme el servicio; la siguiente
  visita lo despierta (1–2 min más el arranque de la API, que en local tarda ~30–60 s). Es lo esperado en el
  plan gratuito; no se usan "pings" para mantenerlo despierto (Render lo desaconseja).
- **Ingestas y catálogos externos**: se ejecutan desde local (`python -m scripts.…`)
  contra la misma Supabase; el servicio público solo lee.
- **Cambiar límites**: edita las variables `RATE_LIMIT_*` en Render; se aplican al
  redesplegar.
- **Actualizar la app**: `git push` a la rama `despliegue` redepliega ambos servicios.
- **Logs**: Render → servicio → Logs; Vercel → proyecto → Deployments → Functions/Logs.

## Seguridad (checklist de la tesis)

- [x] `AUTH_SECRET` aleatorio de 256 bits (generado por Render).
- [x] `ADMIN_PASSWORD` propia; la API se niega a arrancar con la de por defecto (`APP_ENV=production`).
- [x] CORS restringido al dominio del frontend.
- [x] Límites de uso por IP y tope diario global en los endpoints que llaman a OpenAI.
- [x] Aviso en el pie de página: proyecto académico, no es un producto oficial del BCRP.
- [x] Ningún secreto en el repositorio (`backend/.env` sigue ignorado por git y Docker).
