# LocalScript — Локальная агентская система генерации Lua-кода

Агентская система для генерации Lua-кода на основе локальной LLM через Ollama.
Принимает задачу на русском или английском языке, возвращает готовый Lua-скрипт.

**Все данные остаются внутри контура — никаких внешних AI-сервисов.**

---

## Архитектура

```
Пользователь
  → Wrap (Java/Spring Boot, :8080)   — точка входа / Swagger UI
  → Python FastAPI агент (:8000)
      [1] RAG            — поиск похожих примеров в Curriculum_PDF
      [2] Агент-Программист (Ollama local_agent) — генерация Lua-кода
      [3] Валидация      — проверка обёртки lua{...}lua + запрещённых конструкций
      [4] luac           — синтаксическая проверка
      [5] Агент-Критик   (Ollama local_agent) — логический ревью кода
  → Lua-скрипт
```

---

## Требования

| Компонент | Версия |
|---|---|
| Python | 3.12 |
| Java JDK | 21+ |
| [Ollama](https://ollama.com/) | последняя |
| `luac` (Lua compiler) | для синтаксической валидации |
| NVIDIA GPU | 8 GB VRAM (опционально, работает и на CPU) |

---

## Быстрый старт

### ⚡ Однострочный запуск (Docker — рекомендуется)

**Требования:** Docker Desktop + NVIDIA Container Toolkit (для GPU)

```bash
docker compose up --build
```

Это единственная команда которая нужна жюри. Она автоматически:
1. Запустит **Ollama** с пробросом GPU
2. Скачает модель `llama3:8b-instruct-q4_K_M` *(только при первом запуске, ~5 GB)*
3. Создаст кастомную модель `local_agent` из `Modelfile`
4. Запустит **Python FastAPI** агент (порт 8000)
5. Запустит **Wrap** Java-сервис (порт 8080)

> ⚠️ Первый запуск занимает 10-30 минут (загрузка модели). Последующие — секунды.
> Данные модели хранятся в named volume `ollama_data` и не перескачиваются повторно.

**Проверить что всё поднялось:**
```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8080/wrap/generate \
     -H "Content-Type: application/json" \
     -d '{"prompt": "сложи все элементы wf.vars.numbers"}'
```

---

### Ручной запуск (без Docker)


**Windows:** скачать установщик с [ollama.com](https://ollama.com/)

**Linux:**
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama serve
```

---

### Шаг 2 — Загрузить модель

```bash
ollama pull llama3:8b-instruct-q4_K_M
```

> **Параметры запуска (зафиксированы для проверки):**
> `num_ctx=4096`, `num_predict=256`, `num_batch=1`, `num_parallel=1`
>
> Все параметры прописаны в `Modelfile` и применяются автоматически.

---

### Шаг 3 — Создать кастомную модель агента

```bash
ollama create local_agent -f Modelfile
```

---

### Шаг 4 — Запустить Python-агент

**Windows:**
```cmd
.\run.bat
```

**Linux / macOS:**
```bash
chmod +x run.sh && ./run.sh
```

Сервер запустится на `http://localhost:8000`.
Swagger UI: `http://localhost:8000/docs`

---

### Шаг 5 — Запустить Wrap (Java)

```bash
java -jar Wrap/build/libs/Wrap-0.0.1-SNAPSHOT.jar
```

или через Gradle:
```bash
cd Wrap && gradlew bootRun
```

Wrap запустится на `http://localhost:8080`.
Swagger UI: `http://localhost:8080/swagger-ui/index.html`

---

## API

### Через Wrap (основной интерфейс, порт 8080)

```http
POST http://localhost:8080/wrap/generate
Content-Type: application/json

{
  "prompt": "Напиши Lua-скрипт для суммирования всех элементов wf.vars.numbers"
}
```

Ответ:
```json
{
  "code": "lua{ local sum = 0\nfor _, v in ipairs(wf.vars.numbers) do sum = sum + v end\nreturn sum }lua"
}
```

---

### Прямой вызов Python API (порт 8000)

```http
POST http://localhost:8000/generate
Content-Type: application/json

{
  "prompt": "...",
  "context": "опциональный контекст или история предыдущих сообщений"
}
```

Ответ:
```json
{ "code": "lua{...}lua" }
```

```http
GET http://localhost:8000/health
```

---

## Формат генерируемого Lua-кода

Сгенерированный код всегда обёрнут в `lua{ ... }lua`:

```lua
lua{
  local result = wf.vars.value * 2
  return result
}lua
```

**Правила:**
- Данные из `wf.vars` или `wf.initVariables`
- Новые массивы через `_utils.array.new()`
- Запрещены: `os`, `io`, `debug`, `print()`, `require()`
- Возврат через `return`

---

## База знаний RAG

Папка `Curriculum_PDF/` содержит `.luax`-файлы с примерами задач и решений.  
При каждом запросе система автоматически подбирает похожие примеры и вставляет их в промпт.

Формат `.luax`-файлов:
```
Запрос пользователя:
<текст задачи>

{ "wf": { "vars": { ... } } }

Ожидаемый ответ:
lua{ ... }lua
```

---

## Порты системы

| Сервис | Порт | URL |
|---|---|---|
| Wrap (Java, точка входа) | 8080 | http://localhost:8080/wrap/generate |
| Swagger Wrap | 8080 | http://localhost:8080/swagger-ui/index.html |
| Python FastAPI | 8000 | http://localhost:8000/generate |
| Swagger Python | 8000 | http://localhost:8000/docs |
| Ollama | 11434 | http://localhost:11434/api/generate |

---

## VRAM и параметры запуска

Модель `llama3:8b-instruct-q4_K_M` занимает **~4.7 GB VRAM**.  
Параметры зафиксированы в `Modelfile` и гарантируют пиковое потребление **≤ 8 GB**:

| Параметр | Значение | Где задан |
|---|---|---|
| `num_ctx` | 4096 | `Modelfile` |
| `num_predict` | 256 | `Modelfile` |
| `num_batch` | 1 | `Modelfile` |
| `num_parallel` | 1 | `OLLAMA_NUM_PARALLEL=1` (env в Docker) |

> Все параметры применяются автоматически при `docker compose up`.

---

## Агентская сеть

Система реализует **двухагентный пайплайн** с циклом самокоррекции:

```
Запрос пользователя
  │
  ▼
[RAG] → топ-2 похожих примера из Curriculum_PDF/
  │
  ▼
[Агент-Программист] ← Ollama local_agent
  Генерирует lua{...}lua
  │
  ├─ [Валидация] — обёртка lua{...}lua + запрещённые конструкции
  ├─ [luac -p]   — синтаксическая проверка
  └─ [Агент-Критик] ← Ollama local_agent
       Проверяет соответствие задаче и правилам платформы
         │
         ├─ ОДОБРЕНО → вернуть код
         └─ замечание → перегенерация с подсказкой (до 3 попыток)
```

**Уточняющие вопросы:**  
Если запрос слишком короткий или размытый — модель задаёт 1-3 уточняющих вопроса на русском языке вместо генерации кода.

**Память диалога:**  
Агент хранит историю по `taskId` (до 10 ходов) — каждый следующий запрос учитывает контекст предыдущих сообщений.

---

## Первый запуск — что скачивается

| Компонент | Размер | Источник | Повторно? |
|---|---|---|---|
| `llama3:8b-instruct-q4_K_M` | ~4.9 GB | Ollama registry | Нет (volume `ollama_data`) |
| `paraphrase-multilingual-MiniLM-L12-v2` | ~90 MB | HuggingFace | Нет (volume `hf_cache`) |

> После первого `docker compose up` все компоненты остаются в Docker volumes.  
> Повторные запуски не требуют интернета.

---

## Критерии оценки и соответствие

| Критерий | Баллы | Реализация |
|---|---|---|
| Качество и корректность Lua-кода | 0–50 | RAG (24 примера) + luac синтаксис-чек + Агент-Критик |
| Агентность и итерации | 0–25 | Уточняющие вопросы + сессии + цикл до 3 попыток с подсказками |
| Локальность и воспроизводимость | 0–25 | Только Ollama + локальный SentenceTransformer, `docker compose up --build` |
