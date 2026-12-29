"""External receivers. No global network restarts, no root commands."""
import os,sys,time,signal,pty,select,shutil,subprocess,re,random
import android as nm
from android import say,Problem,V,Gio,GLib
from compat import four,ios_args
from check import receiver_tool,ux,BIN

def local_profile(ssid,key):
    # Only link-local addresses. Do not turn the board into a router.
    return {'connection':{'type':V('s','802-11-wireless'),'id':V('s',ssid),'autoconnect':V('b',False)},
        '802-11-wireless':{'ssid':V('ay',ssid.encode('ascii')),'mode':V('s','ap'),'band':V('s','bg')},
        '802-11-wireless-security':{'key-mgmt':V('s','wpa-psk'),'proto':V('as',['rsn']),
                                    'psk':V('s',key),'pairwise':V('as',['ccmp']),'group':V('as',['ccmp'])},
        'ipv4':{'method':V('s','link-local'),'never-default':V('b',True),'may-fail':V('b',False)},
        'ipv6':{'method':V('s','link-local'),'never-default':V('b',True)}}

def free_radio():
    for d in nm.call(nm.ROOT,nm.NM,'GetDevices')[0]:
        if nm.get(d,nm.D,'DeviceType')!=2 or nm.get(d,nm.D,'State')!=30: continue
        caps=nm.get(d,nm.D+'.Wireless','WirelessCapabilities')
        if (caps & 0x60)==0x60 and nm.get(d,nm.D,'ActiveConnection')=='/':return d
    raise Problem('Boş ve erişim noktası destekli Wi-Fi kartı bulunamadı. Mevcut bağlantı korunuyor. Yerel ağ seçeneğini deneyin.')

def activate_ap(name,key):
    dev=free_radio()
    opts={'persist':V('s','volatile'),'bind-activation':V('s','dbus-client')}
    args=V('(a{sa{sv}}ooa{sv})',(local_profile(name,key),dev,'/',opts))
    return nm.call(nm.ROOT,nm.NM,'AddAndActivateConnection2',args,20000)[1]

def shutdown(child,group=False):
    if not child:return
    def send(sig):
        try:
            if group:os.killpg(child.pid,sig)
            elif child.poll() is None:child.send_signal(sig)
        except ProcessLookupError:pass
    send(signal.SIGTERM)
    try:child.wait(timeout=1.6)
    except subprocess.TimeoutExpired:
        send(signal.SIGKILL)
        child.wait(timeout=1)

