#!/bin/bash
set -e

echo "==========================================="
echo " LocalScript Agent - Docker Container Start"
echo "==========================================="

OLLAMA_BASE="${OLLAMA_HOST:-http://ollama:11434}"

# ── Шаг 1: ждём готовности Ollama ───────────────────────────────────────────
echo "[1/3] Waiting for Ollama at ${OLLAMA_BASE}..."
until curl -sf "${OLLAMA_BASE}/api/tags" > /dev/null 2>&1; do
    echo "  Ollama not ready yet, retrying in 3s..."
    sleep 3
done
echo "[OK] Ollama is ready."

# ── Шаг 2: проверяем и создаём модель ───────────────────────────────────────
echo "[2/3] Checking for model 'local_agent'..."

if curl -sf "${OLLAMA_BASE}/api/tags" | grep -q '"local_agent"'; then
    echo "[OK] Model 'local_agent' already exists. Skipping setup."
else
    echo "[INFO] Model not found. Pulling llama3:8b-instruct-q4_K_M (4.9 GB, first run only)..."
    OLLAMA_HOST="${OLLAMA_BASE}" ollama pull llama3:8b-instruct-q4_K_M

    echo "[INFO] Creating model 'local_agent' from Modelfile..."
    OLLAMA_HOST="${OLLAMA_BASE}" ollama create local_agent -f /app/Modelfile

    echo "[OK] Model 'local_agent' is ready."
fi

# ── Шаг 3: запускаем FastAPI сервер ─────────────────────────────────────────
echo "[3/3] Starting FastAPI server on port 8000..."
echo "  API:  http://0.0.0.0:8000/generate"
echo "  Docs: http://0.0.0.0:8000/docs"
echo ""

exec uvicorn api:app --host 0.0.0.0 --port 8000
