#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""Local capability summary. Only selected, non-identifying fields are exported."""
import os,re,sys,platform,shutil,subprocess,importlib.util
from pathlib import Path

def run(*args):
    try:
        p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                         env=dict(os.environ,LC_ALL='C'),timeout=2)
        return p.stdout.decode('utf-8','replace')
    except (OSError,subprocess.TimeoutExpired): return ''

def text(path):
    try: return Path(path).read_text(encoding='utf8',errors='replace')
    except OSError: return ''

def version(s):
    m=re.search(r'(?<!\d)(\d+)\.(\d+)',s)
    return (int(m.group(1)),int(m.group(2))) if m else ()

BIN=Path(__file__).resolve().parent/'bin'
CONTROL='/run/ekran-yansitma.sock'

def receiver_tool(name):
    if not BIN.is_dir():return shutil.which(name)
    if name=='uxplay':
        import ctypes
        for abi in ('4','3'):
            try:ctypes.CDLL('libplist-2.0.so.'+abi)
            except OSError:continue
            f=BIN/('uxplay-'+abi)
            if os.access(str(f),os.X_OK):return str(f)
        return None
    f=BIN/name
    return str(f) if os.access(str(f),os.X_OK) else None

def ux():
    cmd=receiver_tool('uxplay')
    if not cmd: return False,'UxPlay veya libplist kütüphanesi bulunamadı'
    h=run(cmd,'-h')
    m=re.search(r'UxPlay\s+v?([0-9.]+)',h,re.I)
    v=' '+m.group(1) if m else ''
    if '-pin' not in h or '-nh' not in h or not re.search(r'\s-m\b',h):
        return False,'UxPlay'+v+' için PIN desteği doğrulanamadı. 1.67 veya üstü gerekli'
    return True,'UxPlay'+v+' • PIN seçeneği var'

def small():
    m=re.search(r'MemTotal:\s*(\d+)',text('/proc/meminfo'))
    return bool((m and int(m.group(1))<3100000) or (os.cpu_count() or 4)<=2)

def phy_support(raw):
    if not raw.strip() or 'Supported interface modes:' not in raw: return None
    for card in re.split(r'(?m)^Wiphy ',raw):
        modes=set(re.findall(r'(?m)^\s*\*\s+(P2P-client|P2P-GO)\s*$',card))
        if len(modes)==2:return True
    return False

def has(module):
    try: return importlib.util.find_spec(module) is not None
    except (ImportError,ValueError):return False

def collect():
    name=next((line.split('=',1)[1].strip('"') for line in text('/etc/os-release').splitlines()
               if line.startswith('PRETTY_NAME=')),'Linux')
    radio=run('nmcli','radio','wifi').strip()
    device='wifi-p2p' in run('nmcli','-t','-f','TYPE','device','status').splitlines()
    nm=version(run('nmcli','--version'))
    raw=run(shutil.which('iw') or '/usr/sbin/iw','list')
    phy=phy_support(raw)
    ap=bool(re.search(r'(?m)^\s*\*\s+AP\s*$',raw))
    ok,msg=ux()
    return dict(name=name,nm=nm,device=device,phy=phy,radio=radio,
        dnsmasq=bool(shutil.which('dnsmasq') or os.access('/usr/sbin/dnsmasq',os.X_OK)),player=bool(shutil.which('ffplay')),gio=has('gi'),qt=has('PyQt5.QtWidgets'),
        avahi=run('systemctl','is-active','avahi-daemon').strip()=='active',
        wpa=run('systemctl','is-active','wpa_supplicant').strip()=='active',
        avdec='Factory Details' in run('gst-inspect-1.0','avdec_h264'),
        ap=ap,mc=all(receiver_tool('miracle-'+x) for x in ('sinkctl','wifid','dhcp','gst')),
        daemon=Path(CONTROL).is_socket(),
        ok=ok,msg=msg)

def verdict(v):
    issues=[]
    if not v['gio']:issues.append('python3-gi eksik')
    if not v['player']:issues.append('FFplay eksik')
    if v['nm'] and v['nm']<(1,16):issues.append('NetworkManager çok eski')
    if v['radio']=='disabled':issues.append('Wi-Fi kapalı')
    if not v['device']:issues.append('P2P aygıtı görünmüyor')
    if v['phy'] is False:issues.append('kartın iki P2P modu birlikte görünmüyor')
    if not v['wpa']:issues.append('wpa_supplicant hizmetini kontrol edin')
    android=', '.join(issues) if issues else 'Cihazla Miracast eşleşmesini deneyin'
    if not v['ok']:apple=v['msg']
    elif not v['avahi']:apple='Avahi hizmetini ve yerel ağı kontrol edin'
    else:apple='Aynı yerel ağda AirPlay eşleşmesini deneyin'
    return android,apple

def report():
    v=collect()
    android,apple=verdict(v)
    yn=lambda flag:'var' if flag else 'doğrulanamadı'
    return '\n'.join(['DOĞRUDAN EKRAN YANSITMA 0.4.1   •   '+v['name'],
      'İşlemci mimarisi  '+platform.machine()+'    |    Python  '+platform.python_version(),
      'PyQt5  '+yn(v['qt'])+'    |    PyGObject  '+yn(v['gio']),
      'Önerilen görüntü modu  '+('Uyumluluk' if small() else 'Standart'),'',
      'ANDROID VE WINDOWS   /   Miracast • Wi-Fi Direct',
      'NetworkManager aracı  '+('.'.join(map(str,v['nm'])) or 'belirsiz')+'    |    P2P aygıtı  '+yn(v['device']),
      'Kartta P2P istemci ve grup sahibi  '+{True:'var',False:'birlikte görünmüyor',None:'belirsiz'}[v['phy']],
      'FFplay  '+yn(v['player'])+'    |    wpa_supplicant  '+yn(v['wpa']),
      'dnsmasq  '+yn(v['dnsmasq'])+'    |    Wi-Fi  '+(v['radio'] or 'belirsiz'),
      'Yerleşik alıcı  •  '+android,
      'MiracleCast  '+yn(v['mc'])+'    |    Otomatik başlatma soketi  '+yn(v['daemon']),'',
      'iPHONE   /   AirPlay','Geçici ağ için kartta AP modu  '+yn(v['ap']),
      'Avahi  '+yn(v['avahi'])+'    |    GStreamer H.264 (yazılım)  '+yn(v['avdec']),
      v['msg'] if v['ok'] else '', 'Sonuç  •  '+apple,'',
      'Bu kontrol canlı yansıtmayı doğrulamaz. Kartı veya hizmeti görünmeyen',
      'tahtalarda önce sürücü ve yetkiler kontrol edilmelidir.',
      'Gerekirse telefonla uyumlu harici alıcı HDMI girişinde kullanılabilir.'])

if __name__=='__main__':
    summary=report()
    if hasattr(sys.stdout,'buffer'):sys.stdout.buffer.write((summary+'\n').encode('utf-8'))
    else: print(summary)
    if '--gui' in sys.argv:
        try:
            import gi
            gi.require_version('Gtk','3.0')
            from gi.repository import Gtk
            if Gtk.init_check()[0]:
                dialog=Gtk.MessageDialog(None,0,Gtk.MessageType.INFO,Gtk.ButtonsType.CLOSE,'Doğrudan Ekran Yansıtma')
                dialog.format_secondary_text(summary)
                dialog.run()
                dialog.destroy()
        except (ValueError,ImportError,RuntimeError,TypeError):pass
