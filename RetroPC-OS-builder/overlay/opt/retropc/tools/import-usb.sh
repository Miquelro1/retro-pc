#!/bin/bash
# Copia roms/ y bios/ desde cualquier memoria USB conectada a ~retro/share
SHARE=/home/retro/share; MNT=/mnt/retropc-usb; found=0
mkdir -p "$MNT"
for dev in $(lsblk -rpno NAME,TRAN,TYPE | awk '$3=="part"{print $1}'); do
  case "$dev" in /dev/mmcblk*) continue;; esac
  mp=$(lsblk -no MOUNTPOINT "$dev" | head -n1)
  if [ -z "$mp" ]; then mount -o ro "$dev" "$MNT" 2>/dev/null || continue; mp="$MNT"; own=1; else own=0; fi
  for base in "$mp/retropc" "$mp"; do
    if [ -d "$base/roms" ] || [ -d "$base/bios" ]; then
      found=1; echo "Origen: $dev ($base)"
      for d in roms bios; do
        [ -d "$base/$d" ] || continue
        rsync -rt --info=name1 --ignore-existing "$base/$d/" "$SHARE/$d/" | sed 's/^/  + /'
      done
      break
    fi
  done
  [ "$own" = 1 ] && umount "$MNT"
done
chown -R retro:retro "$SHARE/roms" "$SHARE/bios"
if [ $found = 0 ]; then
  echo "No se encontro ninguna memoria USB con carpetas 'roms' o 'bios'."
  echo "Crea en el pendrive:  roms/<sistema>/...  y/o  bios/..."
else
  echo; echo "Importacion terminada. Ya puedes cerrar esta ventana."
fi
