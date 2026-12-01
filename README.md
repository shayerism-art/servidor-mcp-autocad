# SERVIDOR MCP AUTOCAD (`autocad-hub` v2.2 Portable)

Servidor puente **MCP (Model Context Protocol)** de alto rendimiento sobre **COM en Windows 10/11** que conecta múltiples agentes de IA (**Antigravity, Claude Desktop, Cursor, Cline, Windsurf, n8n**) en tiempo real con una o varias instancias abiertas de **AutoCAD (2013 a 2028+)** de manera simultánea.

Empaquetado como **ejecutable único portable (`Servidor_MCP_AutoCAD.exe`)**: funciona en **cualquier PC con Windows** sin necesidad de instalar Python ni librerías.

---

## Características Principales

- **Portable para cualquier PC (`.exe` standalone):** Descarga, descomprime y ejecuta `iniciar_hub.bat` o `Servidor_MCP_AutoCAD.exe`.
- **Multi-Versión simultánea real:** Detecta automáticamente cualquier versión instalada en el equipo (ej. **AutoCAD 2021 + AutoCAD 2026 abiertas al mismo tiempo**) escaneando dinámicamente los `CLSID` y `ProgID` versionados en el Registro de Windows.
- **Planos guardados y sin guardar:** Ve tanto archivos `.dwg` en disco como pestañas nuevas sin guardar (`Dibujo1`, `Drawing1`).
- **Identificador único anti-colisión (`<año>:<nombre>`):** Ejemplo `2021:Dibujo1.dwg` y `2026:Dibujo1.dwg`, evitando choques cuando dos versiones tienen planos con el mismo nombre.
- **Paralelismo seguro por proceso (`acad.exe`):** Candado independiente por instancia (`RLock` sobre COM `MTA`), espera de estado libre (`IsQuiescent`) y reintentos automáticos en `SendCommand` para evitar errores al cambiar de pestaña. Lo que envíes a AutoCAD 2021 y a AutoCAD 2026 corre en **paralelo real**; las órdenes a una misma instancia se encolan sin bloquear AutoCAD.
- **Watchdog COM automático (`--refresh 20`) y `--auto-port`:** Hilo en segundo plano que actualiza periódicamente las instancias abiertas/cerradas de AutoCAD sin reiniciar el servidor, y opción `--auto-port` para buscar puerto libre (`8000..8009`) si el puerto base está ocupado.
- **Prompt de seguridad integrado:** El servidor inyecta automáticamente las reglas de verificación (`listar_instancias` / `listar_planos`) en el protocolo MCP.

---

## Instalación Rápida en Cualquier PC (30 segundos)

1. Ve a la sección **[Releases](../../releases)** de este repositorio y descarga **`Servidor_MCP_AutoCAD_Portable_Windows.zip`** (o directamente `Servidor_MCP_AutoCAD.exe`).
2. Extrae la carpeta en una ruta fija, por ejemplo `C:\Servidor_MCP_AutoCAD\`.
3. Ejecuta **`iniciar_hub.bat`** como **usuario normal** *(nunca como Administrador)*. Verás:
   ```text
   SERVIDOR MCP AUTOCAD v2.2 (Portable Multi-IA & Multi-Version)
   Endpoint SSE  : http://127.0.0.1:8000/sse
   Auto-refresco : cada 20s (watchdog COM activo)
   ```
4. Abre tu(s) versión(es) de AutoCAD también como **usuario normal**.

---

## Configuración en tu Cliente de IA

### Modo A — Multi-IA en Simultáneo via SSE (Antigravity, Claude Desktop, Cline)
Permite conectar varias IAs o varias conversaciones al mismo tiempo contra el puerto `8000` (requiere Node.js / `npx`):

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
- **Antigravity:** Edita `~/.gemini/config/mcp_config.json`, pulsa **Refresh** en *MCP Servers* e inicia una conversación nueva.
- **Claude Desktop:** Edita `%APPDATA%\Claude\claude_desktop_config.json` y reinicia Claude Desktop.
- **Cursor / Windsurf / n8n (SSE directo):** Conecta directamente a `http://127.0.0.1:8000/sse` (`http://host.docker.internal:8000/sse` si n8n corre en Docker).

