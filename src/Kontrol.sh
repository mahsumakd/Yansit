#!/bin/sh
set -eu
cd "$(dirname "$0")"
if /usr/bin/python3 -c 'import sys;sys.exit(sys.version_info<(3,5))' 2>/dev/null; then
    exec /usr/bin/python3 -B ./check.py --gui
fi
echo 'Ekran Yansıtma • Eski sistem ön kontrolü'
if test -r /etc/os-release; then grep '^PRETTY_NAME=' /etc/os-release || true; fi
uname -m
for c in python3 nmcli iw ffplay uxplay; do
    if command -v "$c" >/dev/null; then echo "$c bulundu"; else echo "$c görünmüyor"; fi
done
echo 'Bu sistemde uygulama Python 3.5 veya üstü gerektiriyor.'
echo 'Uygun telefon alıcısı harici HDMI girişinden de kullanılabilir.'
