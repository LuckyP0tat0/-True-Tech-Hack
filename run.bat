@echo off
chcp 65001 >nul
echo.
echo ==========================================
echo  LocalScript Agent - System Startup
echo ==========================================
echo.

echo [1/4] Checking Ollama Model
echo ==========================================

REM Check if model exists
call ollama list | findstr "local_agent" >nul
if %ERRORLEVEL% equ 0 (
    echo [OK] Model local_agent already exists. Skipping build.
) else (
    echo [INFO] Model local_agent not found. Starting setup.
    
    echo [INFO] Pulling base model llama3:8b-instruct-q4_K_M
    call ollama pull llama3:8b-instruct-q4_K_M
    if %ERRORLEVEL% neq 0 (
        echo [ERROR] Failed to pull model. Is Ollama running?
        pause
        exit /b 1
    )

    echo [INFO] Creating local_agent from Modelfile
    call ollama create local_agent -f Modelfile
    if %ERRORLEVEL% neq 0 (
        echo [ERROR] Failed to create model.
        pause
        exit /b 1
    )
    echo [OK] Model local_agent is ready.
)

echo.
echo [2/4] Python Virtual Environment
echo ==========================================

if exist venv (
    echo [OK] venv found.
) else (
    echo [INFO] venv not found. Creating.
    python -m venv venv
    if %ERRORLEVEL% neq 0 (
        echo [ERROR] Failed to create venv.
        pause
        exit /b 1
    )
)

call venv\Scripts\activate.bat
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Failed to activate venv.
    pause
    exit /b 1
)

echo.
echo [3/4] Checking Dependencies
echo ==========================================
pip install -r requirements.txt --quiet

echo [INFO] Checking for CUDA support
python -c "import torch; exit(0 if torch.cuda.is_available() else 1)" >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [INFO] Installing PyTorch with CUDA 12.4 support
    pip install torch==2.4.1 torchvision==0.19.1 --index-url https://download.pytorch.org/whl/cu124
) else (
    echo [OK] GPU support confirmed.
)

echo.
echo [4/4] Starting API Server on port 8000
echo ==========================================
echo API: http://localhost:8000
echo Docs: http://localhost:8000/docs
echo.

uvicorn api:app --host 0.0.0.0 --port 8000

echo.
echo Server stopped.
pause
