#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

API_PORT="${API_PORT:-8000}"

PYTHON=""
for candidate in .venv/bin/python venv/bin/python python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON="$candidate"
    break
  fi
done

if [[ -z "$PYTHON" ]]; then
  echo "No se encontró Python. Crea un entorno virtual e instala requirements.txt."
  exit 1
fi

echo "MacroAnalytics - Backend"
echo "Iniciando API en http://127.0.0.1:${API_PORT}"
exec "$PYTHON" -m uvicorn main:app --host 127.0.0.1 --port "$API_PORT" --reload
