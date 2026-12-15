@echo off
setlocal
title Socratic Agent Backend - PRJ-6
cd /d "%~dp0"

set "PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON%" goto rebuild_venv
"%PYTHON%" --version >nul 2>&1
if errorlevel 1 goto rebuild_venv
goto venv_ready

:rebuild_venv
echo The backend virtual environment is missing or points to a missing Python installation.
where uv >nul 2>&1
if errorlevel 1 (
    echo Install uv, then run this file again to rebuild the backend environment.
    goto startup_failed
)

echo Recreating backend virtual environment with Python 3.12 or newer...
uv venv --python ">=3.12" --clear
if errorlevel 1 goto startup_failed
echo Installing backend dependencies...
uv pip install -r requirements.txt
if errorlevel 1 goto startup_failed

:venv_ready
set "PYTHON=%~dp0.venv\Scripts\python.exe"

if not exist ".env" (
    echo Missing backend\.env. Create it from .env.example and configure it first.
    goto startup_failed
)

echo Applying database migrations...
"%PYTHON%" -m alembic upgrade head
if errorlevel 1 goto startup_failed

echo Seeding default subjects...
"%PYTHON%" scripts\seed.py
if errorlevel 1 goto startup_failed

echo Starting FastAPI at http://localhost:8000 ...
"%PYTHON%" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
goto finished

:startup_failed
echo.
echo Backend startup failed. Review the error above.
echo If migrations failed, check that PostgreSQL is running, the socratic_agent
echo database exists, and backend\.env contains valid local settings.
pause

:finished
endlocal
