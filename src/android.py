import socket,re,json,shutil,select,subprocess,sys,time,signal,ipaddress
from pathlib import Path
from gi.repository import Gio,GLib
from wfd import Problem,receiver
from check import version,CONTROL,BIN
V=GLib.Variant
NM='org.freedesktop.NetworkManager'
ROOT='/org/freedesktop/NetworkManager'
D=NM+'.Device'
A=NM+'.Connection.Active'
P=D+'.WifiP2P'
PEER=NM+'.WifiP2PPeer'
IE=bytes.fromhex('00000600111c440032')
STOP=False

def call(path,iface,method,args=None,timeout=3500):
    return bus.call_sync(NM,path,iface,method,args,None,Gio.DBusCallFlags.NONE,timeout,None).unpack()
def get(path,iface,key):
    return call(path,'org.freedesktop.DBus.Properties','Get',V('(ss)',(iface,key)))[0]
def say(text,kind='INFO'):
    print(json.dumps([kind,text]),flush=True)
def stop(*args):
    global STOP
    STOP=True
def cancelled():
    return STOP or bool(select.select([0],[],[],0)[0] and sys.stdin.buffer.peek(1)==b'')
def check():
    if cancelled(): raise SystemExit
def devices():
    return [d for d in call(ROOT,NM,'GetDevices')[0] if get(d,D,'DeviceType')==30 and get(d,D,'State')==30]

def connect_radio(op):
    sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    try:
        sock.settimeout(20)
        sock.connect(CONTROL)
        sock.sendall(op)
        return sock
    except OSError:
        sock.close()
        raise Problem('Kablosuz oturum hizmetine erişilemedi. Paket kurulumu ve okulun oturum izinleri kontrol edilmeli.')