def classroom():
    ok,msg=ux()
    if not ok:raise Problem(msg)
    name='Ekran-Yansitma-'+four()
    key=''.join(random.SystemRandom().choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(12))
    pin=four()
    child=active=None
    nm.bus=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
    try:
        say('Geçici Wi-Fi ağı hazırlanıyor. Tahtanın mevcut ağ bağlantısı kesilmeyecek.')
        active=activate_ap(name,key)
        for _ in range(100):
            nm.check()
            state=nm.get(active,nm.A,'State')
            if state==2: break
            if state>2:raise Problem('Tahtanın geçici ağı açılamadı. Kartın AP desteğini kontrol edin.')
            time.sleep(.3)
        else:raise Problem('Geçici ağ zamanında açılamadı.')
        nm.check()
        child=subprocess.Popen([receiver_tool('uxplay')]+ios_args(name,pin,'--safe' in sys.argv),
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        time.sleep(.45)
        if child.poll() is not None:raise Problem('UxPlay kapandı. Avahi ve GStreamer bileşenlerini kontrol edin.')
        say([name,key,pin],'WIFI')
        while not nm.cancelled():
            if child.poll() is not None:raise Problem('AirPlay alıcısı kapandı.')
            if nm.get(active,nm.A,'State')!=2:raise Problem('Tahtanın Wi-Fi oturumu sona erdi.')
            time.sleep(.35)
    finally:
        try:shutdown(child,True)
        finally:
            if active:
                try:nm.call(nm.ROOT,nm.NM,'DeactivateConnection',V('(o)',(active,)),1800)
                except GLib.Error:pass

def parse_links(t):
    # Use only a managed interface row, never a peer row or a command from the terminal.
    t=re.sub(r'\x1b\[[0-9;?]*[A-Za-z]','',t)
    results={}
    in_table=False
    for line in t.splitlines():
        clean=' '.join(line.split())
        if 'LINK INTERFACE' in clean and 'MANAGED' in clean:in_table=True;continue
        if 'LINK PEER-ID' in clean:in_table=False
        if not in_table:continue
        m=re.fullmatch(r'([1-9][0-9]{0,6}) ([A-Za-z0-9_.:-]+) (?:(.{1,64}) )?yes',clean)
        if m:
            name=m.group(3) or ''
            results[m.group(1)]=(m.group(2),name if name!='<unknown>' else '')
    return results

def miracle():
    tool=receiver_tool('miracle-sinkctl')
    if not tool:raise Problem('Yansıt kurulu değil. BT sorumlusuna başvurun.')
    master,slave=pty.openpty()
    control=None
    env=dict(os.environ,LC_ALL='C',TERM='dumb')
    child=None
    def send(cmd):os.write(master,(cmd+'\n').encode('ascii'))
    def read(timeout):
        if select.select([master],[],[],timeout)[0]:
            try:b=os.read(master,4096)
            except OSError:b=b''
            if not b:raise Problem('Yansıt kapandı. Hizmet durumunu ve kullanıcı izinlerini kontrol edin.')
            return b.decode('utf8','replace')
        return ''
    try:
        if BIN.is_dir():
            say('Wi-Fi kartı hazırlanıyor. Gerekirse kablosuz bağlantı geçici olarak kesilecek.')
            control=nm.connect_radio(b'M')
            with control.makefile('rb') as stream:
                line=stream.readline(200).decode('ascii','replace').strip()
            if not re.fullmatch(r'BUS unix:path=/run/ekran-yansitma-[A-Za-z0-9_.@-]+/bus',line):
                raise Problem({'BUSY':'Önce diğer yansıtma oturumunu kapatın.',
                    'DENIED':'Alıcıyı tahtanın etkin yerel oturumundan açın.',
                    'NO_FREE_WIFI':'Kullanılabilir Wi-Fi kartı bulunamadı. Wi-Fi açık olmalı.'
                    }.get(line,'Yansıt başlatılamadı.'))
            env.update(DBUS_SYSTEM_BUS_ADDRESS=line[4:],PATH=str(BIN)+os.pathsep+env.get('PATH','/usr/bin:/bin'))
        nm.check()
        child=subprocess.Popen([tool,'--audio','1'],stdin=slave,stdout=slave,stderr=slave,
            start_new_session=True,env=env,close_fds=True)
        os.close(slave);slave=None
        say('Yansıt tarafından yönetilen kart aranıyor…')
        start=time.monotonic();next_list=.35;buf='';links={}
        while time.monotonic()-start<12:
            nm.check()
            if time.monotonic()-start>next_list:
                send('list');next_list+=1.25
            buf=(buf+read(.15))[-16384:]
            if 'LINK PEER-ID' in ' '.join(buf.split()):
                links=parse_links(buf)
                if links:break
                buf=''
        if len(links)>1:raise Problem('Birden fazla kart bulundu. BT sorumlusu Yansıt için tek kart seçmeli.')
        if not links:raise Problem('Yansıt kartı hazır hâle gelmedi.')
        link,(iface,name)=next(iter(links.items()))
        nm.check()
        send('run '+link)
        buf='';since=time.monotonic();ready=False;paired=False
        while not nm.cancelled():
            if control and select.select([control],[],[],0)[0]:raise Problem('Kablosuz oturum kapandı.')
            data=read(.2)
            buf=re.sub(r'\x1b\[[0-9;?]*[A-Za-z]','',(buf+data)[-8192:])
            if not ready and re.search(r'now running on link\s+'+link+r'\b',buf,re.I):
                ready=True;since=time.monotonic()
                say(name or 'Yansıt • '+iface,'MIRACLE')
            if not ready and time.monotonic()-since>8:raise Problem('Yansıt başlatma onayı alınamadı.')
            if ready and not paired:
                if '[CONNECT]' in buf:
                    paired=True;say('Yansıt bağlantı bildirdi. Ders sonunda oturumu kapatın.')
                elif time.monotonic()-since>120:raise Problem('Bağlantı algılanmadı. Alıcı kapandı.')
            if paired and ('[DISCONNECT]' in buf or '[DISCON]' in buf):return
    finally:
        if child:
            try:
                if child.poll() is None:
                    send('quit')
                    child.wait(timeout=.6)
            except (OSError,subprocess.TimeoutExpired):pass
            shutdown(child,True)
        if control:control.close()
        os.close(master)
        if slave is not None:os.close(slave)

if __name__=='__main__':
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,nm.stop)
    try:
        if sys.argv[1:2]==['miracle']:miracle()
        elif sys.argv[1:2]==['classroom']:classroom()
        else:raise Problem('Bilinmeyen alıcı seçeneği.')
    except Problem as e:say(str(e),'ERROR')
    except GLib.Error:say('Geçici ağ açılamadı. NetworkManager, kart desteği ve okul izinlerini kontrol edin.','ERROR')
    except (OSError,subprocess.SubprocessError):say('Alıcı başlatılamadı. Bileşenleri ve erişim izinlerini kontrol edin.','ERROR')
