"""Miracast R1 receiver. Plain RTP/MP2T only. No HDCP, UIBC or recording."""
import re, socket, time, select, subprocess, os, sys

class Problem(Exception):
    pass

def rtp_ts(b):
    if len(b)<12 or b[0]>>6!=2 or b[1]&127!=33:
        return b''
    start=12+4*(b[0]&15)
    if b[0]&16:
        if len(b)<start+4: return b''
        start+=4+int.from_bytes(b[start+2:start+4],'big')*4
    end=len(b)-(b[-1] if b[0]&32 else 0)
    data=b[start:end]
    if not data or len(data)%188 or any(data[i]!=71 for i in range(0,len(data),188)):
        return b''
    return data

def messages(buf):
    while b'\r\n\r\n' in buf:
        head,tail=buf.split(b'\r\n\r\n',1)
        lines=head.decode('latin1').split('\r\n')
        headers={k.lower().strip():v.strip() for k,sep,v in
                 (s.partition(':') for s in lines[1:]) if sep}
        length=headers.get('content-length','0')
        if not re.fullmatch(r'\d{1,5}',length) or int(length)>32768:
            raise Problem('Cihazın RTSP yanıtı geçersiz.')
        n=int(length)
        if len(tail)<n: break
        yield lines[0],headers,tail[:n].decode('latin1'),len(head)+4+n
        buf=tail[n:]

class Session:
    def __init__(self,ip,port):
        self.seq=0
        self.pending={}
        self.url='rtsp://'+ip+'/wfd1.0/streamid=0'
        self.port=port
        self.sid=''
        self.done=False
        self.started=False

    def request(self,verb,extra=''):
        self.seq+=1
        self.pending[str(self.seq)]=verb
        url='*' if verb=='OPTIONS' else self.url
        return '{} {} RTSP/1.0\r\nCSeq: {}\r\n{}\r\n'.format(verb,url,self.seq,extra)

    def respond(self,line,h,body):
        seq=h.get('cseq','')
        if not re.fullmatch('[0-9]{1,10}',seq): raise Problem('Eksik RTSP sıra bilgisi.')
        if line.startswith('RTSP/'):
            method=self.pending.pop(seq,None)
            if line.split()[1:2]!=['200']:
                raise Problem('Cihaz yayın isteğini reddetti.')
            if method=='SETUP':
                sid=h.get('session','').split(';')[0].strip()
                if not re.fullmatch('[a-zA-Z0-9_.+-]{1,128}',sid):
                    raise Problem('Geçersiz yayın oturumu.')
                self.sid=sid
                return self.request('PLAY','Session: '+sid+'\r\n')
            if method=='PLAY': self.started=True
            return ''
        verb=line.partition(' ')[0]
        ok='RTSP/1.0 200 OK\r\nCSeq: {}\r\n'.format(seq)
        if verb=='OPTIONS':
            return (ok+'Public: org.wfa.wfd1.0, GET_PARAMETER, SET_PARAMETER\r\n\r\n'+
                    self.request('OPTIONS','Require: org.wfa.wfd1.0\r\n'))
        if verb=='GET_PARAMETER' and body.strip():
            caps={'wfd_video_formats':'28 00 01 02 00000061 00000000 00000000 00 0000 0000 00 none none, 02 02 00000061 00000000 00000000 00 0000 0000 00 none none',
                  'wfd_audio_codecs':'LPCM 00000002 00, AAC 00000001 00',
                  'wfd_client_rtp_ports':'RTP/AVP/UDP;unicast {} 0 mode=play'.format(self.port),
                  'wfd_content_protection':'none','wfd_display_edid':'none',
                  'wfd_coupled_sink':'none','wfd_uibc_capability':'none',
                  'wfd_standby_resume_capability':'none','wfd_connector_type':'05',
                  'wfd_3d_video_formats':'none'}
            keys=[k.strip() for k in body.splitlines()]
            if '--safe' in sys.argv:
                caps['wfd_video_formats']='28 00 01 02 00000021 00000000 00000000 00 0000 0000 00 none none'
            s=''.join('{}: {}\r\n'.format(k,caps[k]) for k in keys if k in caps)
            return ok+'Content-Type: text/parameters\r\nContent-Length: {}\r\n\r\n'.format(len(s))+s
        if verb=='SET_PARAMETER':
            for row in body.splitlines():
                k,_,v=row.partition(':')
                if k=='wfd_presentation_URL' and v.strip():
                    # Only an RTSP path is copied. The peer cannot redirect the connection.
                    m=re.fullmatch(r'rtsp://[0-9.:]+(/[A-Za-z0-9_./=-]{1,200})',v.split()[0])
                    if m: self.url=v.split()[0]
                if k=='wfd_trigger_method':
                    if v.strip()=='SETUP':
                        return ok+'\r\n'+self.request('SETUP','Transport: RTP/AVP/UDP;unicast;client_port={}\r\n'.format(self.port))
                    if v.strip()=='TEARDOWN': self.done=True
                    if v.strip() in ('PLAY','PAUSE') and self.sid:
                        return ok+'\r\n'+self.request(v.strip(),'Session: '+self.sid+'\r\n')
        if verb=='TEARDOWN': self.done=True
        return ok+('Session: '+self.sid+'\r\n' if self.sid else '')+'\r\n'

