@echo off
setlocal

set "PROJECT_ROOT=%~dp0"

if not exist "%PROJECT_ROOT%backend\.env" (
    echo Missing backend\.env.
    echo Create it from backend\.env.example and configure the local database and JWT secret.
    pause
    exit /b 1
)

if not exist "%PROJECT_ROOT%frontend\package.json" (
    echo Could not find frontend\package.json.
    pause
    exit /b 1
)

where node >nul 2>&1
if errorlevel 1 (
    echo Node.js is required. Install Node.js 20 or newer, then run this file again.
    pause
    exit /b 1
)

where npm >nul 2>&1
if errorlevel 1 (
    echo npm is required. Install Node.js 20 or newer, then run this file again.
    pause
    exit /b 1
)

start "Socratic Agent Backend - PRJ-6" /D "%PROJECT_ROOT%backend" "%ComSpec%" /k call run-server.bat
start "Socratic Agent Frontend - PRJ-6" /D "%PROJECT_ROOT%frontend" "%ComSpec%" /k call run-server.bat

echo Started the backend and frontend in separate windows.
echo Frontend: http://localhost:3000
echo Backend API docs: http://localhost:8000/docs
echo Close both windows or run stop-servers.bat to stop the servers.
endlocal
