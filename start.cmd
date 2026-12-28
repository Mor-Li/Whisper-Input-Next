@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist .env (
    copy /-y env.example .env >nul || goto failed
    echo Configure Doubao, OpenAI or local whisper.cpp, save .env and close Notepad.
    start /wait "" notepad.exe .env
)
if exist "Whisper-Input-Next.exe" goto run
where uv >nul 2>&1 || (
    echo Install uv first: https://docs.astral.sh/uv/
    goto failed
)
uv sync --locked || goto failed
:run
if exist "Whisper-Input-Next.exe" (
    Whisper-Input-Next.exe
) else (
    .venv\Scripts\python.exe -X utf8 main.py
)
if "%errorlevel%"=="0" exit /b 0
if not "%errorlevel%"=="75" goto failed
timeout /t 2 /nobreak >nul
goto run
:failed
echo Check logs\app.log and .env for details.
pause
exit /b 1
