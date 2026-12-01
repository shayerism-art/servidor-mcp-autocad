"""
SERVIDOR MCP AUTOCAD — Multi-IA & Multi-Version Hub (v2.1 Portable)
===================================================================
Servidor puente MCP (SSE / Streamable-HTTP / STDIO) compilable a un unico .exe
portable para cualquier PC con Windows 10/11 (sin requerir Python instalado).

Caracteristicas clave:
  1. Multi-version simultanea real: detecta todas las versiones de AutoCAD
     instaladas en cualquier PC (2013 a 2028+) leyendo dinamicamente sus CLSIDs
     en HKEY_CLASSES_ROOT y consultando ROT (!{CLSID} + .dwg) y GetActiveObject
     versionado.
  2. Planos guardados y sin guardar (Dibujo1 / Drawing1): enumera app.Documents
     de cada instancia activa.
  3. Identificador unico por plano "<anio>:<nombre>" (ej. "2021:Dibujo1.dwg",
     "2026:Dibujo1.dwg") para evitar colisiones entre versiones abiertas a la vez.
  4. COM en modo MTA + cache de instancias vivas + candado por proceso acad.exe
     (ejecucion paralela real entre distintas instancias/versiones).
  5. Prompt e instrucciones integradas en el protocolo MCP para que cualquier IA
     sepa conectarse y operar de forma segura.
"""
import argparse
import os
import socket
import sys
import time
import threading
import winreg

import pythoncom
import pywintypes
import win32com.client
import win32process

try:  # MCP 2.x
    from mcp.server.mcpserver import MCPServer as _MCP
except ImportError:  # MCP 1.x
    from mcp.server.fastmcp import FastMCP as _MCP

PROMPT_CONEXION_IA = (
    "Tienes acceso al servidor MCP 'autocad-hub' conectado en vivo a mis ventanas de AutoCAD "
    "(soporta varias instancias y versiones diferentes en simultaneo, ej. 2021 y 2026).\n"
    "Reglas obligatorias antes de actuar:\n"
    "1. Ejecuta primero 'listar_instancias' y 'listar_planos' para verificar que versiones "
    "de AutoCAD estan conectadas y los identificadores exactos ('id', ej. '2026:Dibujo1.dwg').\n"
    "2. Confirma conmigo sobre cual 'id' de plano vas a trabajar antes de dibujar, mover "
    "entidades o enviar comandos.\n"
    "3. Usa siempre el campo 'id' completo ('<anio>:<nombre>') al llamar herramientas para "
    "evitar ambiguedad cuando existan planos con el mismo nombre en distintas versiones.\n"
    "4. Si una version de AutoCAD requerida no aparece conectada, ofrece lanzarla con "
    "'iniciar_autocad(version=...)'."
)

mcp = _MCP(
    "Servidor-MCP-AutoCAD",
    instructions=PROMPT_CONEXION_IA,
    host="127.0.0.1",
    port=int(os.environ.get("AUTOCAD_HUB_PORT", "8000")),
)

RPC_E_CALL_REJECTED = -2147418111
RPC_E_SERVERCALL_RETRYLATER = -2147417846

# Mapa de version interna AutoCAD (R19..R26+) -> anio comercial
_VERSION_ANIO = {
    "19.0": "2013", "19.1": "2014", "20.0": "2015", "20.1": "2016",
    "21.0": "2017", "22.0": "2018", "23.0": "2019", "23.1": "2020",
    "24.0": "2021", "24.1": "2022", "24.2": "2023", "24.3": "2024",
    "25.0": "2025", "25.1": "2026", "26.0": "2027", "26.1": "2028",
}

_ANIO_A_SUFIJO = {
    "2013": "19", "2014": "19.1", "2015": "20", "2016": "20.1",
    "2017": "21", "2018": "22", "2019": "23", "2020": "23.1",
    "2021": "24", "2022": "24.1", "2023": "24.2", "2024": "24.3",
    "2025": "25", "2026": "25.1", "2027": "26", "2028": "26.1",
}

# ---------------------------------------------------------------------------
# Infraestructura COM
# ---------------------------------------------------------------------------
_tls = threading.local()