def discover():
    helper=Path(__file__).resolve().with_name('advertise')
    p=sock=None
    if BIN.is_dir():
        sock=connect_radio(b'A')
        stream=sock.makefile('rb',buffering=0)
    else:
        p=subprocess.Popen(['/usr/bin/python3','-I',str(helper)],stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
        stream=p.stdout
    answer=None
    try:
        until=time.monotonic()+120
        while time.monotonic()<until:
            check()
            if not select.select([stream],[],[],.2)[0]: continue
            s=stream.readline(100).decode().strip()
            if not s:break
            if s.startswith('NAME '):say(s[5:],'NAME')
            else:answer=s
    finally:
        stream.close()
        if sock:sock.close()
        if p:
            p.stdin.close()
            try:p.wait(timeout=4)
            except subprocess.TimeoutExpired:p.terminate()
    check()
    if answer and re.fullmatch(r'PEER [0-9a-f]{12}',answer): return answer[5:]
    raise Problem({'TIMEOUT':'90 saniye içinde istek gelmedi. Cihazda Miracast desteğini kontrol edin.',
        'RESTORE':'Duyuru ayarı geri yüklenemedi. Tahtanın ağ yöneticisine bildirin.',
        'BUSY':'Başka bir kablosuz ekran oturumu açık. Önce onu kapatın.',
        'UNAVAILABLE':'wpa_supplicant Wi-Fi Display duyurusunu başlatamadı. Kartı ve sürücüyü kontrol edin.'
    }.get(answer,'Wi-Fi Direct duyurusu başlatılamadı. Yetki verilmemiş olabilir.'))

def find_phone(devs,mac):
    for _ in range(12):
        check()
        for dev in devs:
            for obj in get(dev,P,'Peers'):
                try:
                    hw=get(obj,PEER,'HwAddress')
                    if hw.replace(':','').lower()!=mac: continue
                    name=get(obj,PEER,'Name')
                    ies=bytes(get(obj,PEER,'WfdIEs'))
                    port=7236
                    if ies[:3]==bytes.fromhex('000006') and len(ies)>=9:
                        port=int.from_bytes(ies[5:7],'big') or port
                    label=''.join(c for c in name if c.isalnum() or c in ' -_.')[:32] or "Miracast"
                    return dev,obj,hw,label,port
                except GLib.Error: continue
        time.sleep(.2)
    raise Problem('Cihaz NetworkManager listesinde görünmedi. Cihazda yeniden arama yapın.')

def neighbours(data):
    result=[]
    for row in data.decode('ascii','replace').splitlines():
        cols=row.split()
        if ('lladdr' in cols and not {'FAILED','INCOMPLETE','NOARP'}.intersection(cols)
                and re.fullmatch(r'[0-9.]+',cols[0])):
            result.append(cols[0])
    return result

def optional(path,iface,key,default=None):
    try:return get(path,iface,key)
    except GLib.Error:return default

def group_addresses(values):
    # wpa_supplicant transmits these four-byte addresses in network byte order.
    try:
        if values.get('role')!='client':return None
        local,mask,owner=[socket.inet_ntoa(bytes(values[k])) for k in ('IpAddr','IpAddrMask','IpAddrGo')]
        return local,ipaddress.IPv4Network('0.0.0.0/'+mask).prefixlen,owner
    except (OSError,TypeError,KeyError,ValueError):return None

class LinkWatch:
    def __init__(self,device):
        self.groups=set()
        self.reason=0
        self.stage=0
        self.tokens=[]
        self.device=device

    def event(self,conn,sender,path,iface,event,params,*rest):
        if event=='GroupStarted':
            item=group_addresses(params.unpack()[0])
            if item and len(self.groups)<8:self.groups.add(item)
        else:
            state,old,reason=params.unpack()
            if 40<=state<=100:self.stage=max(state,self.stage)
            if state in (120,110,30) and reason and not self.reason:self.reason=reason

    def __enter__(self):
        try:
            for sender,iface,event,path in (
                    (NM,D,'StateChanged',self.device),
                    ('fi.w1.wpa_supplicant1','fi.w1.wpa_supplicant1.Interface.P2PDevice','GroupStarted',None)):
                self.tokens.append(bus.signal_subscribe(sender,iface,event,path,None,Gio.DBusSignalFlags.NONE,self.event))
        except GLib.Error:pass
        return self

    def pump(self):
        context=GLib.MainContext.default()
        for _ in range(48):
            if not context.iteration(False):break

    def __exit__(self,*args):
        for token in self.tokens:bus.signal_unsubscribe(token)

def dhcp_sources(active):
    path=optional(active,A,'Dhcp4Config')
    if not path or path=='/':return []
    opts=optional(path,NM+'.DHCP4Config','Options',{}) or {}
    out=[]
    for field in ('routers','dhcp_server_identifier'):
        v=opts.get(field)
        if isinstance(v,str):out.extend(v.split())
    return out

def valid_peers(local,prefix,items):
    # Never substitute a board LAN address or search other networks.
    subnet=ipaddress.IPv4Network(local+'/'+str(prefix),strict=False)
    def usable(ip):
        return (ip in subnet and ip.is_private and not ip.is_loopback and not ip.is_link_local
                and not ip.is_reserved and not ip.is_multicast
                and ip not in (subnet.network_address,subnet.broadcast_address))
    if not usable(ipaddress.IPv4Address(local)):return set()
    result=set()
    for item in items:
        try:ip=ipaddress.IPv4Address(item)
        except (ValueError,TypeError):continue
        if str(ip)!=local and usable(ip):result.add(str(ip))
    return result

def resolve_peer(active,cfg,iface,local,prefix,groups):
    direct=[go for addr,plen,go in groups if addr==local and plen==prefix]
    candidates=valid_peers(local,prefix,direct)
    if len(candidates)==1:return next(iter(candidates))
    gw=optional(cfg,NM+'.IP4Config','Gateway')
    candidates=valid_peers(local,prefix,[gw])
    if candidates:return next(iter(candidates))
    candidates=valid_peers(local,prefix,dhcp_sources(active))
    if len(candidates)==1:return next(iter(candidates))
    cmd=shutil.which('ip') or '/usr/sbin/ip'
    try:
        r=subprocess.run([cmd,'-4','neigh','show','dev',iface],stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL,timeout=1)
    except (OSError,subprocess.TimeoutExpired):return None
    candidates=valid_peers(local,prefix,neighbours(r.stdout))
    if len(candidates)==1:return next(iter(candidates))
    return None

def link_problem(stage,reason):
    extra=' (NM '+str(reason)+')' if reason else ''
    if reason in (8,9,10,11,67) or (not reason and stage<70):
        return Problem('WD1 • Wi-Fi Direct eşleşmesi tamamlanmadı'+extra+'. Telefonda yansıtmayı durdurun. Wi-Fi açık kalsın. Yeniden deneyin.')
    if reason in (18,19):
        return Problem('WD2 • Tahta adres dağıtımını başlatamadı'+extra+'. Tahtayı kontrol et bölümünde dnsmasq durumuna bakın.')
    if stage>=100 and reason not in (5,6,15,16,17):
        return Problem('WD4 • Bağlantı kuruldu ama gönderenin adresi belirlenemedi'+extra+'. Oturumu telefondan da kapatıp yeniden deneyin.')
    if stage>=70 or reason in (5,6,15,16,17):
        return Problem('WD3 • Wi-Fi Direct grubu için IPv4 adresi alınamadı'+extra+'. Telefonda erişim noktasını kapatıp yeniden deneyin.')
    return Problem('WD1 • Kablosuz bağlantı sonlandı'+extra+'. Telefonda yeniden arama yapın.')

def address(active,device,watch):
    start=time.monotonic()
    # Room for NetworkManager's 45-second negotiation timer, then a short
    # separate wait for addressing if the group formed late. One overall cap.
    deadline=start+50
    prev=None
    ready=None
    ip_start=None
    while time.monotonic()<deadline:
        check()
        watch.pump()
        state=optional(active,A,'State')
        devstate,reason=optional(device,D,'StateReason',(0,0))
        if 40<=devstate<=100:watch.stage=max(watch.stage,devstate)
        if state is None or state>2 or devstate==120:
            watch.pump()
            raise link_problem(watch.stage,watch.reason or reason)
        now=time.monotonic()
        if state==2:
            watch.stage=100
            if ready is None:
                ready=now
                deadline=min(start+70,now+12)
            cfg=optional(active,A,'Ip4Config')
            iface=optional(device,D,'IpInterface')
            if cfg and cfg!='/' and iface and optional(device,D,'ActiveConnection')==active:
                for item in optional(cfg,NM+'.IP4Config','AddressData',[]):
                    local=item['address']
                    peer=resolve_peer(active,cfg,iface,local,item['prefix'],watch.groups)
                    if peer:return local,peer
        elif watch.stage>=70 and ready is None and ip_start is None:
            ip_start=now
            deadline=max(deadline,min(start+65,ip_start+25))
        stage=3 if ready is not None else (2 if watch.stage>=70 else 1)
        tick=(stage,int((now-start)//3))
        if tick!=prev:
            prev=tick
            say(['','Wi-Fi Direct eşleşmesi bekleniyor','Grup kuruldu. IPv4 adresi bekleniyor',
                 'Ağ hazır. Gönderenin adresi belirleniyor'][stage]+'…  '+str(int(now-start))+' sn')
        time.sleep(.35)
    raise link_problem(watch.stage,watch.reason)

def activate(device,obj,hw):
    data={'connection':{'id':V('s','Ekran Yansitma'),'type':V('s','wifi-p2p'),'autoconnect':V('b',False)},
          'wifi-p2p':{'peer':V('s',hw),'wfd-ies':V('ay',IE)},
          'ipv4':{'method':V('s','auto'),'may-fail':V('b',False),'never-default':V('b',True),'ignore-auto-dns':V('b',True)},
          'ipv6':{'method':V('s','disabled')}}
    opts={'persist':V('s','volatile'),'bind-activation':V('s','dbus-client')}
    def active():
        return call(ROOT,NM,'AddAndActivateConnection2',V('(a{sa{sv}}ooa{sv})',(data,device,obj,opts)),25000)[1]
    try: return active()
    except GLib.Error as e:
        if 'ipv6.method' not in str(e).lower():raise
        data['ipv6']['method']=V('s','ignore')
        return active()

def main():
    global bus
    if not shutil.which('ffplay'): raise Problem('Görüntü için ffmpeg paketi gerekli.')
    bus=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
    nm=version(get(ROOT,NM,'Version'))
    if nm and nm<(1,16):
        raise Problem('NetworkManager sürümü Wi-Fi Direct için eski. Uygun harici HDMI alıcısı kullanılabilir.')
    if not get(ROOT,NM,'WirelessEnabled'):
        raise Problem('Tahtanın Wi-Fi özelliği kapalı. Wi-Fi’yi açıp yeniden deneyin.')
    devs=devices()
    if not devs: raise Problem('Boş bir Wi-Fi Direct aygıtı bulunamadı. Wi-Fi’yi ve kartın P2P desteğini kontrol edin.')
    say('Wi-Fi Direct duyurusu hazırlanıyor…')
    mac=discover()
    device,obj,hw,name,port=find_phone(devs,mac)
    say(name+'  ·  '+hw[-5:],'ASK')
    if not select.select([0],[],[],18)[0] or sys.stdin.readline().strip()!='OK':
        raise Problem('Bağlantıya onay verilmedi.')
    check()
    say('Cihaz onaylandı. Wi-Fi Direct grubu hazırlanıyor…')
    active=None
    try:
        with LinkWatch(device) as watch:
            try:active=activate(device,obj,hw)
            except GLib.Error as e:
                if any(word in str(e).lower() for word in ('denied','not authorized','notallowed','permission')):
                    raise Problem('WD0 • Ağ yöneticisi bağlantıya izin vermedi. Oturum yetkilerini kontrol edin.')
                raise Problem('WD0 • Ağ yöneticisi Wi-Fi Direct oturumunu başlatamadı. Telefonda yeniden arama yapın.')
            local,ip=address(active,device,watch)
        say('IP bağlantısı hazır. Görüntü akışı bekleniyor…')
        for tries in range(6):
            check()
            try:
                receiver(local,ip,port,say,cancelled)
                break
            except (ConnectionRefusedError,socket.timeout):
                if tries==5: raise Problem('WD5 • IP bağlantısı hazır ancak cihaz görüntü kanalını açmadı. Yansıtmayı yeniden başlatın.')
                time.sleep(.5)
    finally:
        if active:
            try: call(ROOT,NM,'DeactivateConnection',V('(o)',(active,)))
            except GLib.Error: pass
if __name__=='__main__':
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
    try: main()
    except Problem as e: say(str(e),'ERROR')
    except GLib.Error: say('NetworkManager ile bağlantı kurulamadı. D-Bus izinlerini ve Wi-Fi Direct desteğini kontrol edin.','ERROR')
    except (OSError,ValueError,subprocess.SubprocessError): say('Cihazla iletişim kesildi veya oynatıcı açılamadı.','ERROR')
