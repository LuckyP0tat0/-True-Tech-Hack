@echo off
chcp 65001 >nul
echo.
echo ==========================================
echo  LocalScript Agent - Быстрый запуск API
echo ==========================================
echo.

if not exist venv (
    echo [ОШИБКА] Виртуальное окружение не найдено!
    echo Запустите сначала run.bat для полной настройки.
    pause
    exit /b 1
)

echo [1/2] Активация окружения...
call venv\Scripts\activate.bat
if %ERRORLEVEL% neq 0 (
    echo [ОШИБКА] Не удалось активировать venv!
    pause
    exit /b 1
)

echo [2/2] Запуск сервера...
echo Адрес: http://localhost:8000
echo.

uvicorn api:app --host 0.0.0.0 --port 8000

echo.
pause
