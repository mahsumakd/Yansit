#!/bin/sh
set -eu
cd "$(dirname "$0")"
if ! /usr/bin/python3 -c 'import sys;sys.exit(sys.version_info<(3,5))' 2>/dev/null; then
    msg='Ekran Yansıtma için Python 3.5 veya üstü gerekli. Ön kontrol için sh Kontrol.sh komutunu çalıştırın.'
    printf '%s\n' "$msg" >&2
    if command -v zenity >/dev/null; then zenity --error --text="$msg"; fi
    exit 1
fi
exec /usr/bin/python3 -B ./launch.py "$@"
