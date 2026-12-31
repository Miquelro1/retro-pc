#!/bin/bash
# Bucle del frontend: si se cierra por error, vuelve a arrancar.
export RETROPC_SHARE="$HOME/share"
while true; do
  python3 /opt/retropc/frontend/retropc.py
  rc=$?
  [ $rc -eq 3 ] && exit 0          # "Salir a la terminal"
  [ $rc -eq 0 ] && exit 0
  sleep 2
done
