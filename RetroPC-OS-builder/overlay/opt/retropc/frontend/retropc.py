#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RetroPC OS - frontend a pantalla completa para emuladores de ordenadores
clasicos (anos 70, 80 y 90). Pensado para Raspberry Pi 2 Model B.

Controles
  Teclado:  flechas = mover | Enter = aceptar | Esc/Retroceso = volver
            F1 / Tab = menu   | F2 = info del sistema | RePag/AvPag = saltar
  Mando:    cruceta/stick = mover | A = aceptar | B = volver
            START = menu | SELECT = info | L/R = saltar pagina
  Dentro de un emulador: SELECT+START (mando) o Ctrl+Mayus+Q (teclado)
  vuelve al menu.
"""
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

VERSION = "1.0"
BASE = os.environ.get("RETROPC_BASE", "/opt/retropc")
SHARE = os.environ.get("RETROPC_SHARE", os.path.expanduser("~/share"))
ROMS = os.path.join(SHARE, "roms")
BIOS = os.path.join(SHARE, "bios")
LOGS = os.path.join(SHARE, "logs")
RUNNER = os.path.join(BASE, "launchers", "run.sh")
FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
FONT_BOLD_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

# Paleta "fosforo" + fondo oscuro
BG = (10, 12, 18)
BG2 = (20, 24, 34)
PANEL = (26, 31, 44)
FG = (225, 230, 240)
DIM = (120, 130, 150)
ACCENT = (64, 255, 140)
AMBER = (255, 184, 64)
RED = (240, 80, 80)

EXIT_SHELL = 3


def hexcol(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0
    return "%.1f TB" % n


def log(msg):
    try:
        os.makedirs(LOGS, exist_ok=True)
        with open(os.path.join(LOGS, "frontend.log"), "a") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


# --------------------------------------------------------------------------
# Datos
# --------------------------------------------------------------------------
def load_systems(path=None):
    path = path or os.path.join(BASE, "systems.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["systems"]


def emulator_available(system):
    bins = system.get("binary") or []
    if not bins:
        return True
    extra = ["/usr/games", "/usr/local/bin", "/usr/local/games", "/opt/caprice32"]
    path = os.environ.get("PATH", "") + ":" + ":".join(extra)
    return any(shutil.which(b, path=path) for b in bins)


def scan_games(system, roms_root=None):
    """Devuelve lista de (nombre_mostrado, ruta) ordenada alfabeticamente."""
    root = os.path.join(roms_root or ROMS, system["id"])
    exts = tuple(e.lower() for e in system.get("extensions", []))
    out = []
    if not os.path.isdir(root):
        return out
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        # Carpetas-juego (p.ej. "Monkey Island.pc") se tratan como un unico titulo
        if system.get("dirs"):
            keep = []
            for d in dirnames:
                if d.lower().endswith(exts):
                    full = os.path.join(dirpath, d)
                    out.append((os.path.splitext(d)[0], full))
                else:
                    keep.append(d)
            dirnames[:] = keep
        for fn in filenames:
            if fn.startswith("."):
                continue
            if fn.lower().endswith(exts):
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, root)
                name = os.path.splitext(rel)[0].replace(os.sep, " / ")
                out.append((name, full))
    out.sort(key=lambda t: t[0].lower())
    return out


def check_bios(systems, bios_root=None):
    rows = []
    root = bios_root or BIOS
    for s in systems:
        for b in s.get("bios", []):
            p = os.path.join(root, b["file"])
            if b["file"].endswith("/"):
                ok = os.path.isdir(p) and bool(os.listdir(p))
            else:
                ok = os.path.isfile(p) and os.path.getsize(p) > 0
            rows.append((s["name"], b["file"], b["desc"], b.get("required", False), ok))
    return rows


def ip_address():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "sin red"


def cpu_temp():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return "%.1f °C" % (int(f.read().strip()) / 1000.0)
    except (OSError, ValueError):
        return "n/d"


def mem_info():
    try:
        info = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                info[k] = int(v.split()[0]) * 1024
        return "%s libres de %s" % (human_size(info["MemAvailable"]), human_size(info["MemTotal"]))
    except (OSError, KeyError, ValueError):
        return "n/d"


def disk_info():
    try:
        u = shutil.disk_usage(SHARE if os.path.isdir(SHARE) else "/")
        return "%s libres de %s" % (human_size(u.free), human_size(u.total))
    except OSError:
        return "n/d"


# --------------------------------------------------------------------------
# Entrada unificada teclado + mando
# --------------------------------------------------------------------------
UP, DOWN, LEFT, RIGHT, OK, BACK, MENU, INFO, PGUP, PGDN = (
    "up", "down", "left", "right", "ok", "back", "menu", "info", "pgup", "pgdn")

KEYMAP = {
    pygame.K_UP: UP, pygame.K_DOWN: DOWN, pygame.K_LEFT: LEFT, pygame.K_RIGHT: RIGHT,
    pygame.K_RETURN: OK, pygame.K_KP_ENTER: OK, pygame.K_SPACE: OK,
    pygame.K_ESCAPE: BACK, pygame.K_BACKSPACE: BACK,
    pygame.K_F1: MENU, pygame.K_TAB: MENU, pygame.K_F2: INFO,
    pygame.K_PAGEUP: PGUP, pygame.K_PAGEDOWN: PGDN,
}
# Distribucion tipica (Xbox/8BitDo/clones SNES USB). Configurable en pad.json
DEFAULT_PAD = {"ok": [0], "back": [1], "menu": [7, 9], "info": [6, 8], "pgup": [4], "pgdn": [5]}


class Input:
    REPEAT_DELAY = 0.35
    REPEAT_RATE = 0.07

    def __init__(self):
        self.pad = dict(DEFAULT_PAD)
        try:
            with open(os.path.join(SHARE, "system", "pad.json")) as f:
                self.pad.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.button_actions = {}
        for action, buttons in self.pad.items():
            for b in buttons:
                self.button_actions.setdefault(b, action)
        self.held = None
        self.held_since = 0.0
        self.last_repeat = 0.0
        self.sticks = {}
        self.open_joysticks()

    def open_joysticks(self):
        self.sticks = {}
        try:
            pygame.joystick.init()
            for i in range(pygame.joystick.get_count()):
                j = pygame.joystick.Joystick(i)
                j.init()
                self.sticks[j.get_instance_id()] = j
        except pygame.error:
            pass

    def _press(self, action, now):
        if action in (UP, DOWN, LEFT, RIGHT):
            self.held = action
            self.held_since = now
            self.last_repeat = now
        return action

    def handle(self, ev):
        """Traduce un evento de pygame a una accion (o None)."""
        now = time.time()
        if ev.type == pygame.KEYDOWN:
            return KEYMAP.get(ev.key)
        if ev.type == pygame.JOYBUTTONDOWN:
            return self.button_actions.get(ev.button)
        if ev.type == pygame.JOYHATMOTION:
            x, y = ev.value
            if y == 1:
                return self._press(UP, now)
            if y == -1:
                return self._press(DOWN, now)
            if x == -1:
                return self._press(LEFT, now)
            if x == 1:
                return self._press(RIGHT, now)
            self.held = None
        if ev.type == pygame.JOYAXISMOTION and ev.axis in (0, 1):
            v = ev.value
            if abs(v) < 0.5:
                if self.held:
                    self.held = None
                return None
            if ev.axis == 0:
                act = LEFT if v < 0 else RIGHT
            else:
                act = UP if v < 0 else DOWN
            if self.held != act:
                return self._press(act, now)
        if ev.type in (getattr(pygame, "JOYDEVICEADDED", -1), getattr(pygame, "JOYDEVICEREMOVED", -2)):
            self.open_joysticks()
        return None

    def repeat(self):
        """Autorrepeticion para cruceta/stick del mando (el teclado usa set_repeat)."""
        if not self.held:
            return None
        now = time.time()
        if now - self.held_since > self.REPEAT_DELAY and now - self.last_repeat > self.REPEAT_RATE:
            self.last_repeat = now
            return self.held
        return None


# --------------------------------------------------------------------------
# Interfaz
# --------------------------------------------------------------------------
class App:
    def __init__(self, windowed=False):
        self.windowed = windowed
        self.systems = load_systems()
        for s in self.systems:
            s["_available"] = emulator_available(s)
        self.games_cache = {}
        self.sys_idx = 0
        self.game_idx = 0
        self.game_scroll = 0
        self.state = "boot"
        self.menu_idx = 0
        self.overlay = None       # ("titulo", [lineas]) para pantallas de texto
        self.overlay_return = "systems"
        self.overlay_scroll = 0
        self.confirm = None       # (texto, callback)
        self.toast = None
        self.toast_until = 0
        self.carousel_pos = 0.0   # para la animacion
        self.boot_start = time.time()
        self.running = True
        self.exit_code = 0
        self.ip = ip_address()
        self.ip_checked = time.time()
        self._restore_last()
        self.init_display()
        self.input = Input()

    # ---- ciclo de vida de la ventana ---------------------------------------
    def init_display(self):
        pygame.display.init()
        pygame.font.init()
        pygame.mouse.set_visible(False)
        if self.windowed:
            self.screen = pygame.display.set_mode((1280, 720))
        else:
            info = pygame.display.Info()
            w, h = info.current_w or 1280, info.current_h or 720
            self.screen = pygame.display.set_mode((w, h), pygame.FULLSCREEN)
        pygame.display.set_caption("RetroPC OS")
        pygame.key.set_repeat(350, 60)
        self.W, self.H = self.screen.get_size()
        self.S = self.H / 720.0  # factor de escala
        self.fonts = {}
        self.text_cache = {}
        self.scanlines = self._make_scanlines()
        self.clock = pygame.time.Clock()

    def font(self, size, bold=False):
        key = (int(size * self.S), bold)
        if key not in self.fonts:
            f = None
            for p in (FONT_BOLD_PATHS if bold else FONT_PATHS):
                if os.path.exists(p):
                    f = pygame.font.Font(p, max(8, key[0]))
                    break
            if f is None:
                f = pygame.font.Font(None, max(10, int(key[0] * 1.3)))
            self.fonts[key] = f
        return self.fonts[key]

    def text(self, s, size, color=FG, bold=False):
        key = (s, size, color, bold)
        surf = self.text_cache.get(key)
        if surf is None:
            surf = self.font(size, bold).render(s, True, color)
            if len(self.text_cache) > 600:
                self.text_cache.clear()
            self.text_cache[key] = surf
        return surf

    def blit_text(self, s, size, pos, color=FG, bold=False, anchor="topleft", max_w=None):
        surf = self.text(s, size, color, bold)
        if max_w and surf.get_width() > max_w:
            # recorta con "..."
            while s and self.font(size, bold).size(s + "...")[0] > max_w:
                s = s[:-1]
            surf = self.text(s + "...", size, color, bold)
        r = surf.get_rect(**{anchor: pos})
        self.screen.blit(surf, r)
        return r

    def _make_scanlines(self):
        surf = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        step = max(2, int(3 * self.S))
        for y in range(0, self.H, step):
            pygame.draw.line(surf, (0, 0, 0, 38), (0, y), (self.W, y))
        return surf

    def _restore_last(self):
        try:
            with open(os.path.join(SHARE, "system", "last.json")) as f:
                d = json.load(f)
            ids = [s["id"] for s in self.systems]
            if d.get("system") in ids:
                self.sys_idx = ids.index(d["system"])
                self.carousel_pos = float(self.sys_idx)
        except (OSError, ValueError):
            pass

    def _save_last(self):
        try:
            os.makedirs(os.path.join(SHARE, "system"), exist_ok=True)
            with open(os.path.join(SHARE, "system", "last.json"), "w") as f:
                json.dump({"system": self.systems[self.sys_idx]["id"]}, f)
        except OSError:
            pass

    # ---- utilidades ---------------------------------------------------------
    @property
    def system(self):
        return self.systems[self.sys_idx]

    def games(self, system=None):
        system = system or self.system
        if system["id"] not in self.games_cache:
            self.games_cache[system["id"]] = scan_games(system)
        return self.games_cache[system["id"]]

    def entries(self):
        """Lista de entradas de la vista de juegos (incluye 'Iniciar sin disco')."""
        items = []
        if self.system.get("standalone"):
            items.append(("» Iniciar sin disco / ir al BASIC", None))
        items.extend(self.games())
        return items

    def show_toast(self, msg, secs=2.5):
        self.toast = msg
        self.toast_until = time.time() + secs

    def r(self, v):
        return int(v * self.S)

    # ---- acciones -----------------------------------------------------------
    def launch(self, path):
        s = self.system
        if not s["_available"]:
            self.show_toast("El emulador de %s no está instalado" % s["name"], 3)
            return
        self._save_last()
        label = os.path.basename(path) if path else s["name"]
        self.draw_loading(label)
        pygame.display.flip()
        log("lanzar %s %s" % (s["id"], path or "(sin disco)"))
        args = [RUNNER, s["id"]] + ([path] if path else [])
        pygame.joystick.quit()
        pygame.display.quit()
        rc = -1
        t0 = time.time()
        try:
            rc = subprocess.call(args)
        except OSError as e:
            log("error al lanzar: %s" % e)
        log("fin %s rc=%s (%.0fs)" % (s["id"], rc, time.time() - t0))
        self.init_display()
        self.input.open_joysticks()
        pygame.event.clear()
        if rc not in (0, -15, 143, 130) and time.time() - t0 < 4:
            self.show_toast("El emulador se cerró con error (%s). Revisa logs/last-run.log y las BIOS." % rc, 5)

    def rescan(self):
        self.games_cache.clear()
        for s in self.systems:
            s["_available"] = emulator_available(s)
        total = sum(len(self.games(s)) for s in self.systems)
        self.show_toast("Biblioteca actualizada: %d títulos" % total)

    def run_tool(self, args, title):
        self.draw_loading(title)
        pygame.display.flip()
        try:
            out = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 timeout=1800).stdout.decode("utf-8", "replace")
        except (OSError, subprocess.TimeoutExpired) as e:
            out = "Error: %s" % e
        self.overlay = (title, out.strip().splitlines() or ["(sin salida)"])
        self.overlay_scroll = 0
        self.state = "overlay"
        self.games_cache.clear()

    def menu_items(self):
        return [
            ("Comprobar BIOS", self.menu_bios),
            ("Información del sistema", self.menu_info),
            ("Reescanear juegos", self.rescan),
            ("Importar juegos y BIOS desde USB", lambda: self.run_tool(
                ["sudo", "-n", os.path.join(BASE, "tools", "import-usb.sh")], "Importar desde USB")),
            ("Ayuda y controles", self.menu_help),
            ("Reiniciar", lambda: self.ask("¿Reiniciar la Raspberry Pi?",
                                           lambda: self.power("reboot"))),
            ("Apagar", lambda: self.ask("¿Apagar la Raspberry Pi?", lambda: self.power("poweroff"))),
            ("Salir a la terminal", lambda: self.ask("¿Salir a la línea de comandos?", self.quit_shell)),
        ]

    def ask(self, text, cb):
        self.confirm = (text, cb)
        self.state = "confirm"

    def power(self, what):
        self._save_last()
        self.draw_loading("Apagando..." if what == "poweroff" else "Reiniciando...")
        pygame.display.flip()
        subprocess.call(["sudo", "-n", "systemctl", what])
        self.running = False

    def quit_shell(self):
        self._save_last()
        self.exit_code = EXIT_SHELL
        self.running = False

    def menu_bios(self):
        lines = []
        cur = None
        for sysname, f, desc, req, ok in check_bios(self.systems):
            if sysname != cur:
                lines.append("")
                lines.append("[%s]" % sysname)
                cur = sysname
            mark = "OK " if ok else ("FALTA" if req else " -- ")
            lines.append("  %-5s %-26s %s" % (mark, f, desc))
        lines.insert(0, "Carpeta: %s" % BIOS)
        lines.insert(1, "OK = encontrada | FALTA = obligatoria y ausente | -- = opcional")
        self.overlay = ("Comprobación de BIOS", lines)
        self.overlay_scroll = 0
        self.state = "overlay"

    def menu_info(self):
        avail = sum(1 for s in self.systems if s["_available"])
        total = sum(len(self.games(s)) for s in self.systems)
        model = "n/d"
        try:
            with open("/proc/device-tree/model") as f:
                model = f.read().strip("\x00\n ")
        except OSError:
            pass
        lines = [
            "RetroPC OS %s" % VERSION,
            "",
            "Placa:            %s" % model,
            "Nombre de red:    %s" % socket.gethostname(),
            "Dirección IP:     %s" % ip_address(),
            "Temperatura CPU:  %s" % cpu_temp(),
            "Memoria:          %s" % mem_info(),
            "Almacenamiento:   %s" % disk_info(),
            "",
            "Sistemas con emulador instalado: %d de %d" % (avail, len(self.systems)),
            "Títulos en la biblioteca:        %d" % total,
            "",
            "Carpeta compartida en red:  \\\\%s\\share  (o smb://%s/share)" % (socket.gethostname(), ip_address()),
            "Acceso SSH:                 ssh retro@%s   (contraseña inicial: retropc)" % ip_address(),
        ]
        missing = [s["name"] for s in self.systems if not s["_available"]]
        if missing:
            lines += ["", "Emuladores no instalados:"] + ["  - " + m for m in missing]
        self.overlay = ("Información del sistema", lines)
        self.overlay_scroll = 0
        self.state = "overlay"

    def menu_help(self):
        lines = [
            "NAVEGACIÓN",
            "  Mando:   cruceta = mover   A = aceptar   B = volver",
            "           START = este menú   SELECT = ficha del sistema   L/R = saltar página",
            "  Teclado: flechas, Enter, Esc, F1 = menú, F2 = ficha, RePág/AvPág",
            "",
            "SALIR DE UN EMULADOR Y VOLVER AL MENÚ",
            "  Mando:   mantener SELECT + START",
            "  Teclado: Ctrl + Mayús + Q",
            "",
            "AÑADIR JUEGOS",
            "  1) Por red: abre \\\\retropc\\share desde Windows (o smb://retropc/share en Mac/Linux)",
            "     y copia los archivos en roms/<sistema>/",
            "  2) Por USB: crea en el pendrive las carpetas roms/<sistema>/ y bios/,",
            "     enchúfalo y elige 'Importar juegos y BIOS desde USB'.",
            "",
            "CARPETAS DE SISTEMA",
        ] + ["  roms/%-11s %s" % (s["id"], s["name"]) for s in self.systems]
        self.overlay = ("Ayuda y controles", lines)
        self.overlay_scroll = 0
        self.state = "overlay"

    def system_sheet(self):
        s = self.system
        lines = [
            "Fabricante:  %s" % s["maker"],
            "Año:         %s" % s["year"],
            "Procesador:  %s" % s["cpu"],
            "Emulador:    %s  (%s)" % (s["emulator"], "instalado" if s["_available"] else "NO instalado"),
            "Rendimiento en Pi 2: %s" % ("★" * s.get("perf", 3) + "☆" * (5 - s.get("perf", 3))),
            "Carpeta de juegos:   roms/%s/" % s["id"],
            "Formatos:    %s" % " ".join(s["extensions"]),
        ]
        if s.get("notes"):
            lines += ["", s["notes"]]
        if s.get("bios"):
            lines += ["", "BIOS (carpeta bios/):"]
            for name, f, desc, req, ok in check_bios([s]):
                lines.append("  [%s] %s - %s%s" % ("OK" if ok else "  ", f, desc,
                                                  "" if ok or not req else "  <- OBLIGATORIA"))
        self.overlay = (s["name"], lines)
        self.overlay_scroll = 0
        self.overlay_return = "games" if self.state == "games" else "systems"
        self.state = "overlay"

    # ---- manejo de acciones por estado --------------------------------------
    def act(self, a):
        if a is None:
            return
        st = self.state
        if st == "boot":
            self.state = "systems"
            return
        if st == "systems":
            n = len(self.systems)
            if a in (LEFT, UP):
                self.sys_idx = (self.sys_idx - 1) % n
            elif a in (RIGHT, DOWN):
                self.sys_idx = (self.sys_idx + 1) % n
            elif a == PGUP:
                self.sys_idx = (self.sys_idx - 5) % n
            elif a == PGDN:
                self.sys_idx = (self.sys_idx + 5) % n
            elif a == OK:
                self.game_idx = 0
                self.game_scroll = 0
                self.state = "games"
            elif a == MENU:
                self.menu_idx = 0
                self.state = "menu"
            elif a == INFO:
                self.system_sheet()
        elif st == "games":
            items = self.entries()
            n = len(items)
            page = self.list_rows()
            if a == BACK:
                self.state = "systems"
            elif a == MENU:
                self.menu_idx = 0
                self.state = "menu"
            elif a == INFO:
                self.system_sheet()
            elif n == 0:
                return
            elif a == UP:
                self.game_idx = (self.game_idx - 1) % n
            elif a == DOWN:
                self.game_idx = (self.game_idx + 1) % n
            elif a in (LEFT, PGUP):
                self.game_idx = max(0, self.game_idx - page)
            elif a in (RIGHT, PGDN):
                self.game_idx = min(n - 1, self.game_idx + page)
            elif a == OK:
                self.launch(items[self.game_idx][1])
        elif st == "menu":
            items = self.menu_items()
            if a == UP:
                self.menu_idx = (self.menu_idx - 1) % len(items)
            elif a == DOWN:
                self.menu_idx = (self.menu_idx + 1) % len(items)
            elif a in (BACK, MENU):
                self.state = "systems"
            elif a == OK:
                self.state = "systems"
                items[self.menu_idx][1]()
        elif st == "overlay":
            rows = self.overlay_rows()
            maxs = max(0, len(self.overlay[1]) - rows)
            if a == UP:
                self.overlay_scroll = max(0, self.overlay_scroll - 1)
            elif a == DOWN:
                self.overlay_scroll = min(maxs, self.overlay_scroll + 1)
            elif a in (PGUP, LEFT):
                self.overlay_scroll = max(0, self.overlay_scroll - rows)
            elif a in (PGDN, RIGHT):
                self.overlay_scroll = min(maxs, self.overlay_scroll + rows)
            elif a in (BACK, OK, INFO, MENU):
                self.overlay = None
                self.state = self.overlay_return
                self.overlay_return = "systems"
        elif st == "confirm":
            if a == OK:
                cb = self.confirm[1]
                self.confirm = None
                self.state = "systems"
                cb()
            elif a in (BACK, MENU):
                self.confirm = None
                self.state = "systems"

    # ---- dibujo ---------------------------------------------------------------
    def list_rows(self):
        return max(5, int((self.H - self.r(200)) / self.r(34)))

    def overlay_rows(self):
        return max(5, int((self.H - self.r(220)) / self.r(26)))

    def draw_background(self):
        self.screen.fill(BG)
        # rejilla en perspectiva estilo "synthwave" suave
        t = time.time()
        horizon = int(self.H * 0.62)
        for i in range(1, 14):
            y = horizon + int((i + (t * 0.6) % 1) ** 2 * self.H * 0.0028 * 8)
            if y < self.H:
                pygame.draw.line(self.screen, (22, 40, 34), (0, y), (self.W, y))
        cx = self.W // 2
        for i in range(-12, 13):
            pygame.draw.line(self.screen, (22, 40, 34), (cx + i * self.r(40), horizon),
                             (cx + i * self.r(260), self.H))

    def draw_header(self):
        pygame.draw.rect(self.screen, BG2, (0, 0, self.W, self.r(64)))
        pygame.draw.line(self.screen, ACCENT, (0, self.r(64)), (self.W, self.r(64)), max(1, self.r(2)))
        self.blit_text("RETRO", 30, (self.r(28), self.r(12)), ACCENT, bold=True)
        x = self.r(28) + self.text("RETRO", 30, ACCENT, True).get_width()
        self.blit_text("PC", 30, (x, self.r(12)), AMBER, bold=True)
        x += self.text("PC", 30, AMBER, True).get_width()
        self.blit_text(" OS", 30, (x, self.r(12)), FG, bold=True)
        if time.time() - self.ip_checked > 15:
            self.ip = ip_address()
            self.ip_checked = time.time()
        right = "%s   %s" % (self.ip, time.strftime("%H:%M"))
        self.blit_text(right, 20, (self.W - self.r(28), self.r(20)), DIM, anchor="topright")

    def draw_footer(self, hints):
        y = self.H - self.r(44)
        pygame.draw.rect(self.screen, BG2, (0, y, self.W, self.r(44)))
        x = self.r(28)
        for key, label in hints:
            k = self.text(" %s " % key, 16, BG, True)
            box = k.get_rect(topleft=(x, y + self.r(11)))
            pygame.draw.rect(self.screen, AMBER, box.inflate(self.r(4), self.r(4)), border_radius=self.r(4))
            self.screen.blit(k, box)
            x = box.right + self.r(8)
            r = self.blit_text(label, 16, (x, y + self.r(11)), FG)
            x = r.right + self.r(26)

    def draw_stripes(self, rect, colors, vertical=False):
        n = len(colors)
        if vertical:
            h = rect.height / n
            for i, c in enumerate(colors):
                pygame.draw.rect(self.screen, hexcol(c), (rect.x, rect.y + int(i * h), rect.width, int(h) + 1))
        else:
            w = rect.width / n
            for i, c in enumerate(colors):
                pygame.draw.rect(self.screen, hexcol(c), (rect.x + int(i * w), rect.y, int(w) + 1, rect.height))

    def draw_card(self, s, rect, focus, alpha=255):
        card = pygame.Surface(rect.size, pygame.SRCALPHA)
        rad = self.r(18)
        pygame.draw.rect(card, PANEL + (alpha,), card.get_rect(), border_radius=rad)
        # "pantalla" del ordenador
        scr = pygame.Rect(self.r(18), self.r(18), rect.width - self.r(36), int(rect.height * 0.48))
        pygame.draw.rect(card, (6, 8, 10, alpha), scr, border_radius=self.r(10))
        self.screen.blit(card, rect)
        stripe = pygame.Rect(rect.x + scr.x, rect.y + scr.bottom - self.r(10), scr.width, self.r(10))
        self.draw_stripes(stripe, s["colors"])
        # nombre en estilo fosforo dentro de la "pantalla"
        size = 40 if focus else 28
        col = ACCENT if s["_available"] else DIM
        name = s["name"]
        f = self.font(size, True)
        maxw = scr.width - self.r(24)
        while f.size(name)[0] > maxw and size > 16:
            size -= 2
            f = self.font(size, True)
        self.blit_text(name, size, (rect.x + scr.centerx, rect.y + scr.centery - self.r(18)), col,
                       bold=True, anchor="center", max_w=maxw)
        self.blit_text(s["maker"].upper(), 15 if focus else 12,
                       (rect.x + scr.centerx, rect.y + scr.centery + self.r(26)), AMBER, anchor="center",
                       max_w=maxw)
        if focus:
            # cursor parpadeante
            if int(time.time() * 2) % 2 == 0:
                pygame.draw.rect(self.screen, ACCENT, (rect.x + scr.x + self.r(16), rect.y + scr.y + self.r(16),
                                                       self.r(14), self.r(22)))
            y = rect.y + scr.bottom + self.r(22)
            n = len(self.games(s))
            rows = [("Año", s["year"]), ("CPU", s["cpu"]), ("Emulador", s["emulator"]),
                    ("Títulos", str(n))]
            for k, v in rows:
                self.blit_text(k, 18, (rect.x + self.r(30), y), DIM)
                self.blit_text(v, 18, (rect.x + self.r(150), y), FG, max_w=rect.width - self.r(180))
                y += self.r(32)
            stars = "★" * s.get("perf", 3) + "☆" * (5 - s.get("perf", 3))
            self.blit_text("Pi 2", 18, (rect.x + self.r(30), y), DIM)
            self.blit_text(stars, 18, (rect.x + self.r(150), y), AMBER)
            if not s["_available"]:
                self.blit_text("EMULADOR NO INSTALADO", 16, (rect.centerx, rect.bottom - self.r(26)), RED,
                               bold=True, anchor="center")
            pygame.draw.rect(self.screen, ACCENT, rect, max(1, self.r(3)), border_radius=rad)

    def draw_systems(self):
        n = len(self.systems)
        # interpolacion suave de la posicion del carrusel (con vuelta circular)
        diff = (self.sys_idx - self.carousel_pos + n / 2.0) % n - n / 2.0
        self.carousel_pos = (self.carousel_pos + diff * 0.25) % n
        cw, ch = self.r(520), self.r(500)
        cy = self.r(80) + (self.H - self.r(124) - ch) // 2 + ch // 2
        spacing = self.r(400)
        order = []
        for i in range(n):
            off = (i - self.carousel_pos + n / 2.0) % n - n / 2.0
            if abs(off) <= 2.6:
                order.append((abs(off), off, i))
        for _, off, i in sorted(order, reverse=True):
            focus = (i == self.sys_idx) and abs(off) < 0.5
            scale = max(0.55, 1 - abs(off) * 0.25)
            w, h = int(cw * scale), int(ch * scale)
            x = self.W // 2 + int(off * spacing) - w // 2
            rect = pygame.Rect(x, cy - h // 2, w, h)
            self.draw_card(self.systems[i], rect, focus, alpha=255 if focus else 200)
        # puntos de posicion
        dots_y = self.H - self.r(62)
        dw = self.r(12)
        start = self.W // 2 - n * dw // 2
        for i in range(n):
            c = ACCENT if i == self.sys_idx else (60, 70, 85)
            pygame.draw.circle(self.screen, c, (start + i * dw + dw // 2, dots_y), self.r(3))
        self.blit_text("%d / %d" % (self.sys_idx + 1, n), 14, (self.W - self.r(28), dots_y - self.r(8)), DIM,
                       anchor="topright")
        self.draw_footer([("◄ ►", "Sistema"), ("A", "Entrar"), ("SELECT", "Ficha"), ("START", "Menú")])

    def draw_games(self):
        s = self.system
        items = self.entries()
        left = pygame.Rect(self.r(28), self.r(84), int(self.W * 0.58), self.H - self.r(84 + 64))
        pygame.draw.rect(self.screen, PANEL, left, border_radius=self.r(12))
        self.draw_stripes(pygame.Rect(left.x, left.y, left.width, self.r(6)), s["colors"])
        self.blit_text(s["name"], 24, (left.x + self.r(20), left.y + self.r(18)), ACCENT, bold=True)
        n_games = len(self.games())
        self.blit_text("%d títulos" % n_games, 16, (left.right - self.r(20), left.y + self.r(24)), DIM,
                       anchor="topright")
        rows = self.list_rows()
        if self.game_idx < self.game_scroll:
            self.game_scroll = self.game_idx
        elif self.game_idx >= self.game_scroll + rows:
            self.game_scroll = self.game_idx - rows + 1
        y = left.y + self.r(62)
        rh = self.r(34)
        if not items:
            self.blit_text("No hay juegos todavía.", 20, (left.x + self.r(24), y), FG)
            self.blit_text("Copia archivos en  roms/%s/" % s["id"], 18, (left.x + self.r(24), y + self.r(40)), AMBER)
            self.blit_text("Formatos: " + " ".join(s["extensions"]), 16, (left.x + self.r(24), y + self.r(76)),
                           DIM, max_w=left.width - self.r(48))
        for i in range(self.game_scroll, min(len(items), self.game_scroll + rows)):
            name, path = items[i]
            sel = i == self.game_idx
            if sel:
                pygame.draw.rect(self.screen, (30, 70, 52), (left.x + self.r(10), y - self.r(3),
                                                             left.width - self.r(20), rh), border_radius=self.r(6))
                self.blit_text("►", 18, (left.x + self.r(18), y + self.r(2)), ACCENT)
            col = AMBER if path is None else (FG if sel else (185, 192, 205))
            self.blit_text(name, 19, (left.x + self.r(44), y + self.r(1)), col, bold=sel,
                           max_w=left.width - self.r(70))
            y += rh
        if len(items) > rows:  # barra de scroll
            bar_h = left.height - self.r(80)
            th = max(self.r(20), int(bar_h * rows / len(items)))
            ty = left.y + self.r(62) + int((bar_h - th) * self.game_scroll / max(1, len(items) - rows))
            pygame.draw.rect(self.screen, (60, 70, 85), (left.right - self.r(8), ty, self.r(4), th))
        # panel derecho
        right = pygame.Rect(left.right + self.r(20), left.y, self.W - left.right - self.r(48), left.height)
        pygame.draw.rect(self.screen, PANEL, right, border_radius=self.r(12))
        y = right.y + self.r(22)
        x = right.x + self.r(22)
        mw = right.width - self.r(44)
        for k, v in (("Fabricante", s["maker"]), ("Año", s["year"]), ("CPU", s["cpu"]),
                     ("Emulador", s["emulator"])):
            self.blit_text(k.upper(), 13, (x, y), DIM)
            self.blit_text(v, 18, (x, y + self.r(18)), FG, max_w=mw)
            y += self.r(54)
        if items and 0 <= self.game_idx < len(items):
            name, path = items[self.game_idx]
            pygame.draw.line(self.screen, (50, 58, 75), (x, y), (right.right - self.r(22), y))
            y += self.r(16)
            self.blit_text("SELECCIÓN", 13, (x, y), DIM)
            y += self.r(20)
            if path:
                self.blit_text(os.path.basename(path), 16, (x, y), AMBER, max_w=mw)
                y += self.r(26)
                try:
                    if os.path.isdir(path):
                        sz = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(path) for f in fs)
                    else:
                        sz = os.path.getsize(path)
                    self.blit_text("Tamaño: %s" % human_size(sz), 16, (x, y), FG)
                except OSError:
                    pass
            else:
                self.blit_text("Arranca el ordenador vacío", 16, (x, y), AMBER, max_w=mw)
        if s.get("notes"):
            self.wrap(s["notes"], 15, pygame.Rect(x, right.bottom - self.r(150), mw, self.r(140)), DIM)
        self.draw_footer([("▲ ▼", "Elegir"), ("A", "Jugar"), ("B", "Volver"), ("L/R", "Página"),
                          ("SELECT", "Ficha")])

    def wrap(self, text, size, rect, color):
        f = self.font(size)
        words = text.split()
        line = ""
        y = rect.y
        for w in words:
            test = (line + " " + w).strip()
            if f.size(test)[0] > rect.width and line:
                self.blit_text(line, size, (rect.x, y), color)
                y += int(f.get_linesize())
                line = w
            else:
                line = test
        if line:
            self.blit_text(line, size, (rect.x, y), color)

    def draw_menu(self):
        dim = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 170))
        self.screen.blit(dim, (0, 0))
        items = self.menu_items()
        w, h = self.r(620), self.r(90 + 46 * len(items))
        box = pygame.Rect((self.W - w) // 2, (self.H - h) // 2, w, h)
        pygame.draw.rect(self.screen, PANEL, box, border_radius=self.r(14))
        pygame.draw.rect(self.screen, ACCENT, box, max(1, self.r(2)), border_radius=self.r(14))
        self.blit_text("MENÚ PRINCIPAL", 22, (box.centerx, box.y + self.r(22)), AMBER, bold=True, anchor="midtop")
        y = box.y + self.r(72)
        for i, (label, _) in enumerate(items):
            sel = i == self.menu_idx
            if sel:
                pygame.draw.rect(self.screen, (30, 70, 52), (box.x + self.r(16), y - self.r(4),
                                                             w - self.r(32), self.r(40)), border_radius=self.r(6))
            self.blit_text(label, 20, (box.x + self.r(40), y + self.r(2)), ACCENT if sel else FG, bold=sel)
            y += self.r(46)
        self.draw_footer([("▲ ▼", "Elegir"), ("A", "Aceptar"), ("B", "Cerrar")])

    def draw_overlay(self):
        title, lines = self.overlay
        box = pygame.Rect(self.r(40), self.r(84), self.W - self.r(80), self.H - self.r(84 + 76))
        pygame.draw.rect(self.screen, (8, 14, 10), box, border_radius=self.r(12))
        pygame.draw.rect(self.screen, ACCENT, box, max(1, self.r(2)), border_radius=self.r(12))
        self.blit_text(title, 24, (box.x + self.r(24), box.y + self.r(18)), AMBER, bold=True)
        rows = self.overlay_rows()
        y = box.y + self.r(64)
        for line in lines[self.overlay_scroll:self.overlay_scroll + rows]:
            col = RED if line.lstrip().startswith("FALTA") or "<- OBLIGATORIA" in line else (ACCENT if line.startswith("[") or line.isupper() else FG)
            self.blit_text(line, 17, (box.x + self.r(24), y), col, max_w=box.width - self.r(48))
            y += self.r(26)
        if len(lines) > rows:
            self.blit_text("%d-%d de %d" % (self.overlay_scroll + 1, min(len(lines), self.overlay_scroll + rows),
                                            len(lines)), 14, (box.right - self.r(20), box.y + self.r(24)), DIM,
                           anchor="topright")
        self.draw_footer([("▲ ▼", "Desplazar"), ("L/R", "Página"), ("B", "Cerrar")])

    def draw_confirm(self):
        dim = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 180))
        self.screen.blit(dim, (0, 0))
        box = pygame.Rect(0, 0, self.r(640), self.r(200))
        box.center = (self.W // 2, self.H // 2)
        pygame.draw.rect(self.screen, PANEL, box, border_radius=self.r(14))
        pygame.draw.rect(self.screen, AMBER, box, max(1, self.r(2)), border_radius=self.r(14))
        self.blit_text(self.confirm[0], 22, (box.centerx, box.y + self.r(50)), FG, bold=True, anchor="midtop")
        self.blit_text("A = Sí        B = No", 18, (box.centerx, box.y + self.r(120)), AMBER, anchor="midtop")

    def draw_loading(self, label):
        self.screen.fill(BG)
        self.blit_text("CARGANDO", 34, (self.W // 2, self.H // 2 - self.r(40)), ACCENT, bold=True, anchor="center")
        self.blit_text(label, 20, (self.W // 2, self.H // 2 + self.r(10)), AMBER, anchor="center",
                       max_w=self.W - self.r(80))
        self.blit_text("Para volver: SELECT+START o Ctrl+Mayús+Q", 16, (self.W // 2, self.H // 2 + self.r(60)),
                       DIM, anchor="center")
        self.screen.blit(self.scanlines, (0, 0))

    def draw_boot(self):
        """Simulacion de un POST de BIOS de los 80."""
        self.screen.fill((0, 0, 0))
        t = time.time() - self.boot_start
        lines = [
            ("RetroPC OS BIOS v%s  (C) 1975-1999 Retro Computing Lab" % VERSION, AMBER),
            ("", FG),
            ("CPU: ARM Cortex-A7 x4 @ 900 MHz ... pretendiendo ser un 6502, Z80, 68000, 8088 y PowerPC", FG),
            ("Memory Test: %6d KB OK" % min(1048576, int(t * 900000)), FG),
            ("", FG),
            ("Detectando unidades:  Disquete 5¼  Disquete 3½  Cassette  Cartucho", FG),
            ("Cargando %d sistemas..." % len(self.systems), FG),
        ]
        for i, s in enumerate(self.systems):
            mark = "OK" if s["_available"] else "--"
            lines.append(("  [%s] %s" % (mark, s["name"]), ACCENT if s["_available"] else DIM))
        visible = int(t * 22)
        y = self.r(30)
        for i, (line, col) in enumerate(lines[:visible]):
            self.blit_text(line, 17, (self.r(30), y), col)
            y += self.r(22)
            if y > self.H - self.r(60):
                break
        if visible >= len(lines):
            if int(t * 2) % 2 == 0:
                self.blit_text("Pulsa cualquier tecla o botón...", 18, (self.r(30), self.H - self.r(50)), AMBER)
        if t > 4.5:
            self.state = "systems"

    def draw_toast(self):
        if self.toast and time.time() < self.toast_until:
            surf = self.text(self.toast, 18, BG, True)
            r = surf.get_rect(midbottom=(self.W // 2, self.H - self.r(60)))
            pygame.draw.rect(self.screen, AMBER, r.inflate(self.r(30), self.r(16)), border_radius=self.r(8))
            self.screen.blit(surf, r)
        else:
            self.toast = None

    def draw(self):
        if self.state == "boot":
            self.draw_boot()
        else:
            self.draw_background()
            self.draw_header()
            if self.state == "games" or (self.state == "overlay" and self.overlay_return == "games"):
                self.draw_games()
                if self.state == "overlay":
                    self.draw_overlay()
            else:
                self.draw_systems()
                if self.state == "menu":
                    self.draw_menu()
                elif self.state == "overlay":
                    self.draw_overlay()
                elif self.state == "confirm":
                    self.draw_confirm()
            self.draw_toast()
        self.screen.blit(self.scanlines, (0, 0))

    # ---- bucle principal -----------------------------------------------------
    def run(self):
        while self.running:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.running = False
                elif self.state == "boot" and ev.type in (pygame.KEYDOWN, pygame.JOYBUTTONDOWN):
                    self.state = "systems"
                else:
                    self.act(self.input.handle(ev))
                if not self.running:
                    break
            if not self.running:
                break
            self.act(self.input.repeat())
            if not self.running:
                break
            self.draw()
            pygame.display.flip()
            self.clock.tick(30)
        pygame.quit()
        return self.exit_code


def main():
    windowed = "--window" in sys.argv
    try:
        code = App(windowed=windowed).run()
    except Exception as e:  # registrar cualquier fallo para depurar
        import traceback
        log("FALLO: %s\n%s" % (e, traceback.format_exc()))
        raise
    sys.exit(code)


if __name__ == "__main__":
    main()
