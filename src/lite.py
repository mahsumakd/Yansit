#!/usr/bin/python3
"""Alternative GTK 3 front end for machines without Qt 5."""
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk,Gdk,GLib
import json,os,signal,sys,shutil,subprocess,threading,time
from check import receiver_tool,ux,report,small
from compat import BASE,worker_args,ios_args,four,handler,help_text,options

def worker(func,*args):
    t=threading.Thread(target=func,args=args)
    t.daemon=True
    t.start()

def button(text,callback):
    b=Gtk.Button.new_with_label(text)
    b.connect('clicked',callback)
    b.set_size_request(-1,52)
    return b

def label(text):
    w=Gtk.Label(label=text)
    w.set_line_wrap(True)
    w.set_xalign(0)
    w.set_max_width_chars(78)
    return w

class Lite(Gtk.Window):
    def __init__(self):
        Gtk.Window.__init__(self,title='Yansıt')
        self.set_wmclass('tahta-yansit','tahta-yansit')
        self.set_icon_from_file(str(BASE/'logo.png'))
        self.p=None
        self.closing=False
        self.set_default_size(800,570)
        self.connect('delete-event',self.close_request)
        self.connect('destroy',lambda *_:Gtk.main_quit())
        viewport=Gtk.ScrolledWindow()
        outer=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(outer)
        outer.pack_start(viewport,True,True,0)
        credit=Gtk.Label()
        credit.set_markup('<small>Geliştirici: Mahsum Akdemir\nmahsum.akd@gmail.com</small>')
        credit.set_xalign(1)
        credit.set_justify(Gtk.Justification.RIGHT)
        credit.set_margin_end(16)
        credit.set_margin_bottom(10)
        outer.pack_end(credit,False,False,0)
        layout=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=14)
        layout.set_border_width(20)
        viewport.add(layout)
        def add(w):layout.pack_start(w,False,False,0)
        title=label('')
        title.set_markup('<span size="xx-large" weight="bold">Yansıt</span>')
        add(title)
        bar=Gtk.Box(spacing=12,homogeneous=True)
        self.an=button('Android',lambda *_:self.mode(False))
        self.ios=button('iPhone',lambda *_:self.mode(True))
        self.win=button('Windows',lambda *_:self.mode(False,True))
        self.info=button('Tahtayı kontrol et',self.check)
        for w in (self.an,self.ios,self.win,self.info):bar.pack_start(w,True,True,0)
        add(bar)
        self.route=Gtk.ComboBoxText()
        self.route.connect('changed',self.explain)
        add(self.route)
        self.help=label('')
        add(self.help)
        self.safe=Gtk.CheckButton.new_with_label('Uyumluluk modu • Eski grafik sürücüleri için')
        self.safe.set_active(small() or '--safe' in sys.argv)
        add(self.safe)
        self.code=label('')
        add(self.code)
        self.state=label('')
        self.state.set_selectable(True)
        add(self.state)
        self.go=button('Yansıtmayı başlat',self.start)
        self.yes=button('Bu cihaza izin ver',self.allow)
        self.end=button('Oturumu kapat',self.stop)
        for w in (self.go,self.yes,self.end):add(w)
        add(label('Bildirimleri sessize alın. Ders sonunda telefondan ve tahtadan oturumu kapatın.'))
        add(button('Kapat',lambda *_:self.close_request()))
        self.show_all()
        self.mode(False)
        for w in (self.safe,self.route):w.set_no_show_all(True);w.hide()
        self.safe.set_active(False)
        GLib.timeout_add(250,self.timer)

    def mode(self,apple,windows=False):
        if self.p:return
        self.apple=apple
        self.route.set_visible(apple)
        self.device='iPhone' if apple else ('Windows' if windows else 'Android')
        self.route.remove_all()
        for label in options(apple):self.route.append_text(label)
        self.route.set_active(0)
        self.code.set_text('')
        self.controls(False)

    def explain(self,*unused):
        if self.route.get_active()<0:return
        alt=self.route.get_active()==1
        self.engine=handler(self.device,alt,self.safe.get_active())
        tag,steps,note=help_text(self.device,alt)
        self.help.set_text(self.device+'   •   '+tag+'\n'+'\n'.join(steps).replace('tahtadaki QR kodu tarayın veya ',''))
        self.state.set_text(note)
        self.go.set_label('Geçici ağı ve alıcıyı başlat' if self.engine=='classroom' else 'Yansıtmayı başlat')
        self.go.show()
    def controls(self,busy):
        for w in (self.an,self.ios,self.win,self.info,self.safe,self.route):w.set_sensitive(not busy)
        self.go.set_visible(not busy)
        self.yes.hide()
        self.end.set_visible(busy)
        self.end.set_label('Oturumu kapat')

    def check(self,*args):
        self.state.set_text('Kontrol ediliyor…')
        self.controls(True)
        self.end.hide()
        worker(lambda:GLib.idle_add(self.checked,report()))

    def checked(self,text):
        self.controls(False)
        self.state.set_text(text)
        self.help.set_text('Ön kontrol • Sonucu seçip kopyalayabilirsiniz. Cihaz türünü seçerek geri dönün.')
        self.go.hide()

    def start(self,*args):
        if self.p:return
        if self.engine=='miracle':
            dialog=Gtk.MessageDialog(transient_for=self,modal=True,message_type=Gtk.MessageType.QUESTION,buttons=Gtk.ButtonsType.OK_CANCEL,text='Yansıtma başlatılsın mı?')
            dialog.format_secondary_text('Gerekirse kablosuz ağ geçici olarak kesilir. Kablolu bağlantı korunur. Oturum sonunda kablosuz ağ geri yüklenir.')
            answer=dialog.run();dialog.destroy()
            if answer!=Gtk.ResponseType.OK:return
        safe=self.safe.get_active()
        if self.apple:
            ok,msg=ux()
            if not ok:
                self.state.set_text(msg)
                return
        if self.engine=='lan':
            name='Ekran-Yansitma-'+four()
            pin=four()
            cmd=[receiver_tool('uxplay')]+ios_args(name,pin,safe)
        else:cmd=['/usr/bin/python3']+worker_args(self.engine,safe)
        try:
            self.p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,bufsize=0)
        except OSError:
            self.state.set_text('Alıcı açılamadı. Tahtayı kontrol edin.')
            return
        self.deadline=time.monotonic()+3600
        self.stopping=False
        self.error=False
        self.controls(True)
        self.state.set_text('Alıcı başlatılıyor. Oturum süresi en fazla 60 dakika.')
        if self.engine=='lan':self.show_code(name+'     PIN   '+pin)
        worker(self.pump,self.p,self.engine=='lan')

    def pump(self,p,apple):
        for line in p.stdout:
            if apple:continue
            try:
                k,v=json.loads(line.decode('utf8'))
                GLib.idle_add(self.message,p,k,v)
            except ValueError:continue
        GLib.idle_add(self.done,p,p.wait())

    def show_code(self,v):
        self.code.set_markup('<span size="x-large" weight="bold">'+GLib.markup_escape_text(v)+'</span>')

    def message(self,p,k,v):
        if self.p is not p or self.stopping:return
        if k=='WIFI':
            self.show_code(v[0]+'\nWi-Fi parolası   '+v[1]+'\nAirPlay PIN   '+v[2])
            self.state.set_text('iPhone’u bu ağa bağlayın. İnternet uyarısı çıkabilir.')
        elif k=='MIRACLE':
            self.show_code(v);self.state.set_text('Yansıt açık. Cihazdan tahtayı seçin.')
        elif k=='NAME':
            self.show_code(v)
            self.state.set_text('Cihazdan bu adı seçin. İstek süresi 90 saniye.')
        elif k=='ASK':
            self.show_code(v)
            self.state.set_text('Cihaz size mi ait? Onay için 18 saniye var.')
            self.yes.show()
            self.end.set_label('Reddet')
        else:
            if k=='ERROR':self.error=True
            self.state.set_text(v)

    def allow(self,*args):
        if self.p and not self.apple and self.yes.get_visible():
            self.yes.hide()
            self.end.set_label('Oturumu kapat')
            self.code.set_text('')
            try:self.p.stdin.write(b'OK\n')
            except OSError:self.stop()

    def timer(self):
        if self.p and time.monotonic()>self.deadline:self.stop()
        return True

    def stop(self,*args):
        if self.p and not self.stopping:
            self.stopping=True
            self.yes.hide()
            self.p.stdin.close()
            self.p.terminate()
            GLib.timeout_add(5500,self.force,self.p)

    def force(self,p):
        if self.p is p and p.poll() is None:p.kill()
        return False

    def done(self,p,rc):
        if self.p is not p:return
        p.stdout.close()
        p.stdin.close()
        self.p=None
        self.controls(False)
        self.code.set_text('')
        if not self.error:self.state.set_text('Alıcı beklenmedik şekilde kapandı. Ön kontrolü çalıştırın.' if rc and not self.stopping else 'Oturum kapandı.')
        if self.closing:self.destroy()

    def close_request(self,*args):
        if self.p:
            self.closing=True
            self.stop()
        else:self.destroy()
        return True

if __name__=='__main__':
    if not Gtk.init_check()[0]:sys.exit('GTK görüntü oturumu bulunamadı.')
    GLib.set_prgname('tahta-yansit')
    GLib.set_application_name('Yansıt')
    win=Lite()
    win.maximize()
    signal.signal(signal.SIGTERM,lambda *_:win.close_request())
    Gtk.main()
