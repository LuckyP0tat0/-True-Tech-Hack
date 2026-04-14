#!/bin/bash

echo "=========================================="
echo " LocalScript Agent - Startup (macOS/Linux)"
echo "=========================================="

# 1. Проверка Python
if ! command -v python3 &> /dev/null
then
    echo "[ERROR] Python 3 не найден. Пожалуйста, установите его."
    exit 1
fi

# 2. Настройка виртуального окружения
if [ ! -d "venv" ]; then
    echo "[INFO] Создание виртуального окружения..."
    python3 -m venv venv
fi

source venv/bin/activate

# 3. Установка зависимостей
echo "[INFO] Проверка зависимостей..."
pip install --upgrade pip
pip install -r requirements.txt

# 4. Запуск сервера
echo ""
echo "[INFO] Запуск Python API сервера на порту 8000..."
echo "Сервер будет доступен по адресу: http://localhost:8000"
echo ""

python3 api.py
