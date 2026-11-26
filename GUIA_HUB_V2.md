# AutoCAD Multi-IA Hub v2 — Dos versiones de AutoCAD en simultáneo

## Por qué fallaba la v1
| Problema | Efecto | Corrección en v2 |
|---|---|---|
| Buscaba `"autocad.application"` en la ROT, pero Windows registra las instancias como `!{CLSID}` | Nunca veía instancias ni dibujos sin guardar; solo los `.dwg` que en ese momento estuvieran registrados (por eso la lista "parpadeaba") | Detecta por el CLSID de **cada** versión instalada |
| `AutoCAD.Application` (sin versión) apunta solo a **2021** en este PC | 2026 quedaba invisible cuando ambas estaban abiertas | Prueba los ProgID versionados: `.24` (2021), `.25` / `.25.1` (2026) |
| Clave por nombre de archivo | `Dibujo1.dwg` en 2021 y en 2026 chocaban | Id único `año:nombre` → `2021:Dibujo1.dwg`, `2026:Dibujo1.dwg` |
| Sin caché | Si la ROT fallaba un instante, se perdía la conexión | Caché de instancias (COM en MTA) |
| Candado por plano | Falso paralelismo dentro de una misma instancia | Candado por **instancia**: 2021 y 2026 trabajan en paralelo real; las órdenes a la misma instancia se encolan |

## CLSID detectados en este PC
| ProgID | AutoCAD |
|---|---|
| `AutoCAD.Application` / `.24` | 2021 |
| `AutoCAD.Application.25` / `.25.1` | 2026 |

## Uso
1. Cierra el hub anterior y ejecuta con doble clic `C:\autocad_mcp\iniciar_hub.bat` (como **usuario normal**, nunca como Administrador).
2. Abre AutoCAD 2021 y AutoCAD 2026 normalmente (o pídele a la IA `iniciar_autocad(version="2021")` / `"2026"`).
3. En Antigravity: **MCP Servers → Refresh** y abre una conversación nueva para cargar las herramientas nuevas.

## Herramientas
| Herramienta | Qué hace |
|---|---|
| `listar_instancias` | Versiones conectadas, PID y número de planos |
| `listar_planos` | Todos los planos de todas las versiones con su `id` |
| `iniciar_autocad(version)` | Lanza y retiene una instancia de esa versión (conexión garantizada) |
| `abrir_plano(ruta, version)` | Abre un `.dwg` en la versión indicada |
| `dibujar_linea / dibujar_circulo / dibujar_texto` | Dibujo directo (parámetro `capa` opcional) |
| `mover_por_capa` | Desplaza todas las entidades de una capa |
| `ejecutar_comando` | Envía un comando o LISP (activa el plano antes) |
| `cargar_lisp(plano, ruta_lsp, comando)` | Carga un `.lsp` y ejecuta su comando |
| `guardar_plano(plano, ruta)` | Save / SaveAs |

## Ejemplo de trabajo simultáneo
```
listar_planos
cargar_lisp("2021:Dibujo1.dwg", "C:/.../diagrama_conexion_medidor_creg038.lsp", "MEDIDOR_CREG038")
dibujar_linea("2026:JAVA-ALTERNATIVO.dwg", 0, 0, 100, 0, "UNIFILAR")
```
Las dos órdenes corren en paralelo porque van a instancias distintas.

## Reglas de operación
- Todo como usuario normal: AutoCAD, el hub y la IA (si uno es Administrador, la ROT queda vacía).
- No dejar procesos `acad.exe` sin ventana (cuelgan el COM): ciérralos desde el Administrador de tareas.
- `SAVETIME = 0` y pulsar `ESC` antes de órdenes largas desde la IA.
- Volver a la v1: `C:\autocad_mcp\autocad_hub_v1_backup.py`.