def _com_init():
    """Inicializa COM en modo MTA una sola vez por hilo."""
    if getattr(_tls, "ok", False):
        return
    try:
        pythoncom.CoInitializeEx(pythoncom.COINIT_MULTITHREADED)
    except pywintypes.com_error:
        pass
    _tls.ok = True


def _run_safe(func, *args, retries=100, delay=0.1):
    """Reintenta si AutoCAD esta ocupado (regenerando, comando activo, etc.)."""
    for _ in range(retries):
        try:
            return func(*args)
        except pywintypes.com_error as e:
            if e.hresult in (RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER):
                time.sleep(delay)
            else:
                raise
    raise TimeoutError("AutoCAD ocupado tras multiples reintentos COM (pulsa ESC en AutoCAD).")


def _pt(x, y, z=0.0):
    return win32com.client.VARIANT(
        pythoncom.VT_ARRAY | pythoncom.VT_R8, (float(x), float(y), float(z))
    )


def _progids_instalados() -> dict[str, str]:
    """Descubre dinamicamente todos los ProgID AutoCAD.Application* instalados en esta PC."""
    res: dict[str, str] = {}
    candidatos = [
        "AutoCAD.Application",
        *(f"AutoCAD.Application.{s}" for s in (
            "19", "19.1", "20", "20.1", "21", "22", "23", "23.1",
            "24", "24.0", "24.1", "24.2", "24.3",
            "25", "25.0", "25.1", "26", "26.0", "26.1",
        )),
    ]
    # Escaneo dinamico adicional de HKEY_CLASSES_ROOT para futuras versiones
    try:
        idx = 0
        while True:
            nombre = winreg.EnumKey(winreg.HKEY_CLASSES_ROOT, idx)
            idx += 1
            if nombre.lower().startswith("autocad.application"):
                if nombre not in candidatos:
                    candidatos.append(nombre)
    except OSError:
        pass

    for progid in candidatos:
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid + r"\CLSID") as k:
                clsid = winreg.QueryValue(k, None).strip().upper()
                if clsid:
                    res[progid] = clsid
        except OSError:
            continue
    return res


_PROGIDS = _progids_instalados()
_CLSIDS = set(_PROGIDS.values())


def _refrescar_registro():
    global _PROGIDS, _CLSIDS
    if not _PROGIDS:
        _PROGIDS = _progids_instalados()
        _CLSIDS = set(_PROGIDS.values())


# ---------------------------------------------------------------------------
# Registro de instancias (cache) y descubrimiento
# ---------------------------------------------------------------------------
_inst_lock = threading.RLock()
_instancias: dict[int, dict] = {}
_locks_inst: dict[int, threading.RLock] = {}


def _info_app(app):
    ver = str(_run_safe(lambda: app.Version))
    clave = ver[:4]
    anio = _VERSION_ANIO.get(clave, clave)
    hwnd = int(_run_safe(lambda: app.HWND))
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    return pid, anio, ver


def _registrar(app, propia=False):
    try:
        pid, anio, ver = _info_app(app)
    except Exception:
        return None
    with _inst_lock:
        if pid not in _instancias:
            _instancias[pid] = {"app": app, "anio": anio, "version": ver, "propia": propia}
            _locks_inst.setdefault(pid, threading.RLock())
    return pid


def _descubrir():
    """Combina 3 metodos: ROT por CLSID, ROT por archivo .dwg y GetActiveObject versionado."""
    _com_init()
    _refrescar_registro()

    with _inst_lock:
        for pid in list(_instancias):
            try:
                _ = _instancias[pid]["app"].Version
            except Exception:
                if not _instancias[pid]["propia"]:
                    _instancias.pop(pid, None)

    try:
        rot = pythoncom.GetRunningObjectTable()
        enum = rot.EnumRunning()
        while True:
            mon = enum.Next(1)
            if not mon:
                break
            try:
                ctx = pythoncom.CreateBindCtx(0)
                nombre = mon[0].GetDisplayName(ctx, None)
                up = nombre.upper()
                if up.startswith("!{") and up[1:39] in _CLSIDS:
                    obj = rot.GetObject(mon[0])
                    _registrar(win32com.client.Dispatch(obj.QueryInterface(pythoncom.IID_IDispatch)))
                elif up.endswith(".DWG"):
                    obj = rot.GetObject(mon[0])
                    doc = win32com.client.Dispatch(obj.QueryInterface(pythoncom.IID_IDispatch))
                    _registrar(doc.Application)
            except Exception:
                continue
    except Exception:
        pass

    for progid in _PROGIDS:
        try:
            _registrar(win32com.client.GetActiveObject(progid))
        except Exception:
            continue


