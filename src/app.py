#!/usr/bin/python3
import json,os,sys,signal,shutil
from compat import ios_args,worker_args,four,handler,options,help_text,wifi_code
from check import receiver_tool,small
from pathlib import Path
from PyQt5.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
                             QFrame,QComboBox,QStackedWidget,QPlainTextEdit,QScrollArea,QFileDialog,QMessageBox)
from PyQt5.QtCore import Qt,QTimer,QProcess,QThread,pyqtSignal
from PyQt5.QtGui import QIcon,QPixmap,QPainter,QColor
from check import report,ux

BASE=Path(__file__).resolve().parent
STYLE="""
QWidget { font-family:"Noto Sans","DejaVu Sans"; color:#163247; font-size:17px; background:transparent }
QWidget#main {background:#eff4f6}
QFrame#panel { background:white; border:1px solid #dce6ea; border-radius:24px }
QFrame#intro {background:#101e48; border-radius:24px}
QLabel#brand {font-size:25px;font-weight:700}
QLabel#h {font-size:30px;font-weight:700}
QLabel#white {font-size:31px;font-weight:700;color:white}
QLabel#sub {color:#516779}
QLabel#pale {color:#d1e3ec;font-size:17px}
QLabel#tag {color:#85efcd;font-size:15px;font-weight:bold}
QLabel#badge {color:#086a5c;background:#e3f5ee;padding:10px 16px;border-radius:12px;font-weight:bold}
QLabel#status {color:#244458;background:#edf4f8;border-radius:14px;padding:16px}
QLabel#err {color:#923a16;background:#fff0df;border-radius:14px;padding:16px}
QLabel#code {color:#096658;font-size:29px;font-weight:bold}
QPushButton {border:1px solid #cbdae1;background:#fff;font-weight:bold;font-size:17px;border-radius:14px;padding:10px 20px;min-height:32px}
QPushButton:hover {background:#e3f1f6}
QPushButton:pressed {background:#cee5ea}
QPushButton:disabled {color:#73889a;background:#edf2f4}
QPushButton#primary {background:#1949cf;color:white;font-size:19px;padding:14px;border:none}
QPushButton#primary:hover {background:#12399a}
QPushButton#primary:pressed {background:#09247a}
QPushButton#dark {text-align:left;color:#fff;background:#203563;border:1px solid #496880;min-height:42px;font-size:20px}
QPushButton#dark:checked {background:#64efce;border-color:#64efce;color:#0b3e38}
QPushButton#dark:disabled {color:#94aabd}
QPushButton#switch {background:#254258; color:#e4edf4; border:1px solid #557087; padding:5px; font-size:15px;}
QPushButton#switch:checked {background:#e5f4ff;color:#101e48}
QPushButton#end {color:#a0342f;background:#fff1ee;border:1px solid #efbdb3}
QComboBox {background:#f5f8ff;color:#163467;font-weight:bold;border:1px solid #bdcee5;border-radius:10px;padding:9px 14px;min-height:26px;}
QComboBox::drop-down {border:none;width:24px} QComboBox QAbstractItemView {background:white;color:#142546;selection-background-color:#204ed2;selection-color:white}
QComboBox QAbstractItemView::item {min-height:44px}
QPlainTextEdit {background:#f4f7fa;border:0;padding:12px;border-radius:12px;}
"""
def lab(text,style='',wrap=True):
    w=QLabel(text); w.setTextFormat(Qt.PlainText); w.setObjectName(style); w.setWordWrap(wrap); return w
def btn(text,func,style=''):
    b=QPushButton(text); b.setCursor(Qt.PointingHandCursor); b.setObjectName(style); b.clicked.connect(func); return b
def box(style,m=30):
    f=QFrame();f.setObjectName(style); l=QVBoxLayout(f); l.setContentsMargins(m,m,m,m);l.setSpacing(16);return f,l
class Checks(QThread):
    result=pyqtSignal(str)
    def run(self): self.result.emit(report())

