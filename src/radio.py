"""systemd socket handler. Only the active console user can request A or M."""
import json, ctypes, fcntl, os, pwd, re, secrets, select, shutil, signal, socket
import struct, subprocess as sp, sys, time
from pathlib import Path
from xml.sax.saxutils import quoteattr

BASE='/usr/lib/tahta-yansit'
ENV={'PATH':BASE+'/bin:/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C','HOME':'/nonexistent'}
NM='/usr/bin/nmcli'
BUS_NAME='org.freedesktop.miracle.wifi'
stopped=False

def stop(*_):
    global stopped
    stopped=True

def active(uid):
    if uid==0: return False
    fn=ctypes.CDLL('libsystemd.so.0').sd_uid_is_on_seat
    fn.argtypes=[ctypes.c_uint,ctypes.c_int,ctypes.c_char_p]
    return fn(uid,1,b'seat0')>0

def command(*args):
    return sp.check_output(args,timeout=4,env=ENV,stdin=sp.DEVNULL,
                           stderr=sp.DEVNULL).decode('utf8','replace')

def safe_iface(s):
    return bool(re.fullmatch('[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,14}',s))

def candidates(rows, connected=False):
    result=[]
    for row in rows.splitlines():
        dev,sep,tail=row.partition(':')
        if tail==('wifi:connected' if connected else 'wifi:disconnected') and safe_iface(dev):result.append(dev)
        if tail.startswith('wifi-p2p:') and tail not in ('wifi-p2p:disconnected','wifi-p2p:unavailable'):
            return []
    return result

def free(connected=False):
    return candidates(command(NM,'-t','-f','DEVICE,TYPE,STATE','device','status'),connected)

def manage(dev,on):
    if not safe_iface(dev): raise ValueError('interface')
    command(NM,'-w','3','device','set',dev,'managed','yes' if on else 'no')

def restore(folder):
    file=folder/'radio'
    if file.exists():
        raw=file.read_text().strip()
        record=json.loads(raw) if raw.startswith('{') else {'dev':raw}
        dev=record['dev']
        if not safe_iface(dev):raise ValueError('interface')
        for attempt in range(5):
            try:
                manage(dev,True)
                command(NM,'-w','3','device','set',dev,'autoconnect','yes')
                break
            except (OSError,sp.SubprocessError):
                if attempt==4:raise
                time.sleep(.5)
        try:command(NM,'-w','3','device','wifi','rescan','ifname',dev)
        except (OSError,sp.SubprocessError):pass
        if record.get('uuid'):
            try:sp.check_call([NM,'-w','20','connection','up','uuid',record['uuid'],'ifname',dev],env=ENV,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=22)
            except (OSError,sp.SubprocessError):pass
        file.unlink()

def config(path,uid):
    # A separate D-Bus instance per connection, with no service activation.
    who=quoteattr(pwd.getpwuid(uid).pw_name)
    return """<busconfig>
<type>system</type><listen>unix:path=%s</listen><auth>EXTERNAL</auth>
<policy context="default">
  <deny user="*"/><allow user="root"/><allow user=%s/>
  <deny own="*"/><allow send_destination="org.freedesktop.DBus"/>
  <allow send_destination="org.freedesktop.miracle.wifi"/>
  <allow receive_sender="*"/>
</policy>
<policy user="root"><allow own="org.freedesktop.miracle.wifi"/>
<allow send_destination="*"/><allow send_type="signal"/></policy>
</busconfig>"""%(path,who)

def child(args,env):
    return sp.Popen(args,env=env,stdin=sp.DEVNULL,stdout=sp.DEVNULL,
                    stderr=sp.DEVNULL,start_new_session=True)

def shutdown(p):
    if p is None:return
    try:
        p.terminate()
        p.wait(timeout=2.5)
    except sp.TimeoutExpired:pass
    finally:
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        p.wait(timeout=1)

def alive(sock,uid,children):
    return (not stopped and not select.select([sock],[],[],0)[0]
            and all(p.poll() is None for p in children) and active(uid))

