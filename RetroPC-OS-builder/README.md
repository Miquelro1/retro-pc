# RetroPC OS 1.0 — Ordenadores clásicos de los 70, 80 y 90 en tu Raspberry Pi 2

Un sistema operativo "estilo Recalbox" para **Raspberry Pi 2 Model B**, pero en lugar de consolas
emula **25 ordenadores clásicos**: IBM PC, Commodore (64, VIC-20, 128, PET, Plus/4, Amiga), Apple II,
Macintosh, iMac G3, Sinclair (Spectrum, ZX81), MITS Altair 8800, Atari (8 bits y ST), Amstrad CPC, MSX,
NEC PC-88/PC-98, HP-85, HP-42S, Dragon, Tandy (CoCo y TRS-80) y Osborne 1.

Arranca directamente a una interfaz a pantalla completa que se maneja con mando o teclado,
comparte una carpeta en red para copiar juegos desde tu PC e importa desde memoria USB.

![Selector de sistemas](docs/captura-sistemas.png)
![Lista de juegos](docs/captura-juegos.png)

---

## 1. Antes de empezar: ISO, IMG y por qué hay que "construir" la imagen

* Las Raspberry Pi **no usan archivos .iso**: se graba una imagen de disco **.img** (normalmente comprimida
  como `.img.xz`) en la tarjeta microSD. Es lo que generan estos scripts.
* La imagen final pesa unos 2 GB comprimida porque incluye Raspberry Pi OS y todos los emuladores
  compilados para ARM. Se genera **automáticamente** con uno de los tres métodos siguientes: no tienes
  que escribir código ni configurar nada.
* **No se incluyen BIOS ni juegos con copyright** (Kickstart de Amiga, ROM del Macintosh, etc.). Sí van
  incluidas todas las alternativas libres o con permiso de distribución: AROS (Amiga), EmuTOS (Atari ST),
  Altirra OS (Atari 8 bits), C-BIOS (MSX), ROMs de Amstrad (Spectrum y CPC), ROMs de Commodore de VICE,
  CP/M 2.2 para el Altair y el BIOS libre OpenBIOS para el iMac.

## 2. Obtener la imagen (elige UN método)

### Método A — En la nube con GitHub (recomendado, no necesitas Linux)
1. Crea una cuenta gratuita en <https://github.com> y un repositorio **público** nuevo (p. ej. `retropc-os`).
2. Pulsa **"uploading an existing file"** y arrastra **todo el contenido** de esta carpeta
   (incluida la carpeta oculta `.github`). Si tu explorador no muestra esa carpeta: en GitHub pulsa
   **Add file → Create new file**, escribe como nombre `.github/workflows/build-image.yml` y pega
   dentro el contenido de ese archivo.
3. Ve a la pestaña **Actions** → **"Construir imagen RetroPC OS"** → **Run workflow**.
4. Espera (entre 1 y 4 horas: compila los emuladores para ARM). Al terminar, en la ejecución
   aparece el artefacto **RetroPC-OS-rpi2**: descárgalo y descomprímelo. Dentro está
   `RetroPC-OS-1.0-rpi2.img.xz`.
   *Opción rápida (≈45 min): marca "Omitir compilaciones"; se usarán FS-UAE y MAME en lugar de
   Amiberry, Caprice32, LinApple y Basilisk II.*

### Método B — En un PC con Linux (Ubuntu/Debian)
```bash
sudo apt install qemu-user-static binfmt-support xz-utils parted e2fsprogs dosfstools wget zerofree unzip
sudo ./build-image.sh
# Resultado: deploy/RetroPC-OS-1.0-rpi2.img.xz
```
Opciones: `SKIP_SOURCE_BUILDS=1` (más rápido), `RETRO_PASSWORD=miclave`, `--base raspios.img.xz`
(si ya tienes descargada la base). Necesita ~20 GB libres.

### Método C — Directamente en la Raspberry Pi 2
1. Graba **Raspberry Pi OS Lite (Legacy, 32-bit, Bookworm)** con Raspberry Pi Imager.
2. Copia esta carpeta a la Pi (pendrive o `scp`) y ejecuta:
   ```bash
   sudo ./install-on-pi.sh      # 2-5 horas en una Pi 2 por las compilaciones
   sudo reboot
   ```

