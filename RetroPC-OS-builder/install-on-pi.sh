#!/bin/bash
# =============================================================================
#  RetroPC OS - instalador
#  Convierte un Raspberry Pi OS Lite (Bookworm, 32 bits) en RetroPC OS.
#  - Lo ejecuta build-image.sh dentro de la imagen (modo --chroot)
#  - O puedes ejecutarlo directamente en tu Raspberry Pi:  sudo ./install-on-pi.sh
#
#  Variables opcionales:
#    SKIP_SOURCE_BUILDS=1   no compila Amiberry, Caprice32, LinApple ni Basilisk II
#    SKIP_DOWNLOADS=1       no descarga ROMs libres de VICE ni el disco CP/M del Altair
#    RETRO_PASSWORD=xxxx    contrasena del usuario 'retro' (por defecto: retropc)
# =============================================================================
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CHROOT=0; [ "${1:-}" = "--chroot" ] && CHROOT=1
LOG=/var/log/retropc-install.log
exec > >(tee -a "$LOG") 2>&1
export DEBIAN_FRONTEND=noninteractive
JOBS=$(nproc); [ "$JOBS" -gt 4 ] && JOBS=4
USER_NAME=retro; HOME_DIR=/home/retro; SHARE=$HOME_DIR/share
FAILED=()

say()  { echo -e "\n\033[1;32m==> $*\033[0m"; }
warn() { echo -e "\033[1;33m[aviso] $*\033[0m"; FAILED+=("$*"); }
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta como root (sudo)"; exit 1; }

. /etc/os-release
say "Base detectada: $PRETTY_NAME ($(uname -m) en $( [ $CHROOT = 1 ] && echo chroot || echo hardware))"
[ "${VERSION_CODENAME:-}" = bookworm ] || echo "AVISO: RetroPC OS esta probado sobre Bookworm; continuo igualmente."

# Instala paquetes; si el lote falla, los prueba uno a uno y anota los que faltan
apt_install() {
  apt-get install -y --no-install-recommends "$@" && return 0
  local p; for p in "$@"; do apt-get install -y --no-install-recommends "$p" || warn "paquete no disponible: $p"; done
}
apt_first() { # instala el primer paquete disponible de la lista
  local p; for p in "$@"; do apt-get install -y --no-install-recommends "$p" && return 0; done
  warn "ninguno disponible: $*"; return 1
}

