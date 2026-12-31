#!/bin/bash
# RetroPC OS - lanzador universal.  Uso: run.sh <sistema> [archivo]
# Toda la salida queda en ~/share/logs/last-run.log
SYS="$1"; FILE="${2:-}"
SHARE="${RETROPC_SHARE:-$HOME/share}"
BIOS="$SHARE/bios"; SAVES="$SHARE/saves"; LOGS="$SHARE/logs"
BASE=/opt/retropc; CONF="$BASE/configs"
export PATH="$PATH:/usr/games:/usr/local/bin:/usr/local/games"
mkdir -p "$LOGS" "$SAVES/$SYS"
exec > "$LOGS/last-run.log" 2>&1
echo "== $(date) :: $SYS :: ${FILE:-<sin disco>}"
[ -f "$SHARE/system/retropc.conf" ] && { set -a; . "$SHARE/system/retropc.conf"; set +a; }  # ajustes del usuario

have() { command -v "$1" >/dev/null 2>&1; }
ext() { local e="${FILE##*.}"; echo "${e,,}"; }
TERM_OPTS=(-fullscreen -fa "DejaVu Sans Mono" -fs "${TERM_FONT:-18}" -bg black -fg "#33ff66" -bc -cr "#33ff66")

# ---------- MAME ----------
MAME_ROMPATH="$BIOS/mame;$BIOS;/usr/share/games/mame/roms"
mame_cmd() { # mame_cmd <driver> [opcion_medio]
  local drv="$1" media="${2:-}"
  CMD=(mame "$drv" -rompath "$MAME_ROMPATH" -skip_gameinfo -video "${MAME_VIDEO:-accel}"
       -cfg_directory "$SAVES/mame/cfg" -nvram_directory "$SAVES/mame/nvram"
       -snapshot_directory "$SHARE/screenshots" -state_directory "$SAVES/mame/sta"
       -homepath "$SAVES/mame" -ui_active)
  [ -n "$FILE" ] && [ -n "$media" ] && CMD+=("-$media" "$FILE")
  mkdir -p "$SAVES/mame/cfg" "$SAVES/mame/nvram" "$SAVES/mame/sta" "$SHARE/screenshots"
}

# ---------- descompresion de .zip para emuladores que no los leen ----------
unzip_cache() { # deja en $FILE el primer archivo con alguna de las extensiones dadas
  local tmp="/tmp/retropc-unzip"; rm -rf "$tmp"; mkdir -p "$tmp"
  unzip -o -qq "$FILE" -d "$tmp" || return
  local f
  for e in "$@"; do f=$(find "$tmp" -iname "*.$e" | sort | head -n1); [ -n "$f" ] && { FILE="$f"; return; }; done
}

CMD=()
case "$SYS" in
# ===================== IBM PC / MS-DOS =====================
ibmpc)
  DB=$(for b in dosbox dosbox-staging dosbox-x; do have $b && { echo $b; break; }; done)
  ARGS=(-conf "$CONF/dosbox.conf")
  if [ -z "$FILE" ]; then
    mkdir -p "$SAVES/ibmpc/c"; ARGS+=(-c "mount c \"$SAVES/ibmpc/c\"" -c "c:")
  else
    case "$(ext)" in
      conf) ARGS=(-conf "$CONF/dosbox.conf" -conf "$FILE") ;;
      zip)  D="$SAVES/ibmpc/$(basename "${FILE%.*}")"
            [ -d "$D" ] || { mkdir -p "$D"; unzip -o -qq "$FILE" -d "$D"; }
            ARGS+=(-c "mount c \"$D\"" -c "c:")
            [ -f "$D/dosbox.bat" ] && ARGS+=(-c "call dosbox.bat") ;;
      pc)   ARGS+=(-c "mount c \"$FILE\"" -c "c:")
            [ -f "$FILE/dosbox.bat" ] && ARGS+=(-c "call dosbox.bat") ;;
      *)    ARGS+=(-c "mount c \"$(dirname "$FILE")\"" -c "c:" -c "$(basename "$FILE")" -c "exit") ;;
    esac
  fi
  CMD=($DB "${ARGS[@]}") ;;
# ===================== Commodore (VICE) =====================
c64|vic20|c128|pet|plus4)
  case "$SYS" in c64) B=x64sc; have x64sc || B=x64;; vic20) B=xvic;; c128) B=x128;; pet) B=xpet;; plus4) B=xplus4;; esac
  CMD=($B -fullscreen)
  [ -n "$FILE" ] && CMD+=(-autostart "$FILE") ;;