## 3. Grabar la microSD
1. Descarga **Raspberry Pi Imager** (<https://www.raspberrypi.com/software/>) o balenaEtcher.
2. *Choose OS* → **Use custom** → elige `RetroPC-OS-1.0-rpi2.img.xz` (no hace falta descomprimir).
3. Elige tu tarjeta (**mínimo 8 GB**, recomendado 32 GB clase A1) y graba.
   Si Imager ofrece "personalizar ajustes", responde **No**: la imagen ya viene configurada.

## 4. Primer arranque
* Conecta HDMI, cable de red (la Pi 2 no tiene WiFi), teclado y/o mando USB y la alimentación (5 V 2 A).
* El primer arranque expande la partición a toda la tarjeta y reinicia (~1 minuto).
* Verás el "POST" retro y después el **carrusel de sistemas**.
* Usuario `retro`, contraseña inicial **`retropc`** (cámbiala con `passwd` por SSH).

## 5. Controles

| Acción | Mando | Teclado |
|---|---|---|
| Moverse | Cruceta / stick | Flechas |
| Aceptar / jugar | A | Enter |
| Volver | B | Esc |
| Menú principal | START | F1 o Tab |
| Ficha del sistema (BIOS, formatos…) | SELECT | F2 |
| Saltar página | L / R | RePág / AvPág |
| **Salir de un emulador** | **mantener SELECT + START** | **Ctrl + Mayús + Q** |

Si tu mando usa otra numeración de botones, crea `share/system/pad.json`, por ejemplo:
`{"ok":[1],"back":[0],"menu":[9],"info":[8],"pgup":[4],"pgdn":[5]}`

## 6. Añadir juegos y BIOS
* **Por red**: desde Windows abre `\\retropc\share` (o `\\<IP>\share`); en Mac/Linux `smb://retropc/share`.
  Copia los juegos en `roms/<sistema>/` y las BIOS en `bios/`.
* **Por USB**: en el pendrive crea `roms/<sistema>/…` y/o `bios/…`, enchúfalo y en el menú elige
  **Importar juegos y BIOS desde USB**.
* Cada carpeta de `roms/` contiene un `_LEEME.txt` con los formatos admitidos y las BIOS necesarias.
* El menú **Comprobar BIOS** te dice qué falta.

## 7. Sistemas incluidos

| Sistema | Carpeta | Emulador | BIOS obligatoria | Rendimiento en Pi 2 |
|---|---|---|---|---|
| IBM PC / MS-DOS | `roms/ibmpc/` | DOSBox | Ninguna (incluida o libre) | ★★★★☆ |
| Commodore 64 | `roms/c64/` | VICE (x64sc) | Ninguna (incluida o libre) | ★★★★☆ |
| Commodore VIC-20 | `roms/vic20/` | VICE (xvic) | Ninguna (incluida o libre) | ★★★★★ |
| Commodore 128 | `roms/c128/` | VICE (x128) | Ninguna (incluida o libre) | ★★★☆☆ |
| Commodore PET | `roms/pet/` | VICE (xpet) | Ninguna (incluida o libre) | ★★★★★ |
| Commodore 16 / Plus/4 | `roms/plus4/` | VICE (xplus4) | Ninguna (incluida o libre) | ★★★★☆ |
| Commodore Amiga | `roms/amiga/` | Amiberry / FS-UAE | Ninguna (incluida o libre) | ★★★☆☆ |
| Apple II / IIe | `roms/apple2/` | LinApple / MAME | Ninguna (incluida o libre) | ★★★★☆ |
| Sinclair ZX Spectrum | `roms/zxspectrum/` | Fuse | Ninguna (incluida o libre) | ★★★★★ |
| Sinclair ZX81 | `roms/zx81/` | MAME | bios/mame/zx81.zip | ★★★★☆ |
| MITS Altair 8800 | `roms/altair/` | SIMH AltairZ80 (CP/M) | Ninguna (incluida o libre) | ★★★★★ |
| Atari 400/800/XL/XE | `roms/atari800/` | Atari800 | Ninguna (incluida o libre) | ★★★★★ |
| Atari ST / STE | `roms/atarist/` | Hatari + EmuTOS | Ninguna (incluida o libre) | ★★★☆☆ |
| Amstrad CPC 464/6128 | `roms/cpc/` | Caprice32 / MAME | Ninguna (incluida o libre) | ★★★★☆ |
| MSX / MSX2 | `roms/msx/` | openMSX + C-BIOS | Ninguna (incluida o libre) | ★★★☆☆ |
| NEC PC-8801 | `roms/pc88/` | MAME | bios/mame/pc8801.zip | ★★☆☆☆ |
| NEC PC-9801 | `roms/pc98/` | MAME | bios/mame/pc9801f.zip | ★☆☆☆☆ |
| Apple Macintosh (68k) | `roms/mac/` | Basilisk II / MAME | bios/mac/mac.rom | ★★★☆☆ |
| Apple iMac G3 (PowerPC) | `roms/imac/` | QEMU (mac99) | Ninguna (incluida o libre) | ★☆☆☆☆ |
| HP-85 | `roms/hp85/` | MAME | bios/mame/hp85.zip | ★★★★☆ |
| HP-42S (calculadora RPN) | `roms/hp42/` | Free42 | Ninguna (incluida o libre) | ★★★★★ |
| Dragon 32 / 64 | `roms/dragon/` | XRoar | bios/dragon/d32.rom | ★★★★★ |
| Tandy Color Computer (CoCo) | `roms/coco/` | XRoar | bios/coco/bas13.rom | ★★★★★ |
| Tandy TRS-80 Model I / III | `roms/trs80/` | MAME | bios/mame/trs80l2.zip | ★★★★☆ |
| Osborne 1 | `roms/osborne/` | MAME | bios/mame/osborne1.zip | ★★★★☆ |

**Sobre el rendimiento (honesto):** la Pi 2 (4 × Cortex-A7 a 900 MHz, 1 GB) mueve con soltura los
ordenadores de 8 bits y el IBM PC hasta la época 286/386 lento. Amiga 500 y Atari ST van bien con
Amiberry/Hatari. Mac 68k con Basilisk II es usable con System 7. El **PC-98** es experimental y el
**iMac G3 (PowerPC)** funciona, pero es extremadamente lento (Mac OS 9 tarda decenas de minutos en
arrancar): está como curiosidad, no para usarlo a diario. Una Raspberry Pi 4/5 lo cambiaría todo.

### Notas por sistema
* **IBM PC**: cada juego puede ser una carpeta `Nombre.pc` con un `dosbox.bat` que lo arranque (como en
  Recalbox), un `.zip` (se descomprime solo la primera vez) o un `.exe` suelto. "Iniciar sin disco" abre
  el DOS con la unidad C: en `saves/ibmpc/c`.
* **Commodore**: los `.d64/.t64/.prg/.crt` arrancan solos (autostart).
* **Amiga**: sin Kickstart arranca con AROS. Para máxima compatibilidad copia `kick13.rom` (A500)
  o `kick31.rom` (A1200) en `bios/amiga/`. Formatos `.adf`, `.hdf`, `.lha` (WHDLoad).
* **Altair 8800**: arranca CP/M 2.2 en la terminal verde. Tus `.dsk` aparecen como unidad B:.
* **Macintosh**: necesita `bios/mac/mac.rom` (de un Mac II, IIci o Quadra 650/800) y un disco de
  sistema `bios/mac/system.hfv`. Apple publicó System 7.5.3 como descarga gratuita en 1998.
* **iMac G3**: elige un `.iso` de instalación de Mac OS 9 / Mac OS X 10.2-10.4; crea automáticamente un
  disco duro virtual de 4 GB en `saves/imac/`.
* **MAME (NEC, TRS-80, Osborne, HP-85, ZX81)**: copia el `.zip` de BIOS con el nombre de driver indicado
  en `bios/mame/` (por ejemplo `bios/mame/osborne1.zip`).
* **MSX**: los cartuchos `.rom` funcionan con C-BIOS (libre). Para disquetes `.dsk` necesitas las BIOS
  reales de un MSX2 con disco (por defecto Panasonic FS-A1GT) en la carpeta de openMSX.

## 8. Personalización
Copia `share/system/retropc.conf.example` a `share/system/retropc.conf` y descomenta lo que quieras
(máquina MSX por defecto, RAM del Mac, modelo Dragon, vídeo de MAME, tamaño de letra del Altair…).

Overclock seguro para Pi 2 (solo con disipador): edita `config.txt` en la partición de arranque
y descomenta las líneas de la sección *RetroPC OS*.

## 9. Solución de problemas
| Problema | Solución |
|---|---|
| "El emulador se cerró con error" | Mira `share/logs/last-run.log`; casi siempre falta una BIOS (menú → Comprobar BIOS). |
| Pantalla negra o sin imagen al arrancar | Prueba otro cable/puerto HDMI; `hdmi_safe=1` en `config.txt`. |
| No hay sonido | Por defecto sale por HDMI; para el jack: `sudo raspi-config` → System → Audio. |
| El mando no responde en el menú | Crea `share/system/pad.json` con tus números de botón. |
| SELECT+START no sale del emulador | Define `RETROPC_HOTKEY_CODES` en `retropc.conf` (códigos con `evtest`). |
| Quiero un terminal | Menú → Salir a la terminal (vuelves con `startx`), o SSH: `ssh retro@retropc`. |
| Desactivar el arranque automático | Crea el archivo vacío `share/system/no-autostart`. |

## 10. Estructura del proyecto
```
build-image.sh                 Genera la imagen .img.xz (PC Linux)
install-on-pi.sh               Instalador (lo usa build-image.sh o se ejecuta en la Pi)
.github/workflows/build-image.yml   Construcción automática en GitHub
overlay/opt/retropc/frontend/retropc.py   Interfaz (Python + pygame)
overlay/opt/retropc/systems.json          Catálogo de sistemas (editable)
overlay/opt/retropc/launchers/run.sh      Lanzador de cada emulador
overlay/opt/retropc/tools/padkill.py      Salida con SELECT+START / Ctrl+Mayús+Q
overlay/opt/retropc/tools/import-usb.sh   Importación desde USB
overlay/opt/retropc/configs/              Ajustes de DOSBox, MAME y ejemplo de personalización
```
Para añadir otro ordenador: añade una entrada a `systems.json` y su bloque en `run.sh`.

## 11. Legal
RetroPC OS está formado por software libre (Raspberry Pi OS/Debian, DOSBox, VICE, Fuse, Amiberry,
FS-UAE, LinApple, Basilisk II, SIMH, Atari800, Hatari, EmuTOS, Caprice32, openMSX, C-BIOS, MAME, QEMU,
XRoar, Free42) con sus respectivas licencias. Las BIOS y juegos comerciales siguen protegidos por
derechos de autor: usa solo copias de equipos y programas que poseas o de distribución libre.