def ready(addr):
    try:
        return 'boolean true' in command('/usr/bin/dbus-send','--bus='+addr,
          '--dest=org.freedesktop.DBus','--print-reply','--reply-timeout=800',
          '/org/freedesktop/DBus','org.freedesktop.DBus.NameHasOwner','string:'+BUS_NAME)
    except sp.SubprocessError:return False

def session(sock,uid,folder):
    radios=free() or free(True)
    if not radios:
        sock.sendall(b'NO_FREE_WIFI\n')
        return
    dev=radios[0]
    path=folder/'bus'
    addr='unix:path='+str(path)
    cfg=folder/'bus.conf'
    cfg.write_text(config(path,uid))
    bus=wifi=None
    try:
        bus=child(['/usr/bin/dbus-daemon','--nofork','--nopidfile','--config-file='+str(cfg)],ENV)
        for _ in range(40):
            if not alive(sock,uid,[bus]):return
            if path.is_socket():break
            time.sleep(.05)
        else:raise TimeoutError('bus')
        os.chmod(path,0o600)
        os.chown(path,uid,-1)
        if dev not in (free()+free(True)) or not alive(sock,uid,[bus]):
            sock.sendall(b'NO_FREE_WIFI\n')
            return
        uuid=''
        if dev in free(True):
            for row in command(NM,'-t','-f','UUID,DEVICE','connection','show','--active').splitlines():
                u,_,d=row.partition(':')
                if d==dev and re.fullmatch(r'[0-9a-fA-F-]{36}',u):uuid=u;break
            if not uuid:raise ValueError('active wifi profile')
        (folder/'radio').write_text(json.dumps({'dev':dev,'uuid':uuid}))
        if uuid:
            command(NM,'-w','3','device','disconnect',dev)
        manage(dev,False)
        time.sleep(.6)
        if not alive(sock,uid,[bus]):return
        ip=shutil.which('ip',path=ENV['PATH'])
        if not ip:raise FileNotFoundError('ip')
        env=dict(ENV,DBUS_SYSTEM_BUS_ADDRESS=addr,DEY_NAME='Yansit-'+str(secrets.randbelow(9000)+1000))
        wifi=child([BASE+'/bin/miracle-wifid','--interface',dev,'--ip-binary',ip],env)
        for _ in range(40):
            if not alive(sock,uid,[bus,wifi]):return
            if ready(addr):break
            time.sleep(.1)
        else:raise TimeoutError('wifid')
        sock.sendall(('BUS '+addr+'\n').encode('ascii'))
        while alive(sock,uid,[bus,wifi]):
            if select.select([sock],[],[],1)[0]:break
    finally:
        try:shutdown(wifi)
        finally:
            try:shutdown(bus)
            finally:restore(folder)

def serve(sock,folder):
    _,uid,_=struct.unpack('3i',sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    sock.settimeout(3)
    op=sock.recv(1)
    if op != b'M' or not active(uid):
        sock.sendall(b'DENIED\n')
        return
    with open('/run/ekran-yansitma.lock','a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            sock.sendall(b'BUSY\n')
            return
        if op==b'A':
            sock.setblocking(True)
            os.set_inheritable(lock.fileno(),True)
            os.execve('/usr/bin/python3',['/usr/bin/python3','-I','-B',BASE+'/advertise'],ENV)
        session(sock,uid,folder)

if __name__=='__main__':
    os.umask(0o077)
    folder=Path(os.environ['RUNTIME_DIRECTORY'])
    if os.geteuid()!=0 or not re.fullmatch('/run/ekran-yansitma-[A-Za-z0-9_.@-]+',str(folder)):
        sys.exit(1)
    if sys.argv[1:]==['--restore']:
        restore(folder)
        sys.exit(0)
    for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,stop)
    with socket.socket(fileno=os.dup(0)) as conn:
        try:serve(conn,folder)
        except (OSError,sp.SubprocessError,KeyError,ValueError) as e:
            print('Radio service:',type(e).__name__,file=sys.stderr)
            try:conn.sendall(b'FAILED\n')
            except OSError:pass