# ===================== Amiga =====================
amiga)
  KS=""; for k in kick13.rom kick20.rom kick31.rom kick.rom; do [ -f "$BIOS/amiga/$k" ] && { KS="$BIOS/amiga/$k"; break; }; done
  if have amiberry; then
    CMD=(amiberry -G)
    [ -n "$KS" ] && CMD+=(-s "kickstart_rom_file=$KS")
    [ -n "$FILE" ] && CMD+=(--autoload "$FILE")
  else
    CMD=(fs-uae --fullscreen=1 --zoom=auto --base_dir="$SAVES/amiga")
    [ -n "$KS" ] && CMD+=(--kickstart_file="$KS")
    if [ -n "$FILE" ]; then case "$(ext)" in hdf) CMD+=(--hard_drive_0="$FILE");; *) CMD+=(--floppy_drive_0="$FILE");; esac; fi
  fi ;;
# ===================== Apple II =====================
apple2)
  if have linapple; then
    mkdir -p "$HOME/.linapple"
    CMD=(linapple -f)
    [ -n "$FILE" ] && { [ "$(ext)" = zip ] && unzip_cache dsk do po nib woz; CMD+=(--d1 "$FILE" -b); }
  else mame_cmd apple2ee flop1; fi ;;
# ===================== Sinclair =====================
zxspectrum)
  F=fuse-sdl; have fuse-sdl || F=fuse
  CMD=($F --full-screen --no-confirm-actions --auto-load)
  [ -n "$FILE" ] && CMD+=("$FILE") ;;
zx81) mame_cmd zx81 cass ;;
# ===================== MITS Altair 8800 (SIMH) =====================
altair)
  INI="/tmp/altair.ini"; CPM="$BASE/data/altair/cpm2.dsk"
  W="$SAVES/altair"; mkdir -p "$W"; [ -f "$W/cpm2.dsk" ] || cp "$CPM" "$W/cpm2.dsk" 2>/dev/null
  if [ -n "$FILE" ] && [ "$(ext)" = ini ]; then INI="$FILE"
  else
    {
      echo "set cpu 64k"; echo "set cpu noitrap"; echo "set cpu z80"; echo "set cpu altairrom"
      echo "set cpu nonbanked"; echo "reset cpu"; echo "set sio ansi"; echo "set sio nosleep"
      echo "attach dsk0 $W/cpm2.dsk"
      [ -n "$FILE" ] && echo "attach dsk1 $FILE"
      echo "echo"; echo "echo  MITS ALTAIR 8800 - CP/M 2.2 (SIMH AltairZ80)"
      echo "echo  Tu disco esta en B:   Para salir: Ctrl+E y despues 'quit'"
      echo "boot dsk"
    } > "$INI"
  fi
  cd "$W" && CMD=(xterm "${TERM_OPTS[@]}" -T Altair -e altairz80 "$INI") ;;
# ===================== Atari =====================
atari800)
  CMD=(atari800 -fullscreen -xl)
  [ -f "$BIOS/atari800/ATARIXL.ROM" ] && CMD+=(-xlxe_rom "$BIOS/atari800/ATARIXL.ROM")
  [ -f "$BIOS/atari800/ATARIBAS.ROM" ] && CMD+=(-basic_rom "$BIOS/atari800/ATARIBAS.ROM")
  if [ -n "$FILE" ]; then
    [ "$(ext)" = zip ] && unzip_cache atr xex xfd cas car bin rom com atx
    CMD+=("$FILE")
  fi ;;
atarist)
  TOS="$BIOS/atarist/tos.img"
  [ -f "$TOS" ] || TOS=$(ls /usr/share/emutos/etos*uk*.img /usr/share/emutos/etos*.img /usr/share/hatari/tos.img 2>/dev/null | head -n1)
  CMD=(hatari --fullscreen --statusbar false --confirm-quit false --fast-forward false)
  [ -n "$TOS" ] && CMD+=(--tos "$TOS")
  if [ -n "$FILE" ]; then
    [ "$(ext)" = zip ] && unzip_cache st msa stx dim ipf
    CMD+=(--disk-a "$FILE")
  fi ;;
# ===================== Amstrad CPC =====================
cpc)
  if [ -x /opt/caprice32/cap32 ]; then
    cd /opt/caprice32 && CMD=(./cap32)
    [ -n "$FILE" ] && { [ "$(ext)" = zip ] && unzip_cache dsk sna cdt voc cpr; CMD+=("$FILE"); }
  else
    case "$(ext)" in sna) M=snapshot;; cdt|voc) M=cass;; cpr) M=cart;; *) M=flop1;; esac
    mame_cmd cpc6128 $M
  fi ;;
