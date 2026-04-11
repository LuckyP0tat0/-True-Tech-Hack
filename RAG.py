import os
import torch
import torch.nn.functional as F
from sentence_transformers import SentenceTransformer

class RAGManager:
    def __init__(self, curriculum_path="Curriculum1", model_name="paraphrase-multilingual-MiniLM-L12-v2"):
        """
        Инициализация RAG менеджера.
        Используем GPU для векторного поиска.
        """
        self.curriculum_path = curriculum_path
        print(f"Загрузка модели {model_name} на GPU для векторного поиска...")
        self.model = SentenceTransformer(model_name, device="cuda")
        
        self.documents = []
        self._load_and_embed_documents()

    def _load_and_embed_documents(self):
        """
        Считываем все .luax файлы из Curriculum1, разбиваем на код и вывод,
        вычисляем их эмбеддинги.
        """
        if not os.path.exists(self.curriculum_path):
            print(f"Папка {self.curriculum_path} не найдена!")
            return

        print(f"Загрузка файлов из {self.curriculum_path}...")
        
        texts_to_embed = []
        
        for filename in os.listdir(self.curriculum_path):
            if filename.endswith(".luax"):
                filepath = os.path.join(self.curriculum_path, filename)
                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read()
                
                parts = content.split("<PROGRAM END>")
                if len(parts) >= 1:
                    code_part = parts[0].strip()
                    output_part = parts[1].strip() if len(parts) > 1 else ""
                    
                    # Для лучших совпадений лучше векторизовать код целиком
                    # Так как он маленький, этого будет достаточно
                    texts_to_embed.append(code_part)
                    
                    self.documents.append({
                        "filename": filename,
                        "code": code_part,
                        "output": output_part
                    })
        
        if not texts_to_embed:
            print("Нет файлов для RAG!")
            self.document_embeddings = None
            return

        print(f"Векторизация {len(texts_to_embed)} примеров...")
        # Получаем тензор с векторами (N, D)
        embeddings = self.model.encode(texts_to_embed, convert_to_tensor=True, device="cuda")
        self.document_embeddings = embeddings
        print("Векторизация завершена.")

    def retrieve(self, query: str, top_k: int = 2) -> str:
        """
        Поиск топ-K примеров кода для данного текста-запроса.
        Возвращает готовую строку для вставки в промпт Ollama.
        """
        if self.document_embeddings is None or len(self.documents) == 0:
            return ""

        # Переводим запрос тоже в вектор
        query_embedding = self.model.encode([query], convert_to_tensor=True, device="cuda")

        # Считаем косинусное сходство (1, D) x (N, D) -> (1, N)
        cos_scores = F.cosine_similarity(query_embedding, self.document_embeddings)
        
        # Находим топ K индексов
        top_k = min(top_k, len(self.documents))
        top_results = torch.topk(cos_scores, k=top_k)
        
        indices = top_results.indices.tolist()
        scores = top_results.values.tolist()
        
        # Формируем итоговую строку для промпта
        examples_str = ""
        for i, idx in enumerate(indices):
            doc = self.documents[idx]
            examples_str += f"Пример {i+1} (из файла {doc['filename']}, совпадение {scores[i]:.2f}):\n"
            examples_str += f"Код на Lua:\n```lua\n{doc['code']}\n```\n"
            if doc['output']:
                examples_str += f"Ожидаемый вывод:\n{doc['output']}\n"
            examples_str += "\n"
            
        return examples_str

if __name__ == "__main__":
    # Тестовые прогоны
    rag = RAGManager(curriculum_path="Curriculum1")
    
    test_queries = [
        "напиши цикл for от 1 до 5",
        "напиши функцию",
        "как посчитать сумму чисел?"
    ]
    
    for query in test_queries:
        print(f"\n==============================================")
        print(f"--- Запрос пользователя: '{query}' ---")
        result = rag.retrieve(query, top_k=2)
        print(result)