# ---------------------------------------------------------------- repositorios
say "Activando repositorios contrib y non-free"
for f in /etc/apt/sources.list /etc/apt/sources.list.d/*.list; do
  [ -f "$f" ] && sed -i -E '/debian\.org/ s/^(deb(-src)? [^#]* main)( non-free-firmware)?$/\1 contrib non-free non-free-firmware/' "$f"
done
apt-get update

# ---------------------------------------------------------------- base grafica
say "Instalando entorno grafico minimo (X11 sin escritorio)"
apt_install xserver-xorg-core xserver-xorg-input-libinput xserver-xorg-video-fbdev xinit x11-xserver-utils \
  x11-xkb-utils xterm fonts-dejavu-core python3 python3-pygame python3-evdev \
  alsa-utils libgl1-mesa-dri mesa-utils unzip p7zip-full rsync wget ca-certificates sudo \
  samba avahi-daemon dbus-x11 usbutils
apt_first xserver-xorg-video-modesetting xserver-xorg-core >/dev/null

# ---------------------------------------------------------------- emuladores
say "Instalando emuladores desde los repositorios"
apt_first dosbox dosbox-staging dosbox-x                 # IBM PC
apt_install vice                                          # Commodore 64/VIC-20/128/PET/Plus4
apt_install fuse-emulator-sdl spectrum-roms fuse-emulator-utils   # Sinclair ZX Spectrum
apt_install atari800                                      # Atari 8 bits (con Altirra OS libre)
apt_install hatari emutos                                 # Atari ST + TOS libre
apt_install openmsx cbios                                 # MSX + BIOS libre
apt_install xroar                                         # Dragon 32/64 + Tandy CoCo
apt_install simh                                          # MITS Altair 8800 (altairz80)
apt_install mame                                          # NEC, TRS-80, Osborne, HP-85, ZX81, Apple II...
apt_install qemu-system-ppc qemu-utils                    # iMac G3 (experimental)
apt_first free42-nologo free42                            # HP-42S
apt_install fs-uae                                        # Amiga (respaldo si Amiberry no compila)

# ---------------------------------------------------------------- compilaciones
build_from_git() { # build_from_git <nombre> <url> <ref|""> <funcion>
  local name="$1" url="$2" ref="$3" fn="$4" dir="/usr/local/src/$1"
  say "Compilando $name (puede tardar)"
  rm -rf "$dir"
  if [ -n "$ref" ]; then git clone --depth 1 --branch "$ref" "$url" "$dir" || git clone --depth 1 "$url" "$dir"
  else git clone --depth 1 "$url" "$dir"; fi || { warn "no se pudo descargar $name"; return 1; }
  ( cd "$dir" && set -e && $fn ) || { warn "fallo la compilacion de $name (se usara el respaldo)"; return 1; }
}

b_amiberry() {
  cmake -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr/local
  cmake --build build -j"$JOBS"
  cmake --install build
  command -v amiberry >/dev/null || install -m755 build/amiberry /usr/local/bin/amiberry
}
b_caprice32() {
  make -j"$JOBS" APP_PATH=/opt/caprice32
  rm -rf /opt/caprice32; mkdir -p /opt/caprice32
  cp -r cap32 cap32.cfg rom resources /opt/caprice32/ 2>/dev/null || cp -r cap32 cap32.cfg rom /opt/caprice32/
  sed -i -E 's/^scr_window=.*/scr_window=0/; s/^scr_scale=.*/scr_scale=2/' /opt/caprice32/cap32.cfg
  sed -i -E 's|^rom_path=.*|rom_path=/opt/caprice32/rom|' /opt/caprice32/cap32.cfg
  chmod -R a+rwX /opt/caprice32
}
b_linapple() {
  make -j"$JOBS"
  make install
}
b_basilisk() {
  cd BasiliskII/src/Unix
  NO_CONFIGURE=1 ./autogen.sh
  ./configure --enable-sdl-video --enable-sdl-audio --disable-vosf --without-mon --without-esd \
              --without-gtk --disable-jit-compiler --disable-nls
  make -j"$JOBS"
  install -m755 BasiliskII /usr/local/bin/BasiliskII
}

if [ "${SKIP_SOURCE_BUILDS:-0}" != 1 ]; then
  say "Instalando herramientas de compilacion"
  apt_install build-essential git cmake autoconf automake libtool pkg-config \
    libsdl2-dev libsdl2-image-dev libsdl2-ttf-dev libflac-dev libmpg123-dev libpng-dev libmpeg2-4-dev \
    libserialport-dev libportmidi-dev libenet-dev libzstd-dev libxml2-dev zlib1g-dev libfreetype-dev \
    libcurl4-openssl-dev libzip-dev imagemagick libgl-dev
  apt_first libsdl1.2-dev libsdl1.2-compat-dev
  build_from_git amiberry   https://github.com/BlitterStudio/amiberry.git  "${AMIBERRY_REF:-}" b_amiberry
  build_from_git caprice32  https://github.com/ColinPitrat/caprice32.git  "${CAPRICE_REF:-}"  b_caprice32
  build_from_git linapple   https://github.com/linappleii/linapple.git    "${LINAPPLE_REF:-}" b_linapple
  build_from_git basilisk2  https://github.com/kanjitalk755/macemu.git    "${MACEMU_REF:-}"   b_basilisk
  rm -rf /usr/local/src/*
fi

# ---------------------------------------------------------------- descargas libres
if [ "${SKIP_DOWNLOADS:-0}" != 1 ]; then
  # Debian distribuye VICE sin las ROMs de Commodore; el proyecto VICE si las incluye
  if ! ls /usr/share/vice/C64/kernal* /usr/lib/vice/C64/kernal* >/dev/null 2>&1; then
    say "Anadiendo las ROMs de sistema de VICE (Commodore)"
    VV=$(dpkg-query -W -f='${Version}' vice 2>/dev/null | sed -E 's/^([0-9]+\.[0-9]+(\.[0-9]+)?).*/\1/')
    VV=${VV:-3.7.1}; T=/tmp/vice.tgz
    if wget -q -O "$T" "https://sourceforge.net/projects/vice-emu/files/releases/vice-$VV.tar.gz/download"; then
      tar -xzf "$T" -C /tmp && for d in C64 C128 VIC20 PET PLUS4 DRIVES PRINTER CBM-II C64DTV SCPU64; do
        [ -d "/tmp/vice-$VV/data/$d" ] && { mkdir -p "/usr/share/vice/$d"; cp -rn "/tmp/vice-$VV/data/$d/." "/usr/share/vice/$d/"; }
      done
      rm -rf "$T" "/tmp/vice-$VV"
    else warn "no se pudieron descargar las ROMs de VICE (copialas en /usr/share/vice)"; fi
  fi
  say "Descargando CP/M 2.2 para el Altair (distribucion libre de Peter Schorn)"
  mkdir -p /opt/retropc/data/altair
  if wget -q -O /tmp/cpm2.zip https://schorn.ch/cpm/zip/cpm2.zip; then
    unzip -o -qq /tmp/cpm2.zip -d /tmp/cpm2 && find /tmp/cpm2 -iname 'cpm2.dsk' -exec cp {} /opt/retropc/data/altair/cpm2.dsk \;
    rm -rf /tmp/cpm2 /tmp/cpm2.zip
  else warn "no se pudo descargar CP/M para el Altair"; fi
