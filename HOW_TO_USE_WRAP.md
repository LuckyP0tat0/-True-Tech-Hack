# Руководство по интеграции: Wrap (Java) + Python RAG-агент

## Обзор архитектуры всей системы

```
┌─────────────────────────────────────────────────────────────────────┐
│                         АГЕНТСКАЯ СИСТЕМА                           │
│                                                                     │
│  Платон                    ВЫ (Python)              Ollama          │
│                                                                     │
│  ┌──────────┐  POST       ┌────────────────────┐   ┌────────────┐  │
│  │  Wrap    │ ──────────► │  твой FastAPI       │   │  llama3    │  │
│  │ :8080    │             │  /api/generate      │   │  :11434    │  │
│  │          │ ◄────────── │  + RAGManager       │ ─►│            │  │
│  └──────────┘   WrapResp  │  + ValidationAgent  │   └────────────┘  │
│                           └────────────────────┘                   │
│                                    │                                │
│                           ┌────────▼────────┐                      │
│                           │  Curriculum_PDF  │                      │
│                           │  (.luax файлы)   │                      │
│                           └─────────────────┘                      │
└─────────────────────────────────────────────────────────────────────┘
```

**Что делает каждая часть:**
- **Wrap (Платон, Java/Spring Boot, порт 8080)** — принимает запрос от пользователя (с фронтенда или из Swagger) и перенаправляет его тебе
- **Твой Python сервис** — берёт prompt, обогащает его RAG-контекстом, отправляет в Ollama, валидирует ответ, возвращает результат
- **Ollama (порт 11434)** — локальная LLM (llama3/llama3:8b), генерирует Lua-код
- **RAGManager** — ищет похожие примеры в `Curriculum_PDF/*.luax` и вставляет их в промпт

---

## Шаг 1. Запуск Wrap (код Платона)

### Требования
- **Docker Desktop** — обязательно! Wrap ищет Docker Engine при старте. Без него — падает.
- **JDK 26** (или выше)
- **Ollama** запущена на `localhost:11434`

### Запуск
```cmd
:: 1. Убедись что Docker Desktop запущен (иконка в трее)

:: 2. Перейди в папку проекта Wrap (замени путь под свой)
cd d:\МТС\task-repo\Wrap

:: 3. Запусти через Gradle
gradlew bootRun
```

После запуска:
- **Wrap** занимает `localhost:8080`
- **Swagger UI** доступен по адресу: http://localhost:8080/swagger-ui/index.html#/wrap-controller/generate

### Смена модели (если не llama3)
Открой файл `Wrap/src/main/java/com/example/wrap/client/WrapClient.java`, найди строку:
```java
ollamaRequest.setModel("llama3"); // ТУТ ТУТ ТУТ ТУТ ТУТ ТУТ ТУТ
```
И замени `"llama3"` на нужную модель, например `"llama3:8b-instruct-q4_K_M"`.

---

## Шаг 2. Контракт API Wrap (что Платон тебе присылает и ждёт обратно)

### Входящий запрос от Wrap → тебе

Wrap делает `POST /wrap/generate` со следующим JSON телом:

```json
{
  "prompt": "Текст задачи пользователя на естественном языке"
}
```

**Класс:** `WrapRequest.java`
```java
public class WrapRequest {
    private String prompt; // Текст задачи на естественном языке
}
```

### Ответ который Wrap ждёт от тебя

```json
{
  "code": "lua{ return wf.vars.emails[#wf.vars.emails] }lua"
}
```

**Класс:** `WrapResponse.java`
```java
public class WrapResponse {
    private String code; // Сгенерированный Lua-код
}
```

---

## Шаг 3. Как подключить свой Python сервис вместо прямого вызова Ollama

Сейчас Wrap напрямую стучится в Ollama на `http://localhost:11434`. **Тебе нужно перехватить этот вызов** — либо:

### Вариант А: Изменить `application.yaml` Wrap (проще всего)
Поменяй в `Wrap/src/main/resources/application.yaml`:
```yaml
wrap:
  service:
    url: http://localhost:8000  # <- твой Python FastAPI вместо Ollama напрямую
```
И сделать эндпоинт `/api/generate` в твоём FastAPI, который принимает тот же формат что Ollama.

### Вариант Б: Твой Python сервис — независимый, и Wrap вызывает его напрямую
Wrap можно доработать, чтобы он слал запросы на твой Python API по-другому маршруту.

---

## Шаг 4. Шаблон твоего Python FastAPI сервиса

