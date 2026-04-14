@echo off
chcp 65001 >nul
echo.
echo ==========================================
echo  LocalScript Agent - Запуск системы
echo ==========================================
echo.

echo [1/4] Сборка кастомной модели local_agent...
echo ==========================================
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
if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
    echo [OK] Окружение активировано.
) else (
    echo [ОШИБКА] Папка venv не найдена!
    echo Создайте окружение командой: python -m venv venv
    echo Затем установите зависимости: pip install -r requirements.txt
    pause
    exit /b 1
)

echo.
echo [3/4] Проверка зависимостей Python...
echo ==========================================
pip install fastapi uvicorn requests sentence-transformers torch --quiet
if %ERRORLEVEL% neq 0 (
    echo [ПРЕДУПРЕЖДЕНИЕ] Некоторые зависимости не установились. Продолжаем...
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
