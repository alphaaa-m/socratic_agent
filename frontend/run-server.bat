@echo off
setlocal
title Socratic Agent Frontend - PRJ-6
cd /d "%~dp0"

where node >nul 2>&1
if errorlevel 1 (
    echo Node.js is required. Install Node.js 20 or newer.
    goto startup_failed
)

where npm >nul 2>&1
if errorlevel 1 (
    echo npm is required. Install Node.js 20 or newer.
    goto startup_failed
)

if not exist "node_modules\.bin\next.cmd" (
    echo Installing frontend dependencies...
    call npm install --fetch-retries=5 --fetch-retry-mintimeout=10000 --fetch-retry-maxtimeout=60000
    if errorlevel 1 goto startup_failed
)

if not exist "node_modules\.bin\next.cmd" goto startup_failed

echo Starting Next.js at http://localhost:3000 ...
call npm run dev -- --hostname 127.0.0.1 --port 3000
goto finished

:startup_failed
echo.
echo Frontend dependencies are missing. npm install must complete successfully before the app can start.
echo Check the network or proxy settings, then run run-app.bat again.
pause

:finished
endlocal