def receiver(local,peer,port,inform,cancelled,player=None):
    with socket.socket() as tcp:
        for _ in range(40):
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
                udp.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,2**20)
                udp.bind((local,0))
                if udp.getsockname()[1]%2==0:
                    return stream(local,peer,port,inform,cancelled,player,tcp,udp)
    raise Problem('Görüntü bağlantısı için boş bir UDP portu bulunamadı.')

def stream(local,peer,port,inform,cancelled,player,tcp,udp):
    tcp.settimeout(3)
    tcp.bind((local,0))
    tcp.connect((peer,port))
    state=Session(peer,udp.getsockname()[1])
    buf=b''
    last=time.monotonic()
    child=None
    try:
        while not cancelled() and not state.done:
            if time.monotonic()-last>28: raise Problem('Cihazdan görüntü gelmedi. Yeniden bağlanın.')
            if child and child.poll() is not None: break
            for fd in select.select([tcp,udp],[],[],.25)[0]:
                if fd==tcp:
                    part=tcp.recv(8192)
                    if not part: return
                    buf+=part
                    if len(buf)>65536: raise Problem('Beklenmeyen RTSP iletisi.')
                    for line,h,body,n in messages(buf):
                        buf=buf[n:]
                        reply=state.respond(line,h,body)
                        if reply: tcp.sendall(reply.encode('ascii'))
                else:
                    raw,addr=udp.recvfrom(65535)
                    if addr[0]!=peer or not state.sid: continue
                    ts=rtp_ts(raw)
                    if not ts: continue
                    if not child:
                        env=os.environ.copy()
                        if '--safe' in sys.argv:env['SDL_RENDER_DRIVER']='software'
                        args=player or ['ffplay','-loglevel','error','-fs','-exitonmousedown','-autoexit','-window_title','Doğrudan Ekran Yansıtma',
                            '-protocol_whitelist','pipe','-probesize','256k','-analyzeduration','500000',
                            '-fflags','+discardcorrupt','-flags','low_delay','-f','mpegts','-i','pipe:0']
                        child=subprocess.Popen(args,env=env,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL,bufsize=0)
                        os.set_blocking(child.stdin.fileno(),False)
                        inform('Görüntü verisi geliyor. Çıkmak için görüntüye dokunun veya Esc tuşuna basın.')
                    last=time.monotonic()
                    # Each TS payload fits in a single atomic pipe write.
                    if len(ts)<=4096: child.stdin.write(ts)
    finally:
        if child:
            child.stdin.close()
            try: child.wait(timeout=.8)
            except subprocess.TimeoutExpired:
                child.terminate()
                try: child.wait(timeout=1)
                except subprocess.TimeoutExpired: child.kill(); child.wait()
        if state.sid and not state.done:
            try: tcp.sendall(state.request('TEARDOWN','Session: '+state.sid+'\r\n').encode())
            except OSError: pass