def _planos() -> list[dict]:
    """Devuelve todos los documentos de todas las instancias con su id unico."""
    _descubrir()
    lista = []
    with _inst_lock:
        items = list(_instancias.items())
    for pid, inst in items:
        try:
            docs = _run_safe(lambda: inst["app"].Documents)
            n = int(_run_safe(lambda: docs.Count))
            for i in range(n):
                d = _run_safe(docs.Item, i)
                nombre = str(d.Name)
                try:
                    ruta = str(d.FullName) if str(d.Path) else ""
                except Exception:
                    ruta = ""
                lista.append({
                    "id": f"{inst['anio']}:{nombre}",
                    "nombre": nombre,
                    "autocad": inst["anio"],
                    "pid": pid,
                    "guardado_en_disco": bool(ruta),
                    "ruta": ruta or "(sin guardar en disco)",
                    "_doc": d,
                })
        except Exception:
            continue
    return lista


def _resolver(plano: str):
    """Acepta id '2021:Dibujo1.dwg', nombre 'Dibujo1.dwg' o ruta completa."""
    planos = _planos()
    p = plano.strip().lower()
    exactos = [x for x in planos if x["id"].lower() == p or x["ruta"].lower() == p]
    if not exactos:
        exactos = [x for x in planos if x["nombre"].lower() == p]
    if len(exactos) == 1:
        return exactos[0], None
    ids = [x["id"] for x in planos]
    if not exactos:
        return None, f"Plano '{plano}' no encontrado. Abiertos: {ids}"
    return None, (
        f"Nombre ambiguo '{plano}' (abierto en varias instancias/versiones). "
        f"Usa el id completo: {[x['id'] for x in exactos]}"
    )


def _app_de(info: dict):
    with _inst_lock:
        inst = _instancias.get(info["pid"])
    return inst["app"] if inst else None


def _esperar_inactivo(app, timeout: float = 120.0) -> bool:
    """Espera a que AutoCAD quede inactivo (sin comando/LISP en curso)."""
    if app is None:
        return True
    fin = time.time() + timeout
    while time.time() < fin:
        try:
            if bool(app.GetAcadState().IsQuiescent):
                return True
        except Exception:
            pass  # AutoCAD ocupado respondiendo COM: seguir esperando
        time.sleep(0.15)
    return False


def _activar_doc(app, doc, timeout: float = 15.0):
    """Activa el documento y espera a que sea realmente el ActiveDocument."""
    _esperar_inactivo(app)
    try:
        _run_safe(doc.Activate)
    except Exception:
        pass
    fin = time.time() + timeout
    while time.time() < fin:
        try:
            if app is None or str(app.ActiveDocument.Name) == str(doc.Name):
                break
        except Exception:
            pass
        time.sleep(0.1)
    _esperar_inactivo(app)


def _send_command(app, doc, cmd: str, intentos: int = 6):
    """SendCommand robusto: reactiva el plano y reintenta ante cualquier error COM
    transitorio (p. ej. 'Item.SendCommand' al cambiar de pestana entre envios)."""
    ultimo = None
    for n in range(intentos):
        try:
            _activar_doc(app, doc)
            _run_safe(doc.SendCommand, cmd)
            _esperar_inactivo(app)
            return
        except Exception as e:  # noqa: BLE001
            ultimo = e
            time.sleep(0.5 * (n + 1))
    raise RuntimeError(f"SendCommand fallo tras {intentos} intentos: {ultimo}")


def _con_plano(plano: str, accion, activar: bool = False) -> str:
    """Ejecuta 'accion(doc, info)' bajo el candado exclusivo de su instancia."""
    _com_init()
    info, err = _resolver(plano)
    if err:
        return err
    lock = _locks_inst.setdefault(info["pid"], threading.RLock())
    with lock:
        doc = info["_doc"]
        if activar:
            _activar_doc(_app_de(info), doc)
        return accion(doc, info)


def _publico(x: dict) -> dict:
    return {k: v for k, v in x.items() if not k.startswith("_")}


