#!/bin/sh
set -eu
cd "$(dirname "$0")"
v=../inputs
p=$(mktemp -d)
trap 'rm -rf "$p"' EXIT
chmod 755 "$p"
d="$p/usr/share/doc/tahta-yansit"
a="$p/usr/lib/tahta-yansit"
u="$p/lib/systemd/system"
mkdir -p "$p/DEBIAN" "$p/usr/bin" "$a/bin" "$u" "$p/usr/share/applications" "$p/usr/share/pixmaps" "$d/sources" "$d/licenses"
cat > "$p/DEBIAN/control" <<'END'
Package: tahta-yansit
Version: 0.4.1
Architecture: amd64
Section: education
Priority: optional
Maintainer: Ekran Yansitma <tahta-yansit@example.invalid>
Depends: python3 (>= 3.9), python3-gi, python3-pyqt5 | gir1.2-gtk-3.0,
 libqrencode4, iproute2, iw, ffmpeg, network-manager (>= 1.30), wpasupplicant, dnsmasq-base,
 avahi-daemon, libavahi-compat-libdnssd1, libplist-2.0-4 | libplist3,
 libssl3t64 | libssl3, libglib2.0-0t64 | libglib2.0-0, libreadline8t64 | libreadline8,
 libdbus-1-3, dbus, dbus-bin, dbus-daemon, systemd (>= 247), libsystemd0, libudev1,
 libx11-6, libgcc-s1, libstdc++6, libc6 (>= 2.34), init-system-helpers,
 libgstreamer1.0-0 (>= 1.22), libgstreamer-plugins-base1.0-0 (>= 1.22),
 gstreamer1.0-tools, gstreamer1.0-libav, gstreamer1.0-plugins-base,
 gstreamer1.0-plugins-good, gstreamer1.0-plugins-bad, gstreamer1.0-x
Description: Dogrudan Ekran Yansitma - wireless screen receiver for interactive boards
 Turkish touchscreen interface with bundled UxPlay and MiracleCast,
 on-demand Wi-Fi control and a local hardware check. Pilot release.
END
install -m755 postinst prerm postrm "$p/DEBIAN/"
install -m644 ekran-yansitma.socket ekran-yansitma@.service "$u/"
printf '%s\n' '#!/bin/sh' 'exec /usr/bin/python3 -B /usr/lib/tahta-yansit/launch.py "$@"' > "$p/usr/bin/tahta-yansit"
chmod 755 "$p/usr/bin/tahta-yansit"
install -m644 app.py lite.py launch.py compat.py android.py check.py wfd.py engines.py radio.py logo.png "$a/"
install -m755 advertise "$a/"
for b in miracle-sinkctl miracle-wifid miracle-dhcp miracle-gst uxplay-3 uxplay-4;do
    install -m755 "$v/bin/$b" "$a/bin/"
done
ln -s ../../lib/tahta-yansit/logo.png "$p/usr/share/pixmaps/ekran-yansitma.png"
ln -s tahta-yansit "$p/usr/bin/ekran-yansitma"
install -m644 tahta-yansit.desktop "$p/usr/share/applications/"
install -m644 KILAVUZ.txt BILESENLER.txt "$d/"
install -m644 "$v"/miraclecast-master/COPYING "$v"/miraclecast-master/LICENSE* "$d/licenses/"
install -m644 "$v/UxPlay-1.73.7/LICENSE" "$d/licenses/UxPlay"
install -m644 "$v/UxPlay-1.73.7/lib/llhttp/LICENSE-MIT" /usr/share/common-licenses/GPL-3 /usr/share/common-licenses/LGPL-2.1 "$d/licenses/"
install -m644 "$v"/master.tar.gz "$v"/uxplay_1.73.7.orig.tar.gz "$v"/private-bus.patch "$v"/compile.sh "$v"/headers.txt "$d/sources/"
tar --owner=0 --group=0 -czf "$d/sources/application.tar.gz" *.py *.sh advertise postinst prerm postrm *.desktop *.service *.socket *.txt
(cd "$d/sources" && sha256sum *.tar.gz *.patch *.sh headers.txt > SHA256SUMS)
(cd "$p" && find usr lib -type f -print0 | LC_ALL=C sort -z | xargs -0 md5sum > DEBIAN/md5sums)
printf 'Installed-Size: %s\n' "$(du -sk "$p/usr" "$p/lib" | awk '{n+=$1}END{print n}')" >> "$p/DEBIAN/control"
dpkg-deb --root-owner-group -Zxz --build "$p" "${1:-../Ekran-Yansitma_0.4.1_amd64.deb}"
