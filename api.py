import re
import requests
import json
import logging
import subprocess
import os
from typing import Optional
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
OLLAMA_URL     = os.environ.get("OLLAMA_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL   = "local_agent"   # имя модели, собранной из Modelfile
RAG_TOP_K      = 2               # сколько примеров брать из RAG
MAX_RETRIES    = 3               # сколько раз переспрашивать модель если валидация не прошла
CRITIC_ENABLED = True            # включить Агент-Критик (второй агент для проверки логики)
SESSION_MAX_TURNS = 10           # максимум хранимых сообщений на сессию

# =====================================================================
# Хранилище сессий (в памяти, по taskId)
# Позволяет агенту помнить историю диалога без передачи context клиентом
# =====================================================================
from collections import defaultdict, deque
sessions: dict[str, deque] = defaultdict(lambda: deque(maxlen=SESSION_MAX_TURNS))

def session_get_context(task_id: str) -> str:
    """Возвращает историю диалога для taskId в виде текста."""
    history = sessions.get(task_id)
    if not history:
        return ""
    return "\n".join(history)

def session_append(task_id: str, role: str, text: str):
    """Добавляет сообщение в историю сессии."""
    sessions[task_id].append(f"[{role}]: {text}")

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
    Wrap кидает { model: "...", prompt: "...", taskId?: "..." }
    """
    model: str
    prompt: str
    stream: bool = False
    taskId: Optional[str] = None    # ID сессии для хранения истории диалога
    context: Optional[str] = None   # доп. контекст от клиента


class OllamaStyleResponse(BaseModel):
    """
    Формат ответа который ждёт Wrap — имитирует ответ Ollama.
    """
    response: str


class GenerateRequest(BaseModel):
    """Прямой запрос к нашему API (для тестов без Wrap)."""
    prompt: str
    taskId: Optional[str] = None    # ID сессии — агент запомнит историю диалога
    context: Optional[str] = None   # доп. контекст / история диалога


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
        resp = requests.post(OLLAMA_URL, json=payload, timeout=600)
        resp.raise_for_status()
        return resp.json().get("response", "")
    except requests.exceptions.ConnectionError:
        raise HTTPException(
            status_code=503,
            detail="Ollama не запущена. Запустите приложение Ollama или выполните 'ollama serve'."
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка при обращении к Ollama: {e}")


def extract_lua_block(code: str) -> str | None:
    """
    Извлекает содержимое первого блока lua{...}lua из строки.
    Использует regex чтобы корректно обработать случаи когда
    lua{ или }lua встречаются внутри комментариев LLM.
    Возвращает чистый Lua-код без обёртки или None если блок не найден.
    """
    match = re.search(r'lua\{(.*?)\}lua', code, re.DOTALL)
    if match:
        return match.group(1).strip()
    return None


def validate_lua_code(code: str) -> tuple[bool, str]:
    """
    Базовая валидация: проверяем что код содержит обёртку lua{...}lua
    и не содержит запрещённые конструкции.
    Возвращает (валидный, причина).
    """
    if not code or not code.strip():
        return False, "Пустой ответ от модели"

    # Проверяем наличие обёртки lua{...}lua через regex
    clean = extract_lua_block(code)
    if clean is None:
        return False, "Ответ не содержит обёртку lua{ ... }lua"

    # Проверяем запрещённые конструкции только внутри блока
    forbidden = ["require(", "os.", "io.", "debug.", "print("]
    for f in forbidden:
        if f in clean:
            return False, f"Код содержит запрещённую конструкцию: {f}"

    return True, "OK"


def check_syntax(code: str) -> tuple[bool, str]:
    """
    Синтаксическая проверка Lua-кода через luac.
    Извлекает содержимое блока lua{...}lua перед проверкой.
    Если luac не установлен — возвращает True (пропускаем шаг).
    """
    clean_code = extract_lua_block(code) or code.strip()
    try:
        process = subprocess.run(
            ['luac', '-p', '-'],
            input=clean_code.encode(),
            capture_output=True,
            timeout=10
        )
        if process.returncode == 0:
            return True, ""
        else:
            error = process.stderr.decode().strip()
            return False, error
    except FileNotFoundError:
        log.warning("[Синтаксис] luac не найден, пропускаем синтаксическую проверку")
        return True, ""
    except Exception as e:
        log.warning(f"[Синтаксис] Ошибка при проверке синтаксиса: {e}")
        return True, ""


def critic_review(user_task: str, generated_code: str) -> str:
    """
    Агент-Критик: второй агент проверяет соответствие кода правилам MWS Octapi.
    Возвращает "ОДОБРЕНО" если код верный, или краткое описание ошибок.
    """
    # Извлекаем все упомянутые пользователем wf.vars.* для проверки имён
    user_vars = re.findall(r'wf\.vars\.(\w+)', user_task)
    vars_check = ""
    if user_vars:
        vars_check = f"\n6. Используй ТОЧНО те имена переменных, которые указал пользователь: {', '.join('wf.vars.' + v for v in user_vars)}. Не используй другие имена."

    prompt = f"""Ты — технический ревьюер кода Lua 5.5 для платформы MWS Octapi.
Твоя задача: найти нарушения правил в сгенерированном коде.

ПРАВИЛА:
1. Использовать только wf.vars или wf.initVariables для доступа к данным.
2. Код обёрнут в lua{{ ... }}lua.
3. НИКАКИХ print() или внешних библиотек (os, io, debug, require).
4. Использовать return для вывода результата.
5. Новые массивы только через _utils.array.new().{vars_check}

ЗАДАЧА ПОЛЬЗОВАТЕЛЯ: {user_task}
КОД ДЛЯ ПРОВЕРКИ:
{generated_code}

Если код полностью соответствует правилам и решает задачу — напиши только слово "ОДОБРЕНО".
Если есть нарушения — кратко перечисли их одной строкой."""

    try:
        review = call_ollama(prompt)
        return review.strip()
    except Exception as e:
        log.warning(f"[Критик] Ошибка при вызове агента-критика: {e}")
        return "ОДОБРЕНО"  # при ошибке не блокируем pipeline


def build_prompt(user_prompt: str, rag_context: str, error_hint: str = "", context: str = "") -> str:
    """
    Собирает итоговый промпт для Ollama из:
    - пользовательского контекста (история / дополнительные данные)
    - RAG-контекста (похожие примеры)
    - запроса пользователя
    - (опционально) подсказки об ошибке при перегенерации
    """
    parts = []

    if context:
        parts.append(f"Контекст от пользователя:\n{context}")

    if rag_context:
        parts.append(f"Вот похожие примеры задач и решений для справки:\n{rag_context}")

    if error_hint:
        parts.append(f"ВАЖНО: предыдущая попытка была неверной. Причина: {error_hint}. Попробуй снова, строго следуя правилам.")

    parts.append(f"Задача пользователя: {user_prompt}")

    return "\n\n".join(parts)


def run_generation_pipeline(user_prompt: str, context: str = "") -> str:
    """
    Основной пайплайн (агентская сеть из двух агентов):
    1. RAG          — ищем похожие примеры из базы знаний
    2. Агент-Программист (Ollama) — генерирует Lua-код
    3. Базовая валидация         — проверка обёртки и запрещённых слов
    4. luac                      — синтаксическая проверка
    5. Агент-Критик  (Ollama)    — проверяет логику и соответствие задаче
    6. При ошибке — перегенерируем с подсказкой (до MAX_RETRIES раз)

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
        log.info(f"[Pipeline] Попытка {attempt}/{MAX_RETRIES}")

        # Шаг 2: строим промпт и зовём Ollama (Агент-Программист)
        prompt = build_prompt(user_prompt, rag_context, error_hint, context)
        result_code = call_ollama(prompt)
        log.info(f"[Программист] Получен ответ ({len(result_code)} символов)")

        # Шаг 3: базовая валидация обёртки и запрещённых конструкций
        is_valid, reason = validate_lua_code(result_code)
        if not is_valid:
            log.warning(f"[Валидация] Не пройдена: {reason}")
            error_hint = reason
            continue

        # Шаг 4: синтаксическая проверка через luac
        syn_ok, syn_err = check_syntax(result_code)
        if not syn_ok:
            log.warning(f"[Синтаксис] Ошибка: {syn_err}")
            error_hint = f"Синтаксическая ошибка Lua: {syn_err}"
            continue

        # Шаг 5: Агент-Критик (логический ревью)
        if CRITIC_ENABLED:
            log.info("[Критик] Запуск агента-критика...")
            review = critic_review(user_prompt, result_code)
            log.info(f"[Критик] Результат: {review[:120]}")
            if "ОДОБРЕНО" in review:
                clean = extract_lua_block(result_code)
                final = f"lua{{{clean}}}lua" if clean else result_code
                log.info(f"[Pipeline] Код одобрен на попытке {attempt}")
                return final
            else:
                log.warning(f"[Критик] Замечания: {review[:200]}")
                error_hint = f"Агент-Критик нашёл замечания: {review}"
                continue
        else:
            clean = extract_lua_block(result_code)
            final = f"lua{{{clean}}}lua" if clean else result_code
            log.info(f"[Pipeline] Успех на попытке {attempt} (критик отключён)")
            return final

    # Если все попытки неудачны — возвращаем очищенный ответ или последний сырой (если уточнения)
    log.error("[Pipeline] Все попытки исчерпаны, возвращаем последний ответ")
    clean = extract_lua_block(result_code)
    return f"lua{{{clean}}}lua" if clean else result_code

# =====================================================================
# Эндпоинты
# =====================================================================

@app.post("/api/generate", response_model=OllamaStyleResponse)
async def ollama_compat_generate(request: OllamaStyleRequest) -> OllamaStyleResponse:
    """
    Эндпоинт совместимый с API Ollama.
    На него переключает Wrap (Платон) через application.yaml.
    Принимает: { model, prompt, stream, context? }
    Возвращает: { response: "lua{...}lua" }
    """
    task_id = request.taskId or "default"
    log.info(f"[API] Запрос (Ollama-compat): prompt='{request.prompt[:80]}...'")
    # Достраиваем контекст из истории сессии
    session_ctx = session_get_context(task_id)
    combined_context = "\n".join(filter(None, [session_ctx, request.context or ""]))
    session_append(task_id, "Пользователь", request.prompt)
    code = run_generation_pipeline(request.prompt, context=combined_context)
    session_append(task_id, "Агент", code[:300])
    return OllamaStyleResponse(response=code)


@app.post("/generate", response_model=GenerateResponse)
async def direct_generate(request: GenerateRequest) -> GenerateResponse:
    """
    Прямой эндпоинт — для ручного тестирования.
    Принимает: { prompt: "...", taskId?: "id сессии", context?: "доп. данные" }
    Возвращает: { code: "lua{...}lua" }
    Session-based: история диалога хранится на сервере по taskId.
    """
    task_id = request.taskId or "default"
    log.info(f"[API] Запрос (прямой, session={task_id}): prompt='{request.prompt[:80]}...'")
    session_ctx = session_get_context(task_id)
    combined_context = "\n".join(filter(None, [session_ctx, request.context or ""]))
    session_append(task_id, "Пользователь", request.prompt)
    code = run_generation_pipeline(request.prompt, context=combined_context)
    session_append(task_id, "Агент", code[:300])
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