def _asegurar_capa(doc, capa: str):
    try:
        doc.Layers.Item(capa)
    except Exception:
        _run_safe(doc.Layers.Add, capa)


# ---------------------------------------------------------------------------
# Prompts MCP
# ---------------------------------------------------------------------------
@mcp.prompt()
def conectar_autocad() -> str:
    """Prompt oficial de activacion y seguridad para agentes de IA conectados a AutoCAD."""
    return PROMPT_CONEXION_IA


# ---------------------------------------------------------------------------
# Herramientas MCP
# ---------------------------------------------------------------------------
@mcp.tool()
def listar_instancias() -> list[dict]:
    """Lista las instancias de AutoCAD conectadas (version, anio, PID, n.º de planos)."""
    _descubrir()
    res = []
    with _inst_lock:
        items = list(_instancias.items())
    for pid, inst in items:
        try:
            n = int(_run_safe(lambda: inst["app"].Documents.Count))
        except Exception:
            n = -1
        res.append({
            "pid": pid,
            "autocad": inst["anio"],
            "version": inst["version"],
            "planos": n,
            "lanzada_por_hub": inst["propia"],
        })
    if not res:
        res.append({
            "aviso": (
                "Ninguna instancia visible en la tabla COM (ROT). Causas posibles: "
                "(1) El servidor fue iniciado desde una terminal oculta/aislada en vez del escritorio "
                "(ejecuta C:\\autocad_mcp\\iniciar_hub.bat directamente en Windows); "
                "(2) AutoCAD esta abierto como Administrador (abrelo como usuario normal); "
                "(3) No hay ningun AutoCAD abierto (usa iniciar_autocad)."
            ),
            "progids_instalados": list(_PROGIDS.keys()),
        })
    return res


@mcp.tool()
def listar_planos() -> list[dict]:
    """Lista TODOS los planos abiertos (guardados y sin guardar) en TODAS las versiones de AutoCAD.
    Usa siempre el campo 'id' (ej. '2026:Dibujo1.dwg') en las demas herramientas."""
    _com_init()
    return [_publico(x) for x in _planos()]


@mcp.tool()
def iniciar_autocad(version: str = "2026", visible: bool = True) -> str:
    """Lanza una instancia NUEVA de AutoCAD de la version indicada ('2021', '2024', '2026'...)
    y la retiene en el hub (conexion garantizada aunque la ROT falle)."""
    _com_init()
    _PROGIDS.update(_progids_instalados())
    _CLSIDS.update(_PROGIDS.values())

    suf = _ANIO_A_SUFIJO.get(version.strip(), version.strip())
    candidatos = [
        f"AutoCAD.Application.{suf}",
        f"AutoCAD.Application.{suf.split('.')[0]}",
        "AutoCAD.Application",
    ]
    for progid in candidatos:
        if progid not in _PROGIDS:
            continue
        try:
            app = win32com.client.DispatchEx(progid)
            for _ in range(120):
                try:
                    app.Visible = visible
                    break
                except pywintypes.com_error:
                    time.sleep(1)
            pid = _registrar(app, propia=True)
            return f"AutoCAD {version} iniciado ({progid}, PID {pid})."
        except Exception as e:
            return f"Error iniciando {progid}: {e}"
    return f"ProgID no instalado para '{version}'. Instalados en esta PC: {list(_PROGIDS)}"


@mcp.tool()
def abrir_plano(ruta: str, version: str = "") -> str:
    """Abre un archivo .dwg en la instancia de la version indicada (o en la primera disponible)."""
    _com_init()
    _descubrir()
    with _inst_lock:
        items = list(_instancias.items())
    if version:
        items = [i for i in items if i[1]["anio"] == version.strip()]
    if not items:
        return f"No hay instancia AutoCAD {version or ''} conectada. Usa iniciar_autocad."
    pid, inst = items[0]
    with _locks_inst.setdefault(pid, threading.RLock()):
        doc = _run_safe(inst["app"].Documents.Open, ruta)
        return f"Abierto en AutoCAD {inst['anio']}: id='{inst['anio']}:{doc.Name}'"