fi

# ---------------------------------------------------------------- usuario
say "Configurando el usuario '$USER_NAME'"
FIRST=$(getent passwd 1000 | cut -d: -f1 || true)
if [ $CHROOT = 1 ] && [ -n "$FIRST" ] && [ "$FIRST" != "$USER_NAME" ]; then
  # Dentro de la imagen: se renombra el usuario por defecto
  usermod -l "$USER_NAME" -d "$HOME_DIR" -m "$FIRST" 2>/dev/null || usermod -l "$USER_NAME" -d "$HOME_DIR" "$FIRST"
  groupmod -n "$USER_NAME" "$FIRST" 2>/dev/null || true
else
  # En una Pi en uso: se crea un usuario nuevo y se respeta el existente
  id "$USER_NAME" >/dev/null 2>&1 || useradd -m -s /bin/bash "$USER_NAME"
fi
echo "$USER_NAME:${RETRO_PASSWORD:-retropc}" | chpasswd
for g in audio video input render plugdev netdev dialout tty sudo; do getent group $g >/dev/null && usermod -aG $g "$USER_NAME"; done
# Desactiva el asistente de primer arranque de Raspberry Pi OS (ya hay usuario)
systemctl disable userconfig.service 2>/dev/null || true
rm -f /etc/ssh/sshd_config.d/rename_user.conf /etc/xdg/autostart/piwiz.desktop
systemctl enable getty@tty1.service ssh 2>/dev/null || true
grep -q '^allowed_users' /etc/X11/Xwrapper.config 2>/dev/null && sed -i 's/^allowed_users=.*/allowed_users=anybody/' /etc/X11/Xwrapper.config \
  || printf 'allowed_users=anybody\nneeds_root_rights=yes\n' > /etc/X11/Xwrapper.config

# ---------------------------------------------------------------- ficheros del sistema
say "Copiando RetroPC OS"
cp -r --preserve=mode,timestamps "$HERE/overlay/." /
chmod 0440 /etc/sudoers.d/010-retropc
chmod +x /opt/retropc/launchers/*.sh /opt/retropc/tools/* /opt/retropc/frontend/*.sh

# ---------------------------------------------------------------- carpeta compartida
say "Creando la carpeta compartida"
python3 - <<'PY'
import json, os
systems = json.load(open("/opt/retropc/systems.json"))["systems"]
share = "/home/retro/share"
for sub in ("bios/mame", "saves", "screenshots", "logs", "system"):
    os.makedirs(os.path.join(share, sub), exist_ok=True)
for s in systems:
    d = os.path.join(share, "roms", s["id"])
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "_LEEME.txt"), "w") as f:
        f.write("%s (%s, %s)\nEmulador: %s\nFormatos: %s\n" % (s["name"], s["maker"], s["year"], s["emulator"], " ".join(s["extensions"])))
        if s.get("notes"): f.write("\n%s\n" % s["notes"])
        for b in s.get("bios", []):
            f.write("\nBIOS %s: bios/%s - %s\n" % ("OBLIGATORIA" if b["required"] else "opcional", b["file"], b["desc"]))
    for b in s.get("bios", []):
        os.makedirs(os.path.dirname(os.path.join(share, "bios", b["file"])), exist_ok=True)
PY
cp -n /opt/retropc/configs/retropc.conf.example "$SHARE/system/retropc.conf.example"
mkdir -p "$HOME_DIR/.mame" && cp /opt/retropc/configs/mame/mame.ini "$HOME_DIR/.mame/mame.ini"
# Juegos de ejemplo libres incluidos (programas de demostracion propios)
mkdir -p "$SHARE/roms/ibmpc/Demo RetroPC.pc"
cat > "$SHARE/roms/ibmpc/Demo RetroPC.pc/dosbox.bat" <<'BAT'
@echo off
echo Bienvenido a RetroPC OS - IBM PC.
echo Copia tus juegos de MS-DOS en roms/ibmpc/ (carpeta "Juego.pc" con dosbox.bat dentro).
dir
BAT
chown -R "$USER_NAME:$USER_NAME" "$HOME_DIR"

# ---------------------------------------------------------------- red y samba
say "Configurando red (Samba + nombre retropc)"
grep -q 'smb-retropc.conf' /etc/samba/smb.conf 2>/dev/null || {
  sed -i 's/^\[global\]/[global]\n   map to guest = Bad User\n   server min protocol = SMB2/' /etc/samba/smb.conf
  echo "include = /etc/samba/smb-retropc.conf" >> /etc/samba/smb.conf; }
echo retropc > /etc/hostname
sed -i -E 's/^(127\.0\.1\.1\s+).*/\1retropc/' /etc/hosts; grep -q retropc /etc/hosts || echo "127.0.1.1 retropc" >> /etc/hosts
systemctl enable smbd nmbd avahi-daemon 2>/dev/null || true

