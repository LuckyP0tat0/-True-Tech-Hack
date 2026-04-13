@echo off
chcp 65001 >nul
echo ==========================================
echo [1/3] Обновление/Сборка модели local_agent
echo ==========================================
:: Эта команда подтянет llama3:8b (если ее нет) и соберет вашу модель
ollama create local_agent -f Modelfile
if %ERRORLEVEL% neq 0 (
    echo [ОШИБКА] Не удалось собрать модель. Проверьте, запущено ли приложение Ollama!
    pause
    exit /b %ERRORLEVEL%
)

echo.
echo ==========================================
echo [2/3] Активация окружения Python
echo ==========================================
if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
) else (
    echo [ОШИБКА] Папка venv не найдена! Создайте виртуальное окружение.
    pause
    exit /b 1
)

echo.
echo ==========================================
echo [3/3] Передача запроса в Питоновский скрипт
echo ==========================================
:: %* передает все аргументы, которые вы напишете после run.bat
python test_ollama.py %*

echo.
pause
