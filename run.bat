@echo off
chcp 65001 >nul
echo.
echo ==========================================
echo  LocalScript Agent - Запуск системы
echo ==========================================
echo.

echo [1/4] Загрузка и сборка кастомной модели...
echo ==========================================

echo [INFO] Загрузка базовой модели (может занять несколько минут при первом запуске)...
ollama pull llama3:8b-instruct-q4_K_M
if %ERRORLEVEL% neq 0 (
    echo.
    echo [ОШИБКА] Не удалось загрузить модель!
    echo Убедитесь что Ollama запущена (иконка в трее или 'ollama serve' в другом окне)
    pause
    exit /b %ERRORLEVEL%
)

echo [INFO] Создание кастомной модели local_agent из Modelfile...
ollama create local_agent -f Modelfile
if %ERRORLEVEL% neq 0 (
    echo.
    echo [ОШИБКА] Не удалось собрать модель!
    echo Убедитесь что Ollama запущена (иконка в трее или 'ollama serve' в другом окне)
    pause
    exit /b %ERRORLEVEL%
)
echo [OK] Модель local_agent готова.


echo.
echo [2/4] Активация виртуального окружения Python...
echo ==========================================

REM Проверка: существует ли venv и подходит ли он под Python 3.12
if exist venv (
    venv\Scripts\python -c "import sys; exit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>&1
    if %ERRORLEVEL% neq 0 (
        echo [ПРЕДУПРЕЖДЕНИЕ] Текущее окружение venv несовместимо. Пересоздаю под Python 3.12...
        rmdir /s /q venv
        py -3.12 -m venv venv
    )
) else (
    echo [ИНФО] Окружение не найдено. Создаю venv под Python 3.12...
    py -3.12 -m venv venv
)

if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
    echo [OK] Окружение активировано.
) else (
    echo [ОШИБКА] Не удалось создать или активировать venv!
    pause
    exit /b 1
)

echo.

echo.
echo [3/4] Проверка зависимостей Python (GPU-ready)...
echo ==========================================
pip install -r requirements.txt --quiet
if %ERRORLEVEL% neq 0 (
    echo [ПРЕДУПРЕЖДЕНИЕ] Некоторые общие зависимости не установились.
)

echo [ИНФО] Установка оптимизированной версии PyTorch для GPU...
pip install torch==2.4.1 torchvision==0.19.1 --index-url https://download.pytorch.org/whl/cu124
if %ERRORLEVEL% neq 0 (
    echo [ОШИБКА] Не удалось установить PyTorch с поддержкой CUDA.
    echo Система попробует работать в режиме CPU.
    pause
)
echo [OK] Зависимости проверены.

echo.
echo [4/4] Запуск Python API сервера на порту 8000...
echo ==========================================
echo Сервер будет доступен по адресу: http://localhost:8000
echo Документация API:               http://localhost:8000/docs
echo.
echo ВНИМАНИЕ: Wrap (Платон) должен быть настроен на порт 8000
echo           (Wrap/src/main/resources/application.yaml -> url: http://localhost:8000)
echo.
echo Для остановки сервера нажмите Ctrl+C
echo.

uvicorn api:app --host 0.0.0.0 --port 8000

echo.
pause
