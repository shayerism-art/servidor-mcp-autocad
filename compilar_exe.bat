@echo off
setlocal
title Compilador - Servidor MCP AutoCAD (.exe Portable)
cd /d "%~dp0"

if not exist "venv\Scripts\pyinstaller.exe" (
    echo [INFO] Creando entorno virtual e instalando dependencias...
    python -m venv venv
    call venv\Scripts\pip.exe install -r requirements.txt
)

echo [INFO] Compilando Servidor_MCP_AutoCAD.exe standalone...
venv\Scripts\pyinstaller.exe --noconfirm --clean --onefile --name Servidor_MCP_AutoCAD ^
  --collect-submodules mcp.server ^
  --collect-submodules mcp.shared ^
  --copy-metadata mcp ^
  --collect-all uvicorn ^
  --collect-all starlette ^
  --collect-all sse_starlette ^
  --collect-submodules win32com ^
  --hidden-import pythoncom ^
  --hidden-import pywintypes ^
  --hidden-import win32process ^
  --hidden-import win32timezone ^
  --hidden-import anyio._backends._asyncio ^
  --exclude-module tkinter ^
  --exclude-module pydoc ^
  --exclude-module pip ^
  autocad_hub.py

echo.
if exist "dist\Servidor_MCP_AutoCAD.exe" (
    echo [OK] Ejecutable generado en: dist\Servidor_MCP_AutoCAD.exe
) else (
    echo [ERROR] Fallo la compilacion.
)
pause
