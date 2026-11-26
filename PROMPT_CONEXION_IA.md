# Prompts Oficiales de Conexión para Agentes de IA (`autocad-hub`)

Copia y pega cualquiera de estos prompts al inicio de tu conversación en **Antigravity**, **Claude Desktop**, **Cursor**, **Windsurf**, **Cline** o **n8n** para que la IA se conecte de forma segura a tus ventanas abiertas de AutoCAD.

---

## 1. Prompt Estándar (Uso diario — 1 o varias versiones de AutoCAD)

> Tienes acceso al servidor MCP `autocad-hub` conectado en vivo a mis ventanas de AutoCAD (compatible con múltiples instancias y distintas versiones abiertas en simultáneo, como AutoCAD 2021, 2024 o 2026).
> Antes de dibujar, mover entidades o enviar comandos:
> 1. Ejecuta siempre `listar_instancias` y `listar_planos` para verificar qué versiones de AutoCAD están activas y obtener el `id` exacto de cada archivo (formato `<año>:<nombre.dwg>`, por ejemplo `2026:Dibujo1.dwg`).
> 2. Muéstrame los planos detectados y **confirma conmigo** sobre cuál `id` vas a trabajar.
> 3. Usa siempre el `id` completo (`<año>:<nombre.dwg>`) en todas las herramientas (`dibujar_linea`, `dibujar_circulo`, `dibujar_texto`, `mover_por_capa`, `ejecutar_comando`, `cargar_lisp`, `guardar_plano`) para evitar ambigüedad entre versiones.

---

## 2. Prompt para Trabajo en Paralelo (2 o más IAs / 2 versiones de AutoCAD a la vez)

Usa este prompt cuando tengas **dos agentes de IA trabajando al mismo tiempo**, asignándole una instancia/versión distinta a cada uno:

**Para el Agente IA #1 (ej. AutoCAD 2021):**
> Conéctate a `autocad-hub`, ejecuta `listar_instancias` y `listar_planos`, y trabaja **exclusivamente** sobre los planos cuya instancia sea AutoCAD **2021** (`id` que empiece por `2021:`). No toques ningún plano con prefijo `2026:`. Confírmame qué planos `2021:` ves abiertos antes de empezar.

**Para el Agente IA #2 (ej. AutoCAD 2026):**
> Conéctate a `autocad-hub`, ejecuta `listar_instancias` y `listar_planos`, y trabaja **exclusivamente** sobre los planos cuya instancia sea AutoCAD **2026** (`id` que empiece por `2026:`). No toques ningún plano con prefijo `2021:`. Confírmame qué planos `2026:` ves abiertos antes de empezar.

---

## 3. Prompt para Cargar y Ejecutar Rutinas AutoLISP (`.lsp`)

> Conéctate a `autocad-hub` y ejecuta `listar_planos`. Cuando te confirme el `id` del plano destino, usa la herramienta `cargar_lisp(plano="<id>", ruta_lsp="<ruta_completa.lsp>", comando="<NOMBRE_COMANDO>")` para inyectar y ejecutar la rutina directamente en vivo, y finaliza con `ejecutar_comando(plano="<id>", comando="_.ZOOM _E ")`.

---

## 4. Configuración JSON para conectar cualquier cliente MCP

### Opción A — Puente Multi-IA en simultáneo (SSE en `127.0.0.1:8000`)
Permite que **varias IAs a la vez** (ej. Antigravity + Claude Desktop + n8n) se conecten al mismo `Servidor_MCP_AutoCAD.exe` en ejecución:

```json
{
  "mcpServers": {
    "autocad-hub": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "http://127.0.0.1:8000/sse"
      ]
    }
  }
}
```
*(En clientes con soporte nativo de URL SSE como Cursor, Windsurf o n8n, coloca directamente `http://127.0.0.1:8000/sse`).*

### Opción B — Conexión Directa Cero Dependencias (`STDIO`, sin Node.js ni `npx`)
Si en otra PC **no tienes Node.js instalado** y solo usarás una IA a la vez, apunta directamente al ejecutable portable:

```json
{
  "mcpServers": {
    "autocad-hub": {
      "command": "C:\\Servidor_MCP_AutoCAD\\Servidor_MCP_AutoCAD.exe",
      "args": [
        "--transport",
        "stdio"
      ]
    }
  }
}
```