```python
from fastapi import FastAPI
from pydantic import BaseModel
from RAG import RAGManager
import requests, json

# ======================================================
# ИНИЦИАЛИЗАЦИЯ (один раз при старте, не на каждый запрос!)
# ======================================================
app = FastAPI()

print("Инициализация RAG системы...")
rag = RAGManager(curriculum_path="Curriculum_PDF")

OLLAMA_MODEL = "local_agent"   # имя твоей кастомной модели (из Modelfile)
OLLAMA_URL   = "http://localhost:11434/api/generate"


# ======================================================
# МОДЕЛИ ЗАПРОСОВ
# ======================================================
class WrapRequest(BaseModel):
    prompt: str          # Текст задачи от пользователя

class WrapResponse(BaseModel):
    code: str            # Сгенерированный Lua-код


# ======================================================
# ОСНОВНОЙ ЭНДПОИНТ
# ======================================================
@app.post("/wrap/generate", response_model=WrapResponse)
async def generate(request: WrapRequest) -> WrapResponse:
    
    # 1. Ищем похожие примеры через RAG
    rag_context = rag.retrieve(request.prompt, top_k=2)
    
    # 2. Собираем финальный промпт
    if rag_context:
        full_prompt = f"Контекст (похожие задачи и решения):\n{rag_context}\n\nЗадача: {request.prompt}"
    else:
        full_prompt = f"Задача: {request.prompt}"
    
    # 3. Отправляем в Ollama
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": full_prompt,
        "stream": False
    }
    response = requests.post(OLLAMA_URL, json=payload)
    response.raise_for_status()
    
    generated_code = response.json().get("response", "")
    
    # 4. (Опционально) Валидация через Агент-Критик
    # review = critic_review(request.prompt, generated_code)
    # if "ОДОБРЕНО" not in review:
    #     ... перегенерация с подсказкой ...
    
    # 5. Возвращаем результат в формате Wrap
    return WrapResponse(code=generated_code)


# ======================================================
# ЗАПУСК
# ======================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

Запуск:
```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

---

## Шаг 5. Порядок запуска всей системы

```
1. Запускаешь Docker Desktop (в трее должна появиться иконка)
2. Ollama запускается автоматически (или вручную: ollama serve)
3. Собираешь кастомную модель:
       ollama create local_agent -f Modelfile
4. Запускаешь свой Python сервис:
       cd d:\МТС\task-repo
       call venv\Scripts\activate
       uvicorn main:app --port 8000
5. Запускаешь Wrap Платона:
       cd d:\МТС\task-repo\Wrap
       gradlew bootRun
6. Идёшь в Swagger и проверяешь:
       http://localhost:8080/swagger-ui/index.html#/wrap-controller/generate
```

---

## Шаг 6. Использование RAGManager в твоём коде

### Импорт и инициализация
```python
from RAG import RAGManager

# Создаётся ОДИН РАЗ на весь жизненный цикл сервера
# Загружает модель (~470 МБ) на GPU
rag = RAGManager(curriculum_path="Curriculum_PDF")
```

### Поиск похожих примеров
```python
# user_prompt — строка с запросом пользователя
context_string = rag.retrieve(user_prompt, top_k=2)

# context_string — готовая строка для вставки в промпт, например:
# --- Пример 1 (из файла pdf_task_1.luax, совпадение 0.87) ---
# Запрос пользователя: Из полученного списка email получи последний...
# Ожидаемый ответ: return wf.vars.emails[#wf.vars.emails]
```

### Параметры
| Параметр | Тип | По умолчанию | Описание |
|----------|-----|-------------|----------|
| `query` | `str` | — | Текст запроса пользователя |
| `top_k` | `int` | `2` | Количество похожих примеров |

---

## Формат `.luax` файлов датасета

```
Запрос пользователя:
Из полученного списка email получи последний.

{
  "wf": {
    "vars": {
      "emails": ["user1@example.com", "user2@example.com", "user3@example.com"]
    }
  }
}

Ожидаемый ответ:
return wf.vars.emails[#wf.vars.emails]
```

Разделитель: строка `Ожидаемый ответ:` — RAG индексирует часть **до** разделителя.

---

## Правила Lua-кода для MWS Octapi (из системного промпта)

| Правило | Пример |
|---------|--------|
| Все данные — в `wf.vars` или `wf.initVariables` | `wf.vars.count`, `wf.initVariables.recallTime` |
| Код обёрнут в `lua{ ... }lua` | `lua{ return wf.vars.x + 1 }lua` |
| Возврат через `return` | `return result` |
| Новые массивы через `_utils.array.new()` | `local arr = _utils.array.new()` |
| Запрещены: `os`, `io`, `debug`, `print()`, JsonPath | ❌ `print("debug")` |
| Комментарии — только русские, ≤ 4 слов | `-- считаем сумму элементов` |

---

## Порты всей системы

| Сервис | Порт | URL |
|--------|------|-----|
| Wrap (Платон, Java) | 8080 | http://localhost:8080/wrap/generate |
| Swagger Wrap | 8080 | http://localhost:8080/swagger-ui/index.html |
| Твой Python FastAPI | 8000 | http://localhost:8000/wrap/generate |
| Ollama | 11434 | http://localhost:11434/api/generate |
