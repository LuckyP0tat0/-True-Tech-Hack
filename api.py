import requests
import json
import logging
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from RAG import RAGManager

# =====================================================================
# Настройка логирования
# =====================================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger(__name__)

# =====================================================================
# Настройки — меняй здесь если нужно
# =====================================================================
OLLAMA_URL   = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "local_agent"   # имя модели собранной из Modelfile
RAG_TOP_K    = 2               # сколько примеров брать из RAG
MAX_RETRIES  = 2               # сколько раз переспрашивать модель если валидация не прошла

# =====================================================================
# Инициализация RAG при старте сервера (один раз, не на каждый запрос!)
# =====================================================================
log.info("Инициализация RAG системы...")
rag = RAGManager(curriculum_path="Curriculum_PDF")
log.info("RAG система готова.")

# =====================================================================
# FastAPI приложение
# =====================================================================
app = FastAPI(
    title="LocalScript Agent API",
    description="Локальный агент для генерации Lua-кода (RAG + Ollama + валидация)",
    version="1.0.0"
)

# =====================================================================
# Модели запросов и ответов
# =====================================================================

class OllamaStyleRequest(BaseModel):
    """
    Формат запроса который шлёт Wrap (Платон) — имитирует Ollama API.
    Wrap кидает { model: "...", prompt: "..." }
    """
    model: str
    prompt: str
    stream: bool = False


class OllamaStyleResponse(BaseModel):
    """
    Формат ответа который ждёт Wrap — имитирует ответ Ollama.
    """
    response: str


class GenerateRequest(BaseModel):
    """Прямой запрос к нашему API (для тестов без Wrap)."""
    prompt: str


class GenerateResponse(BaseModel):
    """Прямой ответ от нашего API."""
    code: str

# =====================================================================
# Вспомогательные функции
# =====================================================================

def call_ollama(prompt: str, model: str = OLLAMA_MODEL) -> str:
    """
    Отправляет промпт в Ollama и получает ответ.
    Возвращает текст ответа или бросает исключение.
    """
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False
    }
    try:
        resp = requests.post(OLLAMA_URL, json=payload, timeout=120)
        resp.raise_for_status()
        return resp.json().get("response", "")
    except requests.exceptions.ConnectionError:
        raise HTTPException(
            status_code=503,
            detail="Ollama не запущена. Запустите приложение Ollama или выполните 'ollama serve'."
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка при обращении к Ollama: {e}")


def call_ollama_critic(user_task: str, generated_code: str, model: str = OLLAMA_MODEL) -> str:
    """
    Агент-Критик проверяет соответствие кода правилам.
    Возвращает текст вердикта ("ОДОБРЕНО" или список ошибок).
    """
    prompt = f"""
    Ты — технический ревьюер кода Lua 5.5 для платформы MWS Octapi.
    Твоя задача: найти нарушения правил в сгенерированном коде.

    ПРАВИЛА:
    1. Использовать только wf.vars или wf.initVariables.
    2. Код должен быть обязательно обернут в lua{{ ... }}lua.
    3. НИКАКИХ print() или внешних библиотек (os, io).
    4. Использовать return для вывода результата.

    ЗАДАЧА ПОЛЬЗОВАТЕЛЯ: {user_task}
    КОД ДЛЯ ПРОВЕРКИ:
    {generated_code}

    Если код идеален и не содержит нарушений, напиши только одно слово: "ОДОБРЕНО".
    Если есть ошибки, перечисли их кратко, чтобы программист мог исправить.
    """
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False
    }
    try:
        resp = requests.post(OLLAMA_URL, json=payload, timeout=120)
        resp.raise_for_status()
        return resp.json().get("response", "")
    except Exception as e:
        log.error(f"[Критик] Ошибка при вызове Ollama: {e}")
        return f"Критик недоступен: {e}"