# ---------------------------------------------------------------- arranque Pi
BOOT=/boot/firmware; [ -d $BOOT ] || BOOT=/boot
say "Ajustando el arranque ($BOOT)"
if [ -f $BOOT/config.txt ] && ! grep -q 'RetroPC OS' $BOOT/config.txt; then
cat >> $BOOT/config.txt <<'CFG'

# ---------------- RetroPC OS ----------------
[all]
disable_splash=1
hdmi_force_hotplug=1
hdmi_drive=2
gpu_mem=128
dtparam=audio=on
# Overclock moderado y seguro para Raspberry Pi 2 (descomenta si tienes disipador):
#arm_freq=1000
#core_freq=500
#sdram_freq=500
#over_voltage=2
CFG
fi
if [ -f $BOOT/cmdline.txt ] && ! grep -q 'logo.nologo' $BOOT/cmdline.txt; then
  sed -i 's/$/ quiet loglevel=3 logo.nologo vt.global_cursor_default=0 consoleblank=0/' $BOOT/cmdline.txt
  sed -i 's/ console=tty1/ console=tty3/' $BOOT/cmdline.txt
fi
# Reduce escrituras en la microSD
systemctl disable apt-daily.timer apt-daily-upgrade.timer man-db.timer 2>/dev/null || true
cat > /etc/motd <<'MOTD'

  ____      _             ____   ____    ___  ____
 |  _ \ ___| |_ _ __ ___ |  _ \ / ___|  / _ \/ ___|
 | |_) / _ \ __| '__/ _ \| |_) | |     | | | \___ \
 |  _ <  __/ |_| | | (_) |  __/| |___  | |_| |___) |
 |_| \_\___|\__|_|  \___/|_|    \____|  \___/|____/

  Volver a la interfaz:  startx     |   Carpeta de juegos: ~/share/roms
MOTD

# ---------------------------------------------------------------- limpieza
say "Limpiando"
apt-get clean; rm -rf /var/lib/apt/lists/* /tmp/* 2>/dev/null || true
echo "RetroPC OS 1.0 - $(date -u +%F)" > /etc/retropc-release

say "Resumen: emuladores disponibles"
for b in dosbox x64sc xvic x128 xpet xplus4 amiberry fs-uae linapple fuse-sdl mame altairz80 atari800 hatari \
         openmsx BasiliskII qemu-system-ppc free42dec xroar; do
  printf '  %-16s %s\n' "$b" "$(command -v $b >/dev/null || [ -x /usr/games/$b ] && echo OK || echo '--')"
done
[ -x /opt/caprice32/cap32 ] && echo "  caprice32        OK" || echo "  caprice32        -- (se usara MAME)"
if [ ${#FAILED[@]} -gt 0 ]; then echo; echo "Avisos:"; printf '  - %s\n' "${FAILED[@]}"; fi
say "RetroPC OS instalado. $( [ $CHROOT = 1 ] && echo 'Imagen lista para cerrar.' || echo 'Reinicia con: sudo reboot')"
