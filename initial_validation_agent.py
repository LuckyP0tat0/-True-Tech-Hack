import ollama
import subprocess

# Настройки
MODEL = "llama3:8b-instruct-q4_K_M"

def check_syntax(code):
    """Стандартная проверка синтаксиса через luac."""
    # Удаляем обертки lua{ }lua для проверки
    clean_code = code.replace("lua{", "").replace("}lua", "").strip()
    process = subprocess.run(
        ['luac', '-p', '-'], 
        input=clean_code.encode(), 
        capture_output=True
    )
    return process.returncode == 0, process.stderr.decode()

def critic_review(user_task, generated_code):
    """Агент-Критик проверяет соответствие правилам MWS Octapi."""
    prompt = f"""
    Ты — технический ревьюер кода Lua 5.5 для платформы MWS Octapi.
    Твоя задача: найти нарушения правил в сгенерированном коде.

    ПРАВИЛА:
    1. Использовать только wf.vars или wf.initVariables.
    2. Код обернут в lua{{ ... }}lua.
    3. НИКАКИХ print() или внешних библиотек (os, io).
    4. Использовать return для вывода.

    ЗАДАЧА ПОЛЬЗОВАТЕЛЯ: {user_task}
    КОД ДЛЯ ПРОВЕРКИ:
    {generated_code}

    Если код идеален, напиши только слово "ОДОБРЕНО".
    Если есть ошибки, перечисли их кратко.
    """
    
    response = ollama.chat(model=MODEL, messages=[{'role': 'system', 'content': prompt}])
    return response['message']['content']

def run_agent_cycle(user_query):
    # 1. Генерация (Агент-Программист)
    # Здесь вызывается ваш основной метод генерации...
    code = "lua{ return wf.vars.count + 1 }lua" # Пример
    
    # 2. Быстрая проверка синтаксиса
    is_valid, error = check_syntax(code)
    if not is_valid:
        return f"Ошибка синтаксиса: {error}. Отправка на исправление..."

    # 3. Логическая проверка (Агент-Критик)
    review = critic_review(user_query, code)
    if "ОДОБРЕНО" in review:
        return code
    else:
        # 4. Итерация исправления (если нужно)
        return f"Критик нашел ошибки: {review}. Перегенерация..."