@mcp.tool()
def dibujar_linea(plano: str, x1: float, y1: float, x2: float, y2: float, capa: str = "") -> str:
    """Dibuja una linea entre (x1, y1) y (x2, y2) en el plano indicado (id, nombre o ruta)."""
    def a(doc, info):
        o = _run_safe(doc.ModelSpace.AddLine, _pt(x1, y1), _pt(x2, y2))
        if capa:
            _asegurar_capa(doc, capa)
            o.Layer = capa
        return f"Linea creada en {info['id']}."
    return _con_plano(plano, a)


@mcp.tool()
def dibujar_circulo(plano: str, x: float, y: float, radio: float, capa: str = "") -> str:
    """Dibuja un circulo en (x, y) con el radio indicado."""
    def a(doc, info):
        o = _run_safe(doc.ModelSpace.AddCircle, _pt(x, y), float(radio))
        if capa:
            _asegurar_capa(doc, capa)
            o.Layer = capa
        return f"Circulo creado en {info['id']}."
    return _con_plano(plano, a)


@mcp.tool()
def dibujar_texto(plano: str, texto: str, x: float, y: float, altura: float = 2.5, capa: str = "") -> str:
    """Inserta un texto de una linea en (x, y) con la altura indicada."""
    def a(doc, info):
        o = _run_safe(doc.ModelSpace.AddText, texto, _pt(x, y), float(altura))
        if capa:
            _asegurar_capa(doc, capa)
            o.Layer = capa
        return f"Texto creado en {info['id']}."
    return _con_plano(plano, a)


@mcp.tool()
def mover_por_capa(plano: str, capa: str, dx: float, dy: float) -> str:
    """Desplaza (dx, dy) todas las entidades de una capa del espacio modelo."""
    def a(doc, info):
        movidos = 0
        p1, p2 = _pt(0, 0), _pt(dx, dy)
        n = int(doc.ModelSpace.Count)
        for i in range(n):
            try:
                e = doc.ModelSpace.Item(i)
                if str(e.Layer).lower() == capa.lower():
                    _run_safe(e.Move, p1, p2)
                    movidos += 1
            except Exception:
                continue
        return f"Se movieron {movidos} entidades de '{capa}' en {info['id']}."
    return _con_plano(plano, a)


@mcp.tool()
def ejecutar_comando(plano: str, comando: str) -> str:
    """Envia un comando nativo de AutoCAD o expresion LISP al plano (lo activa antes)."""
    def a(doc, info):
        cmd = comando if comando.endswith((" ", "\n")) else comando + " "
        _send_command(_app_de(info), doc, cmd)
        return f"Comando enviado a {info['id']}: {cmd.strip()}"
    return _con_plano(plano, a)


@mcp.tool()
def ejecutar_en_varios(planos: list[str], comando: str) -> list[dict]:
    """Envia el MISMO comando/LISP a varios planos en UNA sola llamada.
    Paralelo real entre instancias distintas (ej. 2021 y 2026) y en cola segura
    dentro de cada instancia (evita el error 'Item.SendCommand')."""
    _com_init()
    cmd = comando if comando.endswith((" ", "\n")) else comando + " "
    grupos: dict[int, list[str]] = {}
    resultados: dict[str, dict] = {}
    for p in planos:
        info, err = _resolver(p)
        if err:
            resultados[p] = {"plano": p, "ok": False, "detalle": err}
        else:
            grupos.setdefault(info["pid"], []).append(info["id"])

    def worker(ids: list[str]):
        _com_init()
        for pid_plano in ids:
            t0 = time.time()
            try:
                def a(doc, info):
                    _send_command(_app_de(info), doc, cmd)
                    return "ok"
                _con_plano(pid_plano, a)
                resultados[pid_plano] = {"plano": pid_plano, "ok": True,
                                         "segundos": round(time.time() - t0, 1)}
            except Exception as e:  # noqa: BLE001
                resultados[pid_plano] = {"plano": pid_plano, "ok": False, "detalle": str(e)}

    hilos = [threading.Thread(target=worker, args=(ids,), daemon=True) for ids in grupos.values()]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    return list(resultados.values())