class App(QWidget):
    def __init__(self):
        super().__init__(); self.setObjectName('main'); self.setWindowTitle('Yansıt')
        self.setWindowIcon(QIcon(str(BASE/'logo.png'))); self.setStyleSheet(STYLE)
        self.proc=None;self.failed=False;self.worker=None;self.pin=''
        self.expire=QTimer(self); self.expire.setSingleShot(True);self.expire.timeout.connect(self.stop)
        self.asktime=QTimer(self);self.asktime.setSingleShot(True);self.asktime.timeout.connect(self.stop)
        root=QVBoxLayout(self); root.setContentsMargins(24,14,24,16)
        top=QHBoxLayout(); icon=QLabel();icon.setPixmap(self.windowIcon().pixmap(48,48));top.addWidget(icon)
        top.addSpacing(6);top.addWidget(lab('Yansıt','brand',False)); top.addStretch()
        self.info=btn('Tahtayı kontrol et',self.diag);top.addWidget(self.info)
        top.addWidget(btn('Kapat',self.close));root.addLayout(top);root.addSpacing(10)
        area=self.area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.NoFrame)
        content=QWidget(); row=QHBoxLayout(content);row.setContentsMargins(0,0,0,0);row.setSpacing(18)
        row.addStretch()
        side,s=box('intro',26);side.setFixedWidth(276)
        s.addWidget(lab('KABLOSUZ YANSITMA','tag'));s.addWidget(lab('Cihaz seçin','white'))
        s.addSpacing(2)
        self.an=btn('Android',lambda:self.mode(False),'dark'); self.ios=btn('iPhone',lambda:self.mode(True),'dark')
        self.win=btn('Windows',lambda:self.mode(False,True),'dark')
        for b in (self.an,self.ios,self.win): b.setCheckable(True);s.addWidget(b)
        self.safe=btn('',self.set_safe,'switch')
        self.safe.setCheckable(True)
        self.safe.setChecked(small() or '--safe' in sys.argv)
        self.set_safe()
        self.safe.setToolTip('Eski grafik sürücülerinde siyah ekran veya takılma olursa deneyin.')
        s.addWidget(self.safe)
        s.addStretch();s.addWidget(lab('Derse başlamadan önce','tag'))
        s.addWidget(lab('Bildirimleri ve kişisel bilgileri gizleyin.','pale'))
        row.addWidget(side)
        self.stack=QStackedWidget();self.stack.setMinimumWidth(410);self.stack.setMaximumWidth(780)
        card,c=box('panel'); self.stack.addWidget(card); row.addWidget(self.stack,2);row.addStretch()
        area.setWidget(content);root.addWidget(area)
        self.tag=lab('','badge',False)
        self.route=QComboBox()
        self.route.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.route.setMinimumWidth(216)
        self.route.setAccessibleName('Bağlantı yöntemi')
        self.route.currentIndexChanged.connect(self.explain)
        header=QHBoxLayout()
        header.addWidget(self.tag);header.addStretch();header.addWidget(self.route)
        c.addLayout(header)
        self.title=lab('','h'); c.addWidget(self.title)
        self.steps=[lab('') for _ in range(3)]
        for w in self.steps:c.addWidget(w)
        c.addStretch();self.code=lab('','code')
        self.qr=QLabel()
        codebar=QHBoxLayout();codebar.addWidget(self.qr);codebar.addWidget(self.code,1);c.addLayout(codebar)
        self.state=lab('','status');c.addWidget(self.state)
        self.startbtn=btn('Alıcıyı başlat',self.start,'primary'); c.addWidget(self.startbtn)
        self.approve=btn('Bu cihaza izin ver',self.allow,'primary'); c.addWidget(self.approve)
        self.endbtn=btn('Oturumu kapat',self.stop,'end'); c.addWidget(self.endbtn)
        panel,d=box('panel',24); self.stack.addWidget(panel)
        d.addWidget(lab('Tahta ön kontrolü','h')); self.results=QPlainTextEdit();self.results.setReadOnly(True);self.results.setMinimumHeight(340)
        d.addWidget(self.results);buttons=QHBoxLayout()
        self.save=btn('Raporu kaydet',self.export,'primary');buttons.addWidget(self.save)
        buttons.addWidget(btn('Geri dön',lambda:self.mode(self.apple,self.device=="Windows")));d.addLayout(buttons)
        root.addWidget(lab('Ders sonunda oturumu kapatın.','sub'))
        credit=lab('Geliştirici: Mahsum Akdemir\nmahsum.akd@gmail.com','sub',False)
        credit.setAlignment(Qt.AlignRight)
        credit.setStyleSheet('font-size: 12px;')
        root.addWidget(credit)
        self.mode(False);self.safe.hide();self.route.hide();self.safe.setChecked(False);self.resize(1100,730)
        if QApplication.desktop().availableGeometry().height()<750 or QApplication.desktop().availableGeometry().width()<1024:
            self.setStyleSheet(STYLE+' QLabel#white {font-size:24px} QLabel#h {font-size:23px} QLabel#code{font-size:23px} QWidget{font-size:15px} QLabel#pale{font-size:15px} QPushButton {min-height:26px;padding:8px 12px} QPushButton#dark{min-height:33px;padding:7px 12px} QPushButton#primary{padding:10px} QLabel#status{padding:10px} QLabel#badge{font-size:13px;padding:6px} QComboBox{font-size:14px;padding:6px} QLabel#tag{font-size:13px}')
            side.setFixedWidth(238)
            for layout in (c,s,d): layout.setContentsMargins(14,14,14,14);layout.setSpacing(8)
            root.setContentsMargins(10,8,10,8)
            row.setSpacing(10)

    def set_safe(self):
        self.safe.setText('Uyumluluk  •  '+('Açık' if self.safe.isChecked() else 'Kapalı'))

    def status(self,text,err=False):
        self.state.setText(text);self.state.setObjectName('err' if err else 'status')
        self.state.style().unpolish(self.state);self.state.style().polish(self.state)
    def mode(self,apple,windows=False):
        if self.proc:return
        self.device='iPhone' if apple else ('Windows' if windows else 'Android')
        self.apple=apple
        self.route.setVisible(apple)
        for button in (self.an,self.ios,self.win):button.setChecked(button.text()==self.device)
        self.stack.setCurrentIndex(0)
        self.route.blockSignals(True)
        self.route.clear();self.route.addItems([t+'  ▾' for t in options(apple)])
        self.route.blockSignals(False)
        self.explain()
        self.idle()
    def explain(self,*args):
        if self.proc:return
        self.engine=handler(self.device,self.route.currentIndex()==1,self.safe.isChecked())
        tag,steps,note=help_text(self.device,self.route.currentIndex()==1)
        self.tag.setText(tag)
        self.title.setText(self.device+' ekranını yansıtın')
        for i,(w,t) in enumerate(zip(self.steps,steps),1):w.setText(str(i)+'.  '+t)
        self.startbtn.setText({'classroom':'Geçici ağı ve alıcıyı başlat','miracle':'Yansıtmayı başlat'}.get(self.engine,'Alıcıyı başlat'))
        self.status(note)
    def show_wifi(self,values):
        ssid,key,pin=values
        self.code.setStyleSheet('font-size:19px;')
        self.code.setText(ssid+'\nWi-Fi parolası   '+key+'\nAirPlay PIN   '+pin)
        self.code.show()
        matrix=wifi_code(ssid,key)
        if matrix:
            size=len(matrix)+8;scale=4
            qr=QPixmap(size*scale,size*scale);qr.fill(Qt.white)
            paint=QPainter(qr)
            for y,row in enumerate(matrix):
                for x,v in enumerate(row):
                    if v:paint.fillRect((x+4)*scale,(y+4)*scale,scale,scale,QColor('#000000'))
            paint.end();self.qr.setPixmap(qr);self.qr.show()
        self.status('iPhone’u bu ağa bağlayın. İnternet uyarısı çıkabilir. Adres atanması biraz sürebilir.')
        QTimer.singleShot(30,lambda:self.area.ensureWidgetVisible(self.endbtn))
    def idle(self):
        self.expire.stop();self.asktime.stop()
        self.qr.hide();self.qr.clear()
        self.code.hide();self.code.setStyleSheet(''); self.code.clear(); self.pin=''
        self.endbtn.hide(); self.approve.hide(); self.startbtn.show()
        for b in (self.an,self.ios,self.win,self.info,self.safe,self.route):b.setEnabled(True)
    def diag(self):
        if self.worker and self.worker.isRunning(): return
        self.stack.setCurrentIndex(1);self.results.setPlainText('Tahta kontrol ediliyor…');self.save.setEnabled(False)
        self.worker=Checks(self);self.worker.result.connect(self.ready); self.worker.start()
    def ready(self,s):
        self.results.setPlainText(s);self.save.setEnabled(True)
    def export(self):
        name,_=QFileDialog.getSaveFileName(self,'Raporu kaydet',str(Path.home()/'Ekran-Yansitma-Kontrol.txt'),'Metin (*.txt)')
        if name:
            try: Path(name).write_text(self.results.toPlainText()+'\n',encoding='utf8')
            except OSError: self.results.appendPlainText('Dosya yazılamadı. Başka bir konum deneyin.')
    def start(self):
        if self.proc:return
        if self.engine=='miracle' and QMessageBox.question(self,'Yansıt','Gerekirse kablosuz ağ geçici olarak kesilir. Kablolu bağlantı korunur. Devam edilsin mi?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        if self.apple:
            ok,msg=ux()
            if not ok: self.status(msg+'. Okulun teknik sorumlusuna başvurun.',True);return
        if self.engine=='lan':
            self.pin=four()
            self.name='Ekran-Yansitma-'+four()
            cmd=receiver_tool('uxplay');args=ios_args(self.name,self.pin,self.safe.isChecked())
        else:
            cmd='/usr/bin/python3';args=worker_args(self.engine,self.safe.isChecked())
        self.failed=False;self.stopping=False
        self.startbtn.hide();self.endbtn.show();self.endbtn.setText('Oturumu kapat')
        for b in (self.an,self.ios,self.win,self.info,self.safe,self.route):b.setEnabled(False)
        self.status('Alıcı başlatılıyor…')
        p=self.proc=QProcess(self); p.setProcessChannelMode(QProcess.SeparateChannels)
        p.readyReadStandardOutput.connect(self.read);p.readyReadStandardError.connect(lambda:p.readAllStandardError())
        p.finished.connect(self.finished);(p.errorOccurred if hasattr(p,"errorOccurred") else p.error).connect(self.failed_start);p.started.connect(self.began)
        p.start(cmd,args)
    def began(self):
        self.expire.start(60*60*1000)
        if self.engine=='lan':
            self.code.setText(self.name+'     PIN   '+self.pin);self.code.show()
            self.status('AirPlay işlemi çalışıyor. Listede görünmüyorsa Avahi hizmetini ve ağ izinlerini kontrol edin. Oturum 60 dakikada kapanır.')
    def read(self):
        p=self.proc
        if not p:return
        if self.stopping:p.readAllStandardOutput();return
        if self.engine=='lan':p.readAllStandardOutput();return
        while p.canReadLine():
            try: k,v=json.loads(bytes(p.readLine()).decode('utf8'))
            except ValueError:continue
            if k=='ERROR': self.failed=True;self.status(v,True);self.code.hide();self.qr.hide()
            elif k=='WIFI':self.show_wifi(v)
            elif k=='MIRACLE':
                self.code.setText(v);self.code.show()
                self.status('Yansıt açık. Cihazdan tahta adını seçin. Bağlantı bekleme süresi 2 dakika.')
            elif k=='NAME':
                self.code.setText(v);self.code.show();self.status('Cihazınızdan bu adı seçin. İstek için 90 saniye var.')
            elif k=='ASK':
                self.code.setText(v);self.code.show();self.status('Bu sizin cihazınız mı? Onay süresi 18 saniye.')
                self.approve.show();self.endbtn.setText('Reddet');self.asktime.start(18000)
                QTimer.singleShot(30,lambda:self.area.ensureWidgetVisible(self.endbtn))
            else:self.status(v)
    def allow(self):
        if self.proc and self.engine=='native' and self.approve.isVisible():
            self.asktime.stop();self.approve.hide();self.endbtn.setText('Oturumu kapat')
            self.code.hide();self.proc.write(b'OK\n')
    def stop(self):
        p=self.proc
        if p:
            self.stopping=True;self.approve.hide();self.qr.hide();self.code.hide();self.status('Oturum kapatılıyor…')
            p.closeWriteChannel();p.terminate()
            QTimer.singleShot(5500,lambda:self.force(p))
    def force(self,p):
        if self.proc is p and p.state()!=QProcess.NotRunning:p.kill()
    def failed_start(self,err):
        if err==QProcess.FailedToStart:self.finished(1)
    def finished(self,rc,*args):
        if not self.proc:return
        self.read()
        if not self.failed or self.stopping:
            if rc and not self.stopping:self.status('Alıcı kapandı. Tahtayı kontrol et bölümünden kurulum durumuna bakın.',True)
            else:self.status('Oturum kapandı. Tekrar bağlanmak için alıcıyı başlatın.')
        self.proc.deleteLater();self.proc=None;self.idle()
    def closeEvent(self,event):
        self.stop()
        if self.proc and not self.proc.waitForFinished(5500) and self.proc:
            self.proc.kill();self.proc.waitForFinished(1000)
        if self.worker and self.worker.isRunning():self.worker.wait()
        event.accept()
if __name__=='__main__':
    app=QApplication(sys.argv);app.setApplicationName('tahta-yansit');app.setDesktopFileName('tahta-yansit');win=App();win.showMaximized()
    signal.signal(signal.SIGTERM,lambda *args:win.close())
    t=QTimer();t.timeout.connect(lambda:None);t.start(500)
    sys.exit(app.exec_())
