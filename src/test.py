import json,os,pathlib,re,socket,struct,subprocess,threading,time,tempfile,unittest
import wfd,android,runpy
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from app import QApplication,App,QProcess
from PyQt5.QtTest import QTest
from unittest.mock import patch
from gi.repository import GLib

class Tests(unittest.TestCase):
    def test_01_data(self):
        ts=b'G'+bytes(187)
        self.assertEqual(wfd.rtp_ts(bytes([128,33])+bytes(10)+ts),ts)
        self.assertEqual(wfd.rtp_ts(bytes([176,33])+bytes(14)+ts+b'\x01'),ts)
        for raw in [b'',b'\x80'*20,bytes([128,33])+bytes(10)+b'foo']:
            self.assertFalse(wfd.rtp_ts(raw))
    def test_02_split(self):
        req=b'OPTIONS * RTSP/1.0\r\nCSeq: 3\r\nContent-Length: 3\r\n\r\nabc'
        self.assertFalse(list(wfd.messages(req[:-1])))
        self.assertEqual(len(list(wfd.messages(req+req))),2)
        with self.assertRaises(wfd.Problem):list(wfd.messages(req.replace(b'Length: 3',b'Length: 999999')))
    def test_03_settings(self):
        with patch.object(android,'call',return_value=('unused','/temporary',{})) as call:
            self.assertEqual(android.activate('/dev','/obj','00:11:22:33:44:55'),'/temporary')
            settings,d,o,opts=call.call_args[0][3].unpack()
            self.assertFalse(settings['connection']['autoconnect'])
            self.assertTrue(settings['ipv4']['never-default'])
            self.assertEqual(opts,{'persist':'volatile','bind-activation':'dbus-client'})
    def test_04_local_video(self):
        with tempfile.TemporaryDirectory() as root,socket.socket() as sock,socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
            ts=subprocess.check_output(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=320x180:rate=15',
                '-t','1','-c:v','libx264','-threads','1','-preset','ultrafast','-f','mpegts','pipe:1'])
            dest=root+'/received.ts'
            ip='127.0.0.1'
            sock.bind((ip,0)); sock.listen(1);sock.settimeout(5)
            log=[]
            def receive():
                try:
                    wfd.receiver(ip,ip,sock.getsockname()[1],log.append,lambda:False,
                        ['ffmpeg','-v','error','-protocol_whitelist','pipe,file','-f','mpegts','-i','pipe:0','-c','copy','-f','mpegts',dest])
                except Exception as e:log.append(e)
            thread=threading.Thread(target=receive,daemon=True); thread.start()
            with sock.accept()[0] as conn:
                conn.settimeout(4)
                def send(line,seq,body='',extra=''):
                    head=f'{line}\r\nCSeq: {seq}\r\n{extra}Content-Length: {len(body)}\r\n\r\n'
                    conn.sendall((head+body).encode())
                def wait(key):
                    b=b''
                    while key not in b:
                        data=conn.recv(16384)
                        if not data:raise AssertionError(str(log))
                        b+=data
                    return b
                send('OPTIONS * RTSP/1.0',1);wait(b'Require: org.wfa.wfd1.0')
                send('RTSP/1.0 200 OK',1)
                send('GET_PARAMETER rtsp://localhost/wfd1.0 RTSP/1.0',2,'wfd_video_formats\r\nwfd_client_rtp_ports\r\n')
                res=wait(b'mode=play'); port=int(re.search(br'unicast (\d+)',res)[1])
                send('SET_PARAMETER * RTSP/1.0',3,'wfd_presentation_URL: rtsp://127.0.0.1/wfd1.0/streamid=0 none\r\n');wait(b'200 OK')
                send('SET_PARAMETER * RTSP/1.0',4,'wfd_trigger_method: SETUP\r\n');wait(b'client_port=')
                send('RTSP/1.0 200 OK',2,extra='Session: 123456;timeout=30\r\n');wait(b'PLAY rtsp://')
                send('RTSP/1.0 200 OK',3)
                for i,n in enumerate(range(0,len(ts),1316)):
                    rtp=struct.pack('!BBHII',128,33,i,i*1000,42)+ts[n:n+1316]
                    udp.sendto(rtp,(ip,port));time.sleep(.012)
                time.sleep(.2);send('SET_PARAMETER * RTSP/1.0',5,'wfd_trigger_method: TEARDOWN\r\n');wait(b'200 OK')
            thread.join(4)
            self.assertFalse(thread.is_alive()); self.assertEqual(len(log),1,log)
            output=subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0',
                '-show_entries','stream=nb_read_frames','-of','csv=p=0',dest],text=True)
            self.assertIn('15',output.strip().splitlines())
    def test_05_ui(self):
        app=QApplication.instance() or QApplication([])
        w=App();w.show();QTest.qWait(30)
        w.ios.click();self.assertTrue(w.apple);w.route.setCurrentIndex(1)
        with patch('app.ux',return_value=(False,'Eksik')):
            w.startbtn.click();self.assertIn('Eksik',w.state.text())
        with tempfile.TemporaryDirectory() as tmp:
            program=pathlib.Path(tmp)/'uxplay'
            program.write_text('#!/bin/sh\nif [ "$1" = "-h" ]; then echo "UxPlay 1.71 -pin -m -nh";exit;fi\nexec sleep 10\n')
            program.chmod(0o755)
            with patch.dict(os.environ,PATH=tmp+':'+os.environ['PATH']):
                w.startbtn.click();QTest.qWait(150)
                self.assertTrue(w.code.isVisible());self.assertEqual(len(w.pin),4)
                self.assertIn('-pin',w.proc.arguments())
                w.endbtn.click();QTest.qWait(200);self.assertIsNone(w.proc)
                self.assertFalse(w.code.isVisible())
        w.an.click(); self.assertFalse(w.apple)
        w.info.click();w.worker.wait();QTest.qWait(100)
        self.assertIn('Wi-Fi Direct',w.results.toPlainText());w.close()
    def test_06_advertise(self):
        from unittest.mock import Mock
        adv=runpy.run_path(str(pathlib.Path(__file__).with_name('advertise')))
        state=adv['run'].__globals__
        bus=Mock()
        state.update(stopping=False,pending=None,bus=bus)
        values={'Interfaces':['/test'],'Role':'device','P2PDeviceConfig':{'DeviceName':'old'},'WFDIEs':[]}
        def invoke(path,iface,key,args=None):
            if key=='Get':return [values[args.unpack()[1]]]
            if key=='Set':
                _,prop,v=args.unpack()
                values[prop]=v
            if key=='Listen':
                self.assertEqual(bytes(values['WFDIEs']),android.IE)
                self.assertTrue(values['P2PDeviceConfig']['DeviceName'].startswith('Ekran-Yansitma-'))
                state['request'](None,None,None,None,'ProvisionDiscoveryPBCRequest',
                            GLib.Variant('(o)',('/Peers/123456abcdef',)))
        state['call']=invoke
        with patch('select.select',return_value=([],[],[])),patch('builtins.print') as output:
            state['run']()
            output.assert_called_with('PEER 123456abcdef',flush=True)
        self.assertEqual(values['WFDIEs'],[])
        self.assertEqual(values['P2PDeviceConfig']['DeviceName'],'old')
        state['pending']=None
        with patch('select.select',return_value=([0],[],[])):
            state['run']()
        self.assertEqual(values['WFDIEs'],[])
        self.assertEqual(values['P2PDeviceConfig']['DeviceName'],'old')
if __name__=='__main__':unittest.main(verbosity=2)
