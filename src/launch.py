#!/usr/bin/python3
import os,sys,subprocess
from pathlib import Path
base=Path(__file__).resolve().parent
def choose(prefer_gtk=False):
    if not prefer_gtk:
        try:
            from PyQt5 import QtWidgets
            return 'app.py'
        except (ImportError,OSError): pass
    try:
        import gi
        gi.require_version('Gtk','3.0')
        from gi.repository import Gtk
        return 'lite.py'
    except (ImportError,OSError,ValueError):return None
if __name__=='__main__':
    if '--check' in sys.argv:target='check.py'
    else:target=choose('--gtk' in sys.argv)
    if target:
        os.execv(sys.executable,[sys.executable,'-B',str(base/target)]+sys.argv[1:])
    msg='Arayüz açılamıyor. PyQt5 veya GTK 3 ve Python GI desteği gerekiyor.'
    print(msg,file=sys.stderr)
    try:subprocess.call(['zenity','--error','--text',msg])
    except OSError:pass
    sys.exit(1)