@mcp.tool()
def cargar_lisp(plano: str, ruta_lsp: str, comando: str = "") -> str:
    """Carga un archivo .lsp en el plano y opcionalmente ejecuta su funcion/comando."""
    ruta = ruta_lsp.replace("\\", "/")
    cmd = f'(load "{ruta}") '
    if comando:
        cmd += f"{comando}\n"
    def a(doc, info):
        _send_command(_app_de(info), doc, cmd)
        return f"LISP cargado en {info['id']}: {ruta}" + (f" + {comando}" if comando else "")
    return _con_plano(plano, a)


@mcp.tool()
def guardar_plano(plano: str, ruta: str = "") -> str:
    """Guarda el plano actual (Save) o lo guarda en una nueva ruta (SaveAs)."""
    def a(doc, info):
        if ruta:
            _run_safe(doc.SaveAs, ruta)
            return f"{info['id']} guardado como {ruta}"
        _run_safe(doc.Save)
        return f"{info['id']} guardado."
    return _con_plano(plano, a)


def _puerto_ocupado(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex((host, port)) == 0


def _buscar_puerto_libre(host: str, port_inicial: int, rango: int = 10) -> int:
    for p in range(port_inicial, port_inicial + rango):
        if not _puerto_ocupado(host, p):
            return p
    return port_inicial


def _iniciar_watchdog(intervalo: float = 20.0):
    """Hilo en segundo plano que refresca la deteccion de instancias AutoCAD
    periodicamente (limpia ventanas cerradas y detecta nuevas abiertas)."""
    def _loop():
        _com_init()
        while True:
            try:
                _descubrir()
            except Exception:
                pass
            time.sleep(intervalo)
    t = threading.Thread(target=_loop, name="autocad-watchdog", daemon=True)
    t.start()


def main():
    parser = argparse.ArgumentParser(description="Servidor MCP AutoCAD (Multi-IA & Multi-Version)")
    parser.add_argument("--host", default=os.environ.get("AUTOCAD_HUB_HOST", "127.0.0.1"),
                        help="Host de escucha (por defecto: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("AUTOCAD_HUB_PORT", "8000")),
                        help="Puerto TCP para SSE/HTTP (por defecto: 8000)")
    parser.add_argument("--auto-port", action="store_true",
                        help="Si el puerto esta ocupado, busca automaticamente el siguiente libre (8000..8009)")
    parser.add_argument("--refresh", type=float, default=float(os.environ.get("AUTOCAD_HUB_REFRESH", "20")),
                        help="Segundos entre refrescos automaticos de instancias AutoCAD (0 desactiva)")
    parser.add_argument("--transport", choices=["sse", "streamable-http", "stdio"], default="sse",
                        help="Transporte MCP: sse (multi-IA simultaneo), streamable-http o stdio")
    args = parser.parse_args()

    if args.refresh > 0:
        _iniciar_watchdog(args.refresh)

    if args.transport == "stdio":
        mcp.run(transport="stdio")
        return

    port = args.port
    if _puerto_ocupado(args.host, port):
        if args.auto_port:
            port = _buscar_puerto_libre(args.host, port)
        else:
            print(f"\n[AVISO] El puerto {port} ya esta en uso por otra instancia del servidor.")
            print("        Usa 'iniciar_hub.bat' para reiniciar limpiamente o pasa --auto-port.\n")
            if getattr(sys, "frozen", False):
                input("Presiona Enter para cerrar...")
            sys.exit(1)

    mcp.settings.host = args.host
    mcp.settings.port = port

    print("=" * 72)
    print("  SERVIDOR MCP AUTOCAD v2.2 (Portable Multi-IA & Multi-Version)")
    print("=" * 72)
    print(f"  Endpoint SSE  : http://{args.host}:{port}/sse")
    print(f"  Auto-refresco : cada {int(args.refresh)}s (watchdog COM activo)")
    print(f"  AutoCAD en PC : {', '.join(_PROGIDS.keys()) or 'Ninguno detectado aun en HKCR'}")
    print("  Modo          : Usuario estandar (NO ejecutar como Administrador)")
    print("  Detener       : Presiona Ctrl + C")
    print("=" * 72)

    try:
        mcp.run(transport=args.transport)
    except KeyboardInterrupt:
        sys.exit(0)
    except Exception as exc:
        print(f"\n[ERROR FATAL] {exc}\n", file=sys.stderr)
        if getattr(sys, "frozen", False):
            input("Presiona Enter para cerrar...")
        sys.exit(1)


if __name__ == "__main__":
    main()
