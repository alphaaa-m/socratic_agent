@echo off
setlocal

call :stop "Socratic Agent Backend - PRJ-6"
call :stop "Socratic Agent Frontend - PRJ-6"
endlocal
exit /b 0

:stop
taskkill /FI "WINDOWTITLE eq %~1" /T /F >nul 2>&1
if errorlevel 1 (
    echo No running server window found: %~1
) else (
    echo Stopped: %~1
)
exit /b 0