### Modo B — Cero Dependencias (Sin Node.js ni Python instalados)
Si en el PC destino no hay Node.js, el cliente MCP puede lanzar el `.exe` directamente por `stdio`:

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

---

## Prompt Oficial para Conectar las IAs

Copia y pega este prompt al iniciar tu chat con la IA (más variantes en [`PROMPT_CONEXION_IA.md`](./PROMPT_CONEXION_IA.md)):

> Tienes acceso al servidor MCP `autocad-hub` conectado en vivo a mis ventanas de AutoCAD (compatible con múltiples instancias y distintas versiones abiertas en simultáneo, como AutoCAD 2021, 2024 o 2026).
> Antes de dibujar, mover entidades o enviar comandos:
> 1. Ejecuta siempre `listar_instancias` y `listar_planos` para verificar qué versiones de AutoCAD están activas y obtener el `id` exacto de cada archivo (formato `<año>:<nombre.dwg>`, por ejemplo `2026:Dibujo1.dwg`).
> 2. Muéstrame los planos detectados y **confirma conmigo** sobre cuál `id` vas a trabajar.
> 3. Usa siempre el `id` completo (`<año>:<nombre.dwg>`) en todas las herramientas para evitar ambigüedad entre versiones.

---

## Herramientas Expuestas (`12 Tools` + `1 Prompt`)

| Herramienta | Descripción |
| :--- | :--- |
| `listar_instancias` | Muestra las instancias de AutoCAD conectadas (año, versión interna, PID, n.º de planos). |
| `listar_planos` | Lista todos los planos abiertos (guardados y sin guardar) en todas las versiones con su `id` único (`2026:Plano.dwg`). |
| `iniciar_autocad(version, visible)` | Lanza y retiene una instancia nueva de la versión indicada (`"2021"`, `"2024"`, `"2026"`). Conexión 100 % garantizada. |
| `abrir_plano(ruta, version)` | Abre un archivo `.dwg` en la versión de AutoCAD especificada. |
| `dibujar_linea(plano, x1, y1, x2, y2, capa)` | Dibuja una línea en ModelSpace creando la capa si no existe. |
| `dibujar_circulo(plano, x, y, radio, capa)` | Dibuja un círculo en `(x, y)` con el radio indicado. |
| `dibujar_texto(plano, texto, x, y, altura, capa)` | Inserta texto de una línea en `(x, y)`. |
| `mover_por_capa(plano, capa, dx, dy)` | Desplaza `(dx, dy)` todas las entidades de una capa. |
| `ejecutar_comando(plano, comando)` | Activa el plano y envía comandos nativos o expresiones AutoLISP (`SendCommand`). |
| `ejecutar_en_varios(planos, comando)` | Envía el mismo comando/LISP a varios planos en una sola llamada (paralelo entre instancias distintas y cola segura por PID). |
| `cargar_lisp(plano, ruta_lsp, comando)` | Carga un script `.lsp` en vivo y ejecuta opcionalmente su comando principal. |
| `guardar_plano(plano, ruta)` | Guarda cambios (`Save`) o guarda con nuevo nombre (`SaveAs`). |

---

## Buenas Prácticas y Solución de Problemas en Windows 11

1. **Regla de Oro de Permisos (UAC):** Tanto `Servidor_MCP_AutoCAD.exe` como AutoCAD deben abrirse como **usuario normal**. Si AutoCAD se ejecuta *"Como administrador"*, Windows 11 aísla su tabla COM (ROT) e impide la conexión.
2. **Línea de comandos despejada:** Presiona `ESC` en AutoCAD antes de lanzar operaciones pesadas desde la IA y configura `SAVETIME = 0` para evitar bloqueos durante autoguardados.
3. **Compilar desde código fuente (opcional):** Ejecuta `compilar_exe.bat` (requiere Python 3.11+ solo en la máquina de desarrollo; genera `dist\Servidor_MCP_AutoCAD.exe`).
