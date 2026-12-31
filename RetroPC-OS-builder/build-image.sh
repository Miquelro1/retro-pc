#!/bin/bash
# =============================================================================
#  RetroPC OS - generador de la imagen para Raspberry Pi 2 Model B
#  Requisitos: PC con Linux x86_64 (Ubuntu/Debian), root, ~20 GB libres, internet.
#     sudo apt install qemu-user-static binfmt-support xz-utils parted e2fsprogs \
#                      dosfstools wget zerofree
#     sudo ./build-image.sh                 (descarga la base automaticamente)
#     sudo ./build-image.sh --base fichero.img.xz   (usa una base ya descargada)
#  Resultado: deploy/RetroPC-OS-1.0-rpi2.img.xz  (+ .sha256)
# =============================================================================
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
VERSION=1.0
IMG_SIZE="${IMG_SIZE:-6800M}"   # cabe en una microSD de 8 GB; se expande sola al primer arranque
BASE_URL="${BASE_URL:-https://downloads.raspberrypi.com/raspios_oldstable_lite_armhf_latest}"
WORK="$HERE/work"; DEPLOY="$HERE/deploy"
OUT="$DEPLOY/RetroPC-OS-$VERSION-rpi2.img"
BASE=""
while [ $# -gt 0 ]; do case "$1" in --base) BASE="$2"; shift 2;; *) echo "opcion desconocida $1"; exit 1;; esac; done

[ "$(id -u)" -eq 0 ] || { echo "Ejecuta con sudo"; exit 1; }
for t in losetup parted e2fsck resize2fs xz wget chroot; do command -v $t >/dev/null || { echo "Falta $t"; exit 1; }; done
QEMU=$(command -v qemu-arm-static || true)
[ -n "$QEMU" ] || [ -e /proc/sys/fs/binfmt_misc/qemu-arm ] || { echo "Falta qemu-user-static (binfmt ARM)"; exit 1; }

mkdir -p "$WORK" "$DEPLOY"
ROOT="$WORK/root"; LOOP=""
cleanup() {
  set +e
  for m in dev/pts dev proc sys run boot/firmware boot; do mountpoint -q "$ROOT/$m" && umount -lf "$ROOT/$m"; done
  mountpoint -q "$ROOT" && umount -lf "$ROOT"
  [ -n "$LOOP" ] && losetup -d "$LOOP" 2>/dev/null
}
trap cleanup EXIT

echo "==> 1/6 Imagen base de Raspberry Pi OS Lite (Bookworm, 32 bits)"
if [ -z "$BASE" ]; then
  BASE="$WORK/base.img.xz"
  [ -s "$BASE" ] || wget --progress=dot:giga -O "$BASE" "$BASE_URL"
fi
case "$BASE" in
  *.xz) xz -dc "$BASE" > "$OUT" ;;
  *.zip) unzip -p "$BASE" '*.img' > "$OUT" ;;
  *) cp "$BASE" "$OUT" ;;
esac

echo "==> 2/6 Ampliando la imagen a $IMG_SIZE"
truncate -s "$IMG_SIZE" "$OUT"
parted -s "$OUT" resizepart 2 100%
LOOP=$(losetup -fP --show "$OUT")
sleep 1; partprobe "$LOOP" 2>/dev/null || true
e2fsck -fy "${LOOP}p2" || true
resize2fs "${LOOP}p2"

echo "==> 3/6 Montando"
mkdir -p "$ROOT"
mount "${LOOP}p2" "$ROOT"
BOOTDIR="$ROOT/boot/firmware"; [ -d "$BOOTDIR" ] || BOOTDIR="$ROOT/boot"
mount "${LOOP}p1" "$BOOTDIR"
mount --bind /dev "$ROOT/dev"; mount --bind /dev/pts "$ROOT/dev/pts"
mount -t proc proc "$ROOT/proc"; mount -t sysfs sys "$ROOT/sys"; mount -t tmpfs tmpfs "$ROOT/run"
[ -n "$QEMU" ] && cp "$QEMU" "$ROOT/usr/bin/"
cp --remove-destination /etc/resolv.conf "$ROOT/etc/resolv.conf"
# libarmmem no funciona bajo emulacion: se desactiva durante la construccion
[ -f "$ROOT/etc/ld.so.preload" ] && mv "$ROOT/etc/ld.so.preload" "$ROOT/etc/ld.so.preload.retropc"

echo "==> 4/6 Instalando RetroPC OS dentro de la imagen (emulado: 1-4 horas)"
rm -rf "$ROOT/tmp/retropc"; mkdir -p "$ROOT/tmp/retropc"
cp -r "$HERE/install-on-pi.sh" "$HERE/overlay" "$ROOT/tmp/retropc/"
chroot "$ROOT" /usr/bin/env -i HOME=/root TERM=xterm LANG=C.UTF-8 \
  PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  SKIP_SOURCE_BUILDS="${SKIP_SOURCE_BUILDS:-0}" SKIP_DOWNLOADS="${SKIP_DOWNLOADS:-0}" \
  RETRO_PASSWORD="${RETRO_PASSWORD:-retropc}" \
  bash /tmp/retropc/install-on-pi.sh --chroot
cp "$ROOT/var/log/retropc-install.log" "$DEPLOY/install.log" || true

echo "==> 5/6 Cerrando la imagen"
rm -rf "$ROOT/tmp/retropc"
[ -f "$ROOT/etc/ld.so.preload.retropc" ] && mv "$ROOT/etc/ld.so.preload.retropc" "$ROOT/etc/ld.so.preload"
[ -n "$QEMU" ] && rm -f "$ROOT/usr/bin/$(basename "$QEMU")"
: > "$ROOT/etc/resolv.conf" 2>/dev/null || true
sync
cleanup; LOOP=""
LOOP=$(losetup -fP --show "$OUT"); sleep 1
e2fsck -fy "${LOOP}p2" || true
command -v zerofree >/dev/null && zerofree "${LOOP}p2" || true
losetup -d "$LOOP"; LOOP=""

echo "==> 6/6 Comprimiendo"
rm -f "$OUT.xz"
xz -T0 -6 -v "$OUT"
( cd "$DEPLOY" && sha256sum "$(basename "$OUT").xz" > "$(basename "$OUT").xz.sha256" )
echo
echo "LISTO:  $OUT.xz"
echo "Grabala en la microSD con Raspberry Pi Imager (\"Use custom\") o balenaEtcher."
