import requests
import json
from RAG import RAGManager

# Имя модели в Ollama, которую вы соберете (или уже собрали) из Modelfile
OLLAMA_MODEL = "local_agent"
OLLAMA_URL = "http://localhost:11434/api/generate"

def query_ollama(prompt: str, context: str):
    """
    Отправляет запрос в локально запущенную Ollama, склеивая RAG-контекст 
    и исходную задачу пользователя.
    """
    # Собираем промпт вместе с контекстом
    full_prompt = f"Контекст (похожие задачи и решения):\n{context}\n\nЗадача: {prompt}"
    
    print("--- Промпт, уходящий в Ollama ---")
    print(full_prompt)
    print("---------------------------------\n")
    
    # Тело запроса
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": full_prompt,
        "stream": False # Указываем False, чтобы получить ответ целиком, а не кусками (stream)
    }
    
    try:
        # Отправляем POST запрос к локальному API Ollama
        response = requests.post(OLLAMA_URL, json=payload)
        response.raise_for_status() # Проверяем, нет ли ошибок (напр. 404 или 500)
        
        result = response.json()
        return result.get("response", "[Пустой ответ]")
        
    except requests.exceptions.ConnectionError:
        return "❌ Ошибка: Ollama не запущена. Откройте приложение Ollama или выполните команду 'ollama serve'."
    except Exception as e:
        return f"❌ Возникла ошибка: {e}"

if __name__ == "__main__":
    # 1. Инициализируем наш RAG-менеджер
    print("[1/3] Запуск базы RAG...")
    rag = RAGManager(curriculum_path="Curriculum_PDF")
    
    # 2. Принимаем запрос из командной строки или используем дефолтный
    import sys
    if len(sys.argv) > 1:
        test_query = " ".join(sys.argv[1:])
    else:
        test_query = """Увеличивай значение переменной try_count_n на каждой итерации
{
  "wf": {
    "vars": {
      "emails": [
        "user1@example.com",
        "user2@example.com",
        "user3@example.com"
      ]
    }
  }
}"""
        
    print(f"\nТестовый запрос пользователя:\n{test_query}\n")
    
    # 3. Достаем контекст при помощи RAG
    print("[2/3] Поиск похожих решений...")
    rag_context = rag.retrieve(test_query, top_k=2)
    
    if not rag_context:
        print("Контекст не найден! (Продолжаем без него)")
    
    # 4. Отправляем все в Ollama
    print("\n[3/3] Генерация ответа через Ollama (это может занять время)...")
    agent_response = query_ollama(test_query, rag_context)
    
    print("\n================ ОТВЕТ МОДЕЛИ ================")
    print(agent_response)
    print("==============================================")
