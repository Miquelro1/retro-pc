#!/usr/bin/env python3
"""Ejecuta un emulador y lo cierra al pulsar SELECT+START (mando) o
Ctrl+Mayus+Q (teclado), devolviendo el control al menu de RetroPC OS."""
import os
import select
import signal
import subprocess
import sys
import time

args = sys.argv[1:]
if args and args[0] == "--":
    args = args[1:]
if not args:
    sys.exit("uso: padkill.py -- comando [args]")

proc = subprocess.Popen(args, start_new_session=True)


def stop(*_):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        for _ in range(30):
            if proc.poll() is not None:
                return
            time.sleep(0.1)
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


signal.signal(signal.SIGTERM, lambda *a: (stop(), sys.exit(143)))

try:
    import evdev
    from evdev import ecodes as e
except ImportError:
    sys.exit(proc.wait())

COMBOS = [
    {e.BTN_SELECT, e.BTN_START},
    {e.KEY_LEFTCTRL, e.KEY_LEFTSHIFT, e.KEY_Q},
    {e.KEY_RIGHTCTRL, e.KEY_RIGHTSHIFT, e.KEY_Q},
]
# Algunos mandos genericos USB reportan SELECT/START como BTN_BASE3/BTN_BASE4 o 296/297
COMBOS.append({e.BTN_BASE3, e.BTN_BASE4})
EXTRA = os.environ.get("RETROPC_HOTKEY_CODES")  # p.ej. "298,299"
if EXTRA:
    COMBOS.append({int(x) for x in EXTRA.split(",")})


def open_devices():
    devs = {}
    for path in evdev.list_devices():
        try:
            d = evdev.InputDevice(path)
            if e.EV_KEY in d.capabilities():
                devs[d.fd] = d
        except OSError:
            pass
    return devs


devs = open_devices()
pressed = set()
combo_since = None
last_rescan = time.time()
while proc.poll() is None:
    r = []
    try:
        r, _, _ = select.select(list(devs), [], [], 0.25)
    except (OSError, ValueError):
        devs = open_devices()
    for fd in r:
        try:
            for ev in devs[fd].read():
                if ev.type == e.EV_KEY:
                    if ev.value:
                        pressed.add(ev.code)
                    else:
                        pressed.discard(ev.code)
        except (OSError, KeyError):
            devs.pop(fd, None)
    if any(c <= pressed for c in COMBOS):
        combo_since = combo_since or time.time()
        if time.time() - combo_since > 0.6:   # mantener ~medio segundo
            stop()
            break
    else:
        combo_since = None
    if time.time() - last_rescan > 5:         # mandos conectados en caliente
        devs = open_devices()
        last_rescan = time.time()
sys.exit(proc.wait() or 0)
