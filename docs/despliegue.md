# Despliegue público de MacroAnalytics (planes gratuitos)

Arquitectura en uso (nov. 2026):

```
Navegador ──► Vercel (frontend Next.js, carpeta frontend/, plan Hobby)
                 │  URL vigente del backend leída de un gist (BACKEND_URL_GIST)
                 ▼
             Túnel rápido de Cloudflare (cloudflared, sin cuenta)
                 ▼
             PC del autor en Perú: backend FastAPI (backend/start_publico.ps1)
                 │  DATABASE_URL (pooler 6543)     │  OPENAI_API_KEY      │
                 ▼                                 ▼                      ▼
             Supabase (PostgreSQL + pgvector)  OpenAI (gpt-4o-mini)   BCRPData (API pública)
```

Todo es gratuito salvo el consumo de OpenAI, que ya existía. Los límites de uso
(`RATE_LIMIT_*`) acotan ese gasto.

## Por qué el backend corre en el PC y no en la nube

La primera versión del backend se desplegó en **Render Free** (Docker, Oregón) con el
Blueprint `render.yaml`: el health check, Supabase, OpenAI, CORS y la autenticación
funcionaron, pero **la API de BCRPData respondió HTTP 403** a todas las consultas de series.

El 403 es la página de desafío JavaScript del WAF **Imperva (Incapsula)** que protege
`estadisticas.bcrp.gob.pe` (cabecera `X-Iinfo` con clasificación de bot). Imperva trata
como bot la petición HTTP que sale de la IP del proveedor en la nube. La misma petición
desde una conexión doméstica en Perú responde 200. Superar el desafío (simular un
navegador, rotar IP, resolverlo) sería evadir un control de bots, así que no se hizo.

Sin datos del BCRP no hay gráficos, por eso el backend corre en el PC del autor y se
expone con un túnel de Cloudflare. El servicio de Render quedó **suspendido**; el
Blueprint se conserva por si BCRPData deja de bloquear servidores en la nube (ver
"Alternativa: backend en Render").

| Pieza | Plataforma | Plan | Limitaciones |
|---|---|---|---|
| Frontend | Vercel | Hobby | Uso no comercial (válido para una tesis). |
| Backend | PC del autor + `cloudflared` | Gratis, sin cuenta | Solo funciona mientras el PC y las dos ventanas estén abiertos; la URL del túnel cambia en cada arranque. |
| Base de datos | Supabase | Free (ya existe) | Se pausa tras 7 días sin actividad: reactívala desde el panel. |

## Archivos de despliegue

- `backend/start_publico.ps1` — arranca la API en modo producción (límites activos, CORS
  cerrado) y el túnel, cada uno en su ventana.
- `backend/scripts/set_admin_password.py` — sincroniza la contraseña del `admin` en la BD con
  `ADMIN_PASSWORD` (el arranque solo crea el admin si no existe; no cambia uno ya creado).
- `backend/app/security/rate_limit.py` — límites de uso por IP y tope diario global.
- `backend/.env.example` — todas las variables, sin valores secretos.
- `render.yaml` y `backend/Dockerfile` — solo para la alternativa en Render.
- El frontend no necesita archivo de configuración en Vercel: basta con la carpeta raíz
  `frontend` y la variable `NEXT_PUBLIC_API_URL`.

## Variables del backend

Los secretos se leen de `backend/.env` (ignorado por git): `OPENAI_API_KEY`,
`DATABASE_URL`, `AUTH_SECRET` (32+ caracteres aleatorios) y `ADMIN_PASSWORD` (propia,
12+ caracteres). `start_publico.ps1` añade, solo para esa ejecución:

| Variable | Valor | Motivo |
|---|---|---|
| `APP_ENV` | `production` | La API no arranca si `AUTH_SECRET` es débil o `ADMIN_PASSWORD` es la de por defecto. |
| `CORS_ORIGINS` | URL exacta del frontend (`-FrontendOrigin`) | Solo ese origen puede llamar a la API desde el navegador. |
| `RATE_LIMIT_ENABLED` | `1` | Activa los límites (en desarrollo quedan desactivados). |
| `RATE_LIMIT_IP_HEADER` | `cf-connecting-ip` | IP real del visitante que pasa Cloudflare (sin ella todo el tráfico parecería venir de 127.0.0.1). |
| `RATE_LIMIT_QUERY_PER_MIN` / `_PER_DAY` | `6` / `60` | Consultas costosas por IP (`/query`, `/ask`, `/report`, `/visualize`). |
| `RATE_LIMIT_GLOBAL_PER_DAY` | `600` | Tope diario entre todas las IP: acota el gasto de OpenAI. |
| `SOURCES_CATALOG_INTERVAL_HOURS`, `DOC_INGEST_INTERVAL_HOURS` | `0` | Sin tareas programadas: la actualización de catálogos externos arranca ~2 min después de iniciar la API y la deja sin responder mientras corre (el login se queda en «Procesando…»). |
| `INEI_MICRODATOS` | `0` | Igual que lo anterior. |

Otros límites opcionales: `RATE_LIMIT_SUGGEST_PER_MIN` (40), `RATE_LIMIT_SUGGEST_PER_DAY`
(1500), `RATE_LIMIT_REGISTER_PER_DAY` (5), `CORS_ORIGIN_REGEX` (vistas previas de Vercel).

## Variables del frontend (Vercel)

| Variable | Valor |
|---|---|
| `BACKEND_URL_GIST` | `usuario/id` de un gist secreto con un archivo `backend.json` (`{"url": "https://…"}`). |
| `NEXT_PUBLIC_API_URL` | Dirección de respaldo si el gist no responde (sin `/` final). |

