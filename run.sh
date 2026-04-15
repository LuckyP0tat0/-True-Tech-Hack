#!/bin/bash

echo "=========================================="
echo " LocalScript Agent - Startup (macOS/Linux)"
echo "=========================================="

# 1. Проверка Python
if ! command -v python3 &> /dev/null; then
    echo "[ERROR] Python 3 не найден. Пожалуйста, установите его."
    exit 1
fi

# 2. Загрузка базовой модели и создание кастомного агента
echo ""
echo "[1/4] Загрузка базовой модели Ollama..."
ollama pull llama3:8b-instruct-q4_K_M
if [ $? -ne 0 ]; then
    echo "[ERROR] Не удалось загрузить модель."
    echo "Убедитесь что Ollama запущена: 'ollama serve'"
    exit 1
fi

echo "[INFO] Создание кастомной модели local_agent из Modelfile..."
ollama create local_agent -f Modelfile
if [ $? -ne 0 ]; then
    echo "[ERROR] Не удалось создать модель local_agent."
    exit 1
fi
echo "[OK] Модель local_agent готова."

# 3. Настройка виртуального окружения
echo ""
echo "[2/4] Настройка виртуального окружения Python..."
if [ ! -d "venv" ]; then
    echo "[INFO] Создание виртуального окружения..."
    python3 -m venv venv
fi

source venv/bin/activate

# 4. Установка зависимостей
echo ""
echo "[3/4] Установка зависимостей..."
pip install --upgrade pip --quiet
pip install -r requirements.txt --quiet

# Установка PyTorch с CUDA если есть NVIDIA GPU
if command -v nvidia-smi &> /dev/null; then
    echo "[INFO] NVIDIA GPU обнаружен, установка PyTorch с CUDA 12.4..."
    pip install torch==2.4.1 torchvision==0.19.1 --index-url https://download.pytorch.org/whl/cu124 --quiet
else
    echo "[INFO] GPU не обнаружен, используется CPU-версия PyTorch"
fi
echo "[OK] Зависимости установлены."

# 5. Запуск сервера
echo ""
echo "[4/4] Запуск Python API сервера на порту 8000..."
echo "Сервер будет доступен по адресу: http://localhost:8000"
echo "Документация API:               http://localhost:8000/docs"
echo ""
echo "Для остановки нажмите Ctrl+C"
echo ""

uvicorn api:app --host 0.0.0.0 --port 8000
