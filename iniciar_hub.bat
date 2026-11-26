@echo off
setlocal
title SERVIDOR MCP AUTOCAD (Puerto 8000)
cd /d "%~dp0"

REM Libera el puerto 8000 si habia una instancia previa colgada
for /f "tokens=5" %%p in ('netstat -ano ^| findstr "127.0.0.1:8000" ^| findstr LISTENING') do (
    echo [INFO] Cerrando instancia previa en puerto 8000 ^(PID %%p^)...
    taskkill /PID %%p /F >nul 2>&1
)

if exist "%~dp0Servidor_MCP_AutoCAD.exe" (
    "%~dp0Servidor_MCP_AutoCAD.exe"
) else if exist "%~dp0dist\Servidor_MCP_AutoCAD.exe" (
    "%~dp0dist\Servidor_MCP_AutoCAD.exe"
) else if exist "%~dp0venv\Scripts\python.exe" (
    "%~dp0venv\Scripts\python.exe" "%~dp0autocad_hub.py"
) else (
    python "%~dp0autocad_hub.py"
)
pause