La URL del túnel rápido cambia en cada arranque. Para no redesplegar cada vez, el frontend la
consulta en tiempo de ejecución en `/api/backend-url` (`frontend/src/app/api/backend-url/route.ts`),
que lee el gist; `start_publico.ps1` escribe la URL nueva en el gist al abrir el túnel.
`NEXT_PUBLIC_API_URL`, en cambio, se fija al compilar: solo se usa si no hay gist.

## Pasos

### 0. Preparación (una vez)

1. Instala `cloudflared`: `winget install --id Cloudflare.cloudflared`.
2. En `backend/.env` pon un `AUTH_SECRET` aleatorio de 32+ caracteres y una
   `ADMIN_PASSWORD` propia de 12+ caracteres. Luego sincroniza el admin de la BD:
   `cd backend` y `python -m scripts.set_admin_password`.
3. Confirma que el catálogo está en Supabase: con la API en local,
   `GET http://127.0.0.1:8000/` debe mostrar `"catalog_source": "Supabase · series_metadata"`.
4. Sube la rama `despliegue` a GitHub.
5. Crea un gist secreto con un archivo `backend.json` (`gh gist create backend.json`) y guarda
   su id en `backend/.tunel_gist` (ignorado por git). `gh` debe tener sesión iniciada.

### 1. Backend en el PC + túnel

1. En PowerShell, desde la raíz del repositorio:
   `.\backend\start_publico.ps1 -FrontendOrigin https://<proyecto>.vercel.app`
   (la primera vez, antes de tener la URL de Vercel, se puede omitir el parámetro).
2. El script espera al túnel, muestra `https://<algo>.trycloudflare.com` y lo escribe en el
   gist. Comprueba `https://<algo>.trycloudflare.com/health` →
   `{"status":"ok","db_available":true}`.

### 2. Frontend en Vercel

1. Crea una cuenta en <https://vercel.com> (con GitHub), **Add New → Project** e importa
   `MacroAnalytics` (Vercel puede pedir un código de verificación por correo).
2. Vercel detecta backend y frontend: elige **Root Directory** `frontend` (preset Next.js).
3. **Environment Variables**: `BACKEND_URL_GIST = <usuario>/<id del gist>` y, como respaldo,
   `NEXT_PUBLIC_API_URL = https://<algo>.trycloudflare.com`.
4. **Build Command** (Settings → Build and Deployment → Override): `next build --webpack`.
   Con Turbopack (el compilador por defecto de Next 16) el build en Vercel falla de forma
   intermitente al resolver `next/font/google` («next/font/google queries have exactly one
   entry»); en local compila bien. Con webpack el build es estable.
5. **Deploy**. La importación usa la rama por defecto (`main`); después, en
   **Settings → Environments → Production → Branch Tracking**, cambia la rama a
   `despliegue` y vuelve a desplegar desde ella.
6. Anota la URL de producción (en uso: `https://macro-analytics-bay.vercel.app`).

### 3. Cerrar el CORS

Cierra la ventana de la API y vuelve a lanzar `start_publico.ps1` con
`-FrontendOrigin https://<proyecto>.vercel.app`. El túnel cambia de URL, pero el script la
publica en el gist y la web la toma sola en un par de minutos.

### 4. Comprobación final

1. Abre la URL de Vercel, regístrate con un usuario nuevo e inicia sesión.
2. Consulta en lenguaje natural, p. ej. *«¿Cómo evolucionó la inflación en el Perú en los
   últimos 5 años?»* → deben aparecer los gráficos y el informe.
3. Entra con `admin` y tu `ADMIN_PASSWORD` para comprobar el panel de administración.

## Operación

- **Disponibilidad**: la app pública solo responde mientras el PC está encendido y las dos
  ventanas abiertas. Si el PC se suspende, el frontend muestra errores de red.
- **URL cambiante**: cada arranque del túnel rápido da una URL nueva; `start_publico.ps1` la
  escribe en el gist y la web la toma sin redesplegar (puede tardar hasta dos minutos). Una URL
  realmente fija requiere un túnel con nombre (cuenta de Cloudflare y un dominio propio).
- **Actualizar el frontend**: `git push` a `despliegue` redepliega Vercel solo.
- **Actualizar el backend**: `git pull` en el PC y reinicia la ventana de la API.
- **Logs**: la ventana de la API; Vercel → proyecto → Deployments → Logs.

## Alternativa: backend en Render

`render.yaml` define un servicio Docker Free (512 MB; medido en local: ~340 MB al arrancar,
~370 MB tras una consulta). Funciona todo excepto BCRPData (403 de Imperva, ver arriba).
Si se reactiva: secretos en el panel (`OPENAI_API_KEY`, `DATABASE_URL`, `ADMIN_PASSWORD`,
`CORS_ORIGINS`), `AUTH_SECRET` lo genera Render, y hay que ejecutar
`set_admin_password` contra la BD si el admin ya existía. Se duerme tras 15 min sin tráfico.

## Seguridad (checklist de la tesis)

- [x] `AUTH_SECRET` aleatorio de 32+ caracteres; la API no arranca en producción si es débil.
- [x] `ADMIN_PASSWORD` propia y sincronizada en la BD (`set_admin_password`).
- [x] CORS restringido al dominio del frontend.
- [x] Límites de uso por IP real (`cf-connecting-ip`) y tope diario global en los endpoints que llaman a OpenAI.
- [x] Aviso en el pie de página y en el acceso: proyecto académico, no es un producto oficial del BCRP.
- [x] Ningún secreto en el repositorio (`backend/.env` sigue ignorado por git y Docker).
- [x] Usuarios de demostración de `scripts/seed_demo_users_ratings.py`: el repositorio no
      guarda sus contraseñas (se toman de `DEMO_PASSWORD` o se generan al azar).