# ===================== MSX =====================
msx)
  CMD=(openmsx -machine "${MSX_MACHINE:-C-BIOS_MSX2+}" -command "set fullscreen on")
  if [ -n "$FILE" ]; then
    case "$(ext)" in
      dsk) [ -z "${MSX_MACHINE:-}" ] && CMD[2]="${MSX_DISK_MACHINE:-Panasonic_FS-A1GT}"; CMD+=(-diska "$FILE") ;;
      cas) CMD+=(-cassetteplayer "$FILE") ;;
      *)   CMD+=(-cart "$FILE") ;;
    esac
  fi ;;
# ===================== NEC =====================
pc88) mame_cmd pc8801 flop1; [ "$(ext)" = t88 ] || [ "$(ext)" = cmt ] && mame_cmd pc8801 cass ;;
pc98) mame_cmd pc9801f flop1 ;;
# ===================== Apple Macintosh 68k =====================
mac)
  if have BasiliskII; then
    P="$HOME/.basilisk_ii_prefs"
    {
      echo "rom $BIOS/mac/mac.rom"
      [ -f "$BIOS/mac/system.hfv" ] && echo "disk $BIOS/mac/system.hfv"
      if [ -n "$FILE" ]; then case "$(ext)" in iso|toast) echo "cdrom $FILE";; *) echo "disk $FILE";; esac; fi
      echo "extfs $SAVES/mac"
      echo "screen dga/${MAC_W:-800}/${MAC_H:-600}"
      echo "ramsize $(( ${MAC_RAM_MB:-64} * 1024 * 1024 ))"
      echo "modelid 14"; echo "cpu 4"; echo "fpu true"; echo "nosound false"
      echo "nogui true"; echo "frameskip 2"; echo "idlewait true"
    } > "$P"
    CMD=(BasiliskII --config "$P")
  else mame_cmd macplus flop1; fi ;;
# ===================== iMac G3 (PowerPC) - experimental =====================
imac)
  [ -z "$FILE" ] && { echo "Necesitas una imagen (.iso de Mac OS 9 / OS X 10.x o disco .img/.qcow2)"; exit 2; }
  D="$SAVES/imac"; mkdir -p "$D"
  CMD=(qemu-system-ppc -M mac99,via=pmu -m "${IMAC_RAM_MB:-256}" -display sdl -full-screen -g 1024x768x32
       -device usb-kbd -device usb-mouse)
  case "$(ext)" in
    iso|toast|cdr)
      [ -f "$D/macos.qcow2" ] || qemu-img create -f qcow2 "$D/macos.qcow2" 4G
      CMD+=(-drive "file=$D/macos.qcow2,format=qcow2,media=disk" -cdrom "$FILE" -boot d) ;;
    *) CMD+=(-drive "file=$FILE,media=disk" -boot c) ;;
  esac ;;
# ===================== Hewlett-Packard =====================
hp85) mame_cmd hp85 tape ;;
hp42) B=free42dec; have free42dec || B=free42bin; CMD=($B) ;;
# ===================== Dragon / Tandy CoCo (XRoar) =====================
dragon|coco)
  if [ "$SYS" = dragon ]; then M=dragon32; [ -f "$BIOS/dragon/d64_1.rom" ] && M=dragon64; RP="$BIOS/dragon"
  else M=coco; [ -f "$BIOS/coco/disk11.rom" ] && M=coco; RP="$BIOS/coco"; fi
  CMD=(xroar -machine "${XROAR_MACHINE:-$M}" -rompath "$RP:$BIOS" -fs)
  [ -n "$FILE" ] && CMD+=(-run "$FILE") ;;
# ===================== Tandy TRS-80 =====================
trs80)
  case "$(ext)" in
    cas) mame_cmd trs80l2 cass ;;
    cmd) mame_cmd trs80l2 quik ;;
    "")  mame_cmd trs80l2 ;;
    *)   mame_cmd trs80m3 flop1 ;;
  esac ;;
# ===================== Osborne 1 =====================
osborne) mame_cmd osborne1 flop1 ;;
*) echo "Sistema desconocido: $SYS"; exit 1 ;;
esac

[ ${#CMD[@]} -eq 0 ] && { echo "Sin comando"; exit 1; }
echo "> ${CMD[*]}"
# padkill vigila SELECT+START / Ctrl+Mayus+Q y cierra el emulador
exec python3 "$BASE/tools/padkill.py" -- "${CMD[@]}"