def validate_lua_code(user_prompt: str, code: str) -> tuple[bool, str]:
    """
    Валидация через Агента-Критика.
    Возвращает (валидный, причина).
    """
    if not code or not code.strip():
        return False, "Пустой ответ от модели"
        
    log.info("[Валидация] Агент-Критик проверяет результат...")
    review = call_ollama_critic(user_prompt, code)
    
    if "ОДОБРЕНО" in review.upper():
        return True, "OK"
    else:
        return False, review


def build_prompt(user_prompt: str, rag_context: str, error_hint: str = "") -> str:
    """
    Собирает итоговый промпт для Ollama из:
    - RAG-контекста (похожие примеры)
    - запроса пользователя
    - (опционально) подсказки об ошибке при перегенерации
    """
    parts = []

    if rag_context:
        parts.append(f"Вот похожие примеры задач и решений для справки:\n{rag_context}")

    if error_hint:
        parts.append(f"ВАЖНО: предыдущая попытка была неверной. Причина: {error_hint}. Попробуй снова, строго следуя правилам.")

    parts.append(f"Задача пользователя: {user_prompt}")

    return "\n\n".join(parts)


def run_generation_pipeline(user_prompt: str) -> str:
    """
    Основной пайплайн:
    1. RAG — ищем похожие примеры
    2. Ollama — генерируем код
    3. Валидация — проверяем результат
    4. При ошибке — перегенерируем с подсказкой (до MAX_RETRIES раз)

    Возвращает итоговый Lua-код.
    """
    # Шаг 1: получаем RAG-контекст
    log.info(f"[RAG] Поиск похожих примеров для запроса: '{user_prompt[:80]}...'")
    rag_context = rag.retrieve(user_prompt, top_k=RAG_TOP_K)
    if rag_context:
        log.info(f"[RAG] Найдено примеров: {RAG_TOP_K}")
    else:
        log.warning("[RAG] Контекст не найден, продолжаем без него")

    error_hint = ""
    result_code = ""

    for attempt in range(1, MAX_RETRIES + 1):
        log.info(f"[Ollama] Попытка генерации {attempt}/{MAX_RETRIES}")

        # Шаг 2: строим промпт и зовём Ollama
        prompt = build_prompt(user_prompt, rag_context, error_hint)
        result_code = call_ollama(prompt)

        log.info(f"[Ollama] Получен ответ ({len(result_code)} символов)")

        # Шаг 3: валидируем ответ
        is_valid, reason = validate_lua_code(user_prompt, result_code)
        if is_valid:
            log.info(f"[Валидация] Успех на попытке {attempt}")
            return result_code
        else:
            log.warning(f"[Валидация] Ошибка: {reason}. Перегенерация...")
            error_hint = reason

    # Если все попытки неудачны — возвращаем последний ответ как есть
    log.error("[Валидация] Все попытки исчерпаны, возвращаем последний ответ")
    return result_code

# =====================================================================
# Эндпоинты
# =====================================================================

@app.post("/api/generate", response_model=OllamaStyleResponse)
async def ollama_compat_generate(request: OllamaStyleRequest) -> OllamaStyleResponse:
    """
    Эндпоинт совместимый с API Ollama.
    На него переключает Wrap (Платон) когда ты меняешь application.yaml.
    Принимает: { model, prompt, stream }
    Возвращает: { response: "lua{...}lua" }
    """
    log.info(f"[API] Запрос (Ollama-compat): prompt='{request.prompt[:80]}...'")
    code = run_generation_pipeline(request.prompt)
    return OllamaStyleResponse(response=code)


@app.post("/generate", response_model=GenerateResponse)
async def direct_generate(request: GenerateRequest) -> GenerateResponse:
    """
    Прямой эндпоинт — для ручного тестирования.
    Принимает: { prompt: "..." }
    Возвращает: { code: "lua{...}lua" }
    """
    log.info(f"[API] Запрос (прямой): prompt='{request.prompt[:80]}...'")
    code = run_generation_pipeline(request.prompt)
    return GenerateResponse(code=code)


@app.get("/health")
async def health_check():
    """Проверка что сервис живой."""
    return {"status": "ok", "rag_docs": len(rag.documents)}


# =====================================================================
# Точка входа
# =====================================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=False)
