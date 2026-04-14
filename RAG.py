import os
import torch
import torch.nn.functional as F
from sentence_transformers import SentenceTransformer

class RAGManager:
    def __init__(self, curriculum_path="Curriculum_PDF", model_name="paraphrase-multilingual-MiniLM-L12-v2"):
        # Автоматический выбор: CUDA -> MPS (Apple Mac) -> CPU
        if torch.cuda.is_available():
            self.device = "cuda"
        elif torch.backends.mps.is_available():
            self.device = "mps"
        else:
            self.device = "cpu"

        self.curriculum_path = curriculum_path
        
        # Определяем красивое имя для логов
        device_display = "[ GPU (CUDA) ]" if self.device == "cuda" else \
                         "[ GPU (Metal/MPS) ]" if self.device == "mps" else "[ CPU ]"

        print("\n" + "="*50)
        print(f" DEVICE STATUS: {device_display}")
        print(f" Loading model {model_name}...")
        print("="*50 + "\n")
        
        self.model = SentenceTransformer(model_name, device=self.device)
        
        self.documents = []
        self._load_and_embed_documents()

    def _load_and_embed_documents(self):
        """
        Считываем все .luax файлы из указанной директории,
        вычисляем их эмбеддинги по верхней части (запросу).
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
                
                parts = content.split("Ожидаемый ответ:")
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
        embeddings = self.model.encode(texts_to_embed, convert_to_tensor=True, device=self.device)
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
        query_embedding = self.model.encode([query], convert_to_tensor=True, device=self.device)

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
            examples_str += f"--- Пример {i+1} (из файла {doc['filename']}, совпадение {scores[i]:.2f}) ---\n"
            examples_str += f"{doc['code']}\n"
            if doc['output']:
                examples_str += f"\nОжидаемый ответ:\n{doc['output']}\n"
            examples_str += "\n"
            
        return examples_str

if __name__ == "__main__":
    # Инициализация RAG
    rag_manager = RAGManager()
    
    device_name = "GPU (CUDA)" if torch.cuda.is_available() else "CPU"
    print(f"\n[SYSTEM] Python Agent is fully initialized and running on: {device_name}\n")
    
    test_queries = [
        "как мне возвести переменную во вторую степень ?",
        "Мне нужно отсортировать элементы списка",
        "Мне нужно получить список e-mail"
    ]
    
    for query in test_queries:
        print(f"\n==============================================")
        print(f"--- Запрос пользователя: '{query}' ---")
        result = rag.retrieve(query, top_k=2)
        print(result)