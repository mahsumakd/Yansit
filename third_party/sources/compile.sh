#!/bin/bash
set -eu
cd "$(dirname "$0")"
base=$PWD
inc=$base/sysroot/usr/include
lib=$base/sysroot/usr/lib/x86_64-linux-gnu
mkdir -p bin obj
flags=(-O2 -fstack-protector-strong -D_FORTIFY_SOURCE=2 -fPIE -march=x86-64 -mtune=generic -I"$inc" -I"$inc/x86_64-linux-gnu" -I"$inc/glib-2.0" -I"$lib/glib-2.0/include" -I"$inc/dbus-1.0" -I"$lib/dbus-1.0/include" -I"$inc/gstreamer-1.0" -I"$inc/avahi-compat-libdns_sd")
link=(-pie -Wl,-z,relro,-z,now,--as-needed -pthread -l:libglib-2.0.so.0 -lm)
if [[ ${1:-both} != ux ]]; then
cd miraclecast-master
printf '%s\n' '#define BUILD_BINDIR "/usr/lib/tahta-yansit/bin"' '#define PACKAGE_STRING "MiracleCast 1"' > config.h
mc=(-std=gnu11 -D_GNU_SOURCE -DHAVE_READLINE -DENABLE_SYSTEMD -DIP_BINARY=/bin/ip -I. -Isrc/shared -Wno-incompatible-pointer-types)
mcl=(-l:libsystemd.so.0 -l:libudev.so.1 -l:libreadline.so.8 "${link[@]}")
gcc "${flags[@]}" "${mc[@]}" -c src/shared/*.c
gcc "${flags[@]}" "${mc[@]}" src/ctl/{ctl-cli,ctl-sink,ctl-wifi,sinkctl,wfd}.c *.o "${mcl[@]}" -o ../bin/miracle-sinkctl
gcc "${flags[@]}" "${mc[@]}" src/wifi/*.c *.o "${mcl[@]}" -o ../bin/miracle-wifid
gcc "${flags[@]}" "${mc[@]}" src/dhcp/*.c *.o "${mcl[@]}" -o ../bin/miracle-dhcp
cp res/miracle-gst ../bin/
cd ..
fi
if [[ ${1:-both} != mc ]]; then
cd UxPlay-1.73.7
ux=(-DDBUS -DSUPPRESS_AVAHI_COMPAT_WARNING -DX_DISPLAY_FIX -DNOHOLD -DSTANDALONE -D__STDC_CONSTANT_MACROS -D__STDC_LIMIT_MACROS -DTARGET_POSIX -D_LINUX -D_REENTRANT -D_LARGEFILE64_SOURCE -D_FILE_OFFSET_BITS=64 -DOPENSSL_API_COMPAT=0x10101000L -DPLIST_210 -Ilib/llhttp -Ilib/playfair)
extralibs=(-l:libdbus-1.so.3 -l:libX11.so.6 -l:libcrypto.so.3 "$lib/libdns_sd.so.1" -l:libgstreamer-1.0.so.0 -l:libgstvideo-1.0.so.0 -l:libgstapp-1.0.so.0 -l:libgstsdp-1.0.so.0 -l:libgstbase-1.0.so.0 -l:libgobject-2.0.so.0 -l:libgio-2.0.so.0)
for n in 3 4;do
 if [[ $n == 3 ]];then plist="$lib/libplist-2.0.so.3";extra=();else plist=-l:libplist-2.0.so.4;extra=(-I"$base/plist4/usr/include" -DPLIST_230);fi
 by="$base/obj/ux$n";mkdir -p "$by";d=$PWD
 gcc "${extra[@]}" "${flags[@]}" "${ux[@]}" -std=gnu11 -c lib/*.c lib/llhttp/*.c lib/playfair/*.c renderers/*.c
 mv *.o "$by/"
 g++ -std=c++11 -nostdinc++ -I"$inc/c++/12" -I"$inc/x86_64-linux-gnu/c++/12" "${extra[@]}" "${flags[@]}" "${ux[@]}" uxplay.cpp "$by"/*.o "$plist" "${extralibs[@]}" "${link[@]}" -o ../bin/uxplay-$n
done
fi
cd "$base"
for x in bin/*;do if file "$x"|grep -q ELF;then strip --strip-unneeded "$x";fi;done
