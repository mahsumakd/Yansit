"""Common code for both desktop front ends."""
import os,sys,random,shutil
from pathlib import Path
from check import run
BASE=Path(__file__).resolve().parent

def four():
    return str(random.SystemRandom().randrange(1000,10000))

def ios_args(name,pin,safe):
    args=['-n',name,'-nh','-pin',pin,'-fs']
    if safe:
        args+=['-s','1280x720@30']
        if 'Factory Details' in run('gst-inspect-1.0','avdec_h264'):args+=['-avdec']
    return args+['-m']

def android_args(safe):
    return ['-B',str(BASE/'android.py')]+(['--safe'] if safe else [])

def options(apple):
    return ['Aynı yerel ağ', 'Geçici Wi-Fi ağı'] if apple else ['Yansıt']

def help_text(device,second):
    if device=='iPhone':
        first=('iPhone ile tahtayı aynı yerel ağa bağlayın.' if not second else
               'Ağı başlatın. iPhone ile tahtadaki QR kodu tarayın veya Wi-Fi bilgilerini girin.')
        note=('AirPlay için cihazlar birbirini yerel ağda görebilmeli.' if not second else
              'Deneysel. Boş bir Wi-Fi kartı ve okulun erişim noktası izni gerekir. Wi-Fi parolası sınıfta görünür.')
        return ('AirPlay',[first,'Denetim Merkezi’nde Ekran Yansıtma’yı açın.',
                'Tahtanın adını seçin. İstenirse AirPlay PIN’ini girin.'],note)
    windows=device=='Windows'
    steps=['Wi-Fi’yi açın. Tahtada alıcıyı başlatın.',
           'Windows + K tuşlarına basın ve tahtayı seçin.' if windows else 'Smart View veya Kablosuz ekran menüsünden tahtayı seçin.',
           'Windows + P ile Yinele veya Genişlet’i seçin.' if windows else 'Ders bitince telefonda yansıtmayı durdurun.']
    if True:note='Wi-Fi açık olmalıdır. Kablosuz internet bağlıysa önce bağlantısını kesin. Ethernet bağlantısı korunur. Alıcıyı gözetimsiz bırakmayın.'
    elif windows:note='Windows 10 veya 11 ve Miracast desteği gerekir. Yalnızca kendi cihazınızı onaylayın.'
    else:note='Telefonda Miracast gerekir. Yalnızca Google Cast sunan cihazlar bağlanamaz.'
    return ('Miracast   /   Wi-Fi Direct',steps,note)

def handler(device,second,safe):
    if device=='iPhone':
        if not second:return 'lan'
        return 'classroom'
    return 'miracle'

def worker_args(engine,safe):
    if engine=='native':return android_args(safe)
    if engine not in ('classroom','miracle'):raise ValueError(engine)
    return ['-B',str(BASE/'engines.py'),engine]+(['--safe'] if safe else [])

def wifi_code(ssid,key):
    # Generated names and keys contain only ASCII letters, digits and hyphens.
    import ctypes as c
    class Code(c.Structure):
        _fields_=[('version',c.c_int),('width',c.c_int),('data',c.POINTER(c.c_ubyte))]
    try:lib=c.CDLL('libqrencode.so.4')
    except OSError:return None
    fn=lib.QRcode_encodeString8bit
    fn.argtypes=[c.c_char_p,c.c_int,c.c_int];fn.restype=c.POINTER(Code)
    lib.QRcode_free.argtypes=[c.POINTER(Code)];lib.QRcode_free.restype=None
    payload=('WIFI:T:WPA;S:'+ssid+';P:'+key+';;').encode('ascii')
    ptr=fn(payload,0,1)
    if not ptr:return None
    try:
        w=ptr.contents.width
        return [[ptr.contents.data[y*w+x]&1 for x in range(w)] for y in range(w)]
    finally:lib.QRcode_free(ptr)
