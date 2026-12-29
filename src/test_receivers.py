import os,sys,ast,time,unittest,subprocess,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtTest import QTest
import engines as e
from gi.repository import GLib
import compat,app

class ReceiverTests(unittest.TestCase):
    def test_three_sources(self):
        for d in ['Android','Windows','iPhone']:
            tag,lines,note=compat.help_text(d,False)
            self.assertEqual(len(lines),3)
            if d=='Windows':self.assertIn('Windows + K',lines[1])
            if d=='iPhone':self.assertIn('AirPlay',tag)
            else:self.assertIn('Miracast',tag)
            self.assertEqual(compat.handler(d,True,False),'lan' if d=='iPhone' else 'miracle')
    def test_profile(self):
        with patch.object(e,'free_radio',return_value='/wifi'),patch.object(e.nm,'call',return_value=('/p','/active',{})) as call:
            self.assertEqual(e.activate_ap('Ekran-Yansitma-1234','AAAA99999999'),'/active')
            data,d,peer,opts=call.call_args[0][3].unpack()
            self.assertEqual(opts,dict(persist='volatile',**{'bind-activation':'dbus-client'}))
            self.assertEqual(d,'/wifi')
            self.assertFalse(data['connection']['autoconnect'])
            self.assertEqual(data['802-11-wireless-security']['proto'],['rsn'])
            self.assertEqual(data['802-11-wireless']['mode'],'ap')
            for family in ['ipv4','ipv6']:
                self.assertTrue(data[family]['never-default'])
                self.assertEqual(data[family]['method'],'link-local')
    def test_no_takeover(self):
        with patch.object(e.nm,'call',return_value=(['/dev'],)),patch.object(e.nm,'get',side_effect=[2,100]):
            with self.assertRaises(e.Problem):e.free_radio()
        with patch.object(e.nm,'call',return_value=(['/dev'],)),patch.object(e.nm,'get',side_effect=[2,30,96,'/']):
            self.assertEqual(e.free_radio(),'/dev')
    def test_cleanup_on_failure(self):
        with patch.object(e,'ux',return_value=(True,'ok')),patch.object(e.Gio,'bus_get_sync',return_value=None),patch.object(e,'activate_ap',return_value='/ap'),patch.object(e.nm,'check'),patch.object(e.nm,'get',return_value=4),patch.object(e.nm,'call') as call,patch.object(e,'say'):
            with self.assertRaises(e.Problem):e.classroom()
            self.assertEqual(call.call_args[0][2],'DeactivateConnection')
            self.assertEqual(call.call_args[0][3].unpack(),('/ap',))
    def test_qr(self):
        m=compat.wifi_code('Ekran-Yansitma-1299','ABCD5678EGHJ')
        self.assertGreater(len(m),20)
        self.assertEqual(m[0][:7],[1]*7)
        with patch('ctypes.CDLL',side_effect=OSError('missing')):
            self.assertIsNone(compat.wifi_code('test','test'))
    def test_link_selection(self):
        message='LINK INTERFACE FRIENDLY-NAME MANAGED\n 5 wlan1 Oda 11 yes\n 7 wlan0 old no\nLINK PEER-ID FRIENDLY-NAME CONNECTED\n 2 mac@5 phone yes'
        self.assertEqual(e.parse_links(message),{'5':('wlan1','Oda 11')})
        self.assertFalse(e.parse_links('[ADD] Link: 1\n[ADD] Peer: 12@1'))
    def test_pty(self):
        with tempfile.TemporaryDirectory() as tmp:
            prog=Path(tmp)/'miracle-sinkctl'
            prog.write_text("""#!/usr/bin/python3
import sys
for line in sys.stdin:
    if line.strip()=='list':
        print('LINK INTERFACE FRIENDLY-NAME MANAGED\\n 4 wlan0 Ekran-7A yes\\nLINK PEER-ID FRIENDLY-NAME CONNECTED',flush=True)
    if line.strip()=='run 4':
        print('now running on link 4\\n[CONNECT] Peer: example\\n[DISCONNECT] Peer: example',flush=True)
    if line.strip()=='quit':break
""")
            prog.chmod(0o755)
            deadline=time.monotonic()+3
            with patch.dict(os.environ,PATH=tmp+':'+os.environ['PATH']),patch.object(e.nm,'check'),patch.object(e.nm,'cancelled',side_effect=lambda:time.monotonic()>deadline),patch.object(e,'say') as say:
                e.miracle()
                say.assert_any_call('Ekran-7A','MIRACLE')
                self.assertTrue(any('bağlantı bildirdi' in c[0][0] for c in say.call_args_list))
    def test_ui_all(self):
        qt=app.QApplication.instance() or app.QApplication([])
        w=app.App();w.show()
        for b,engine,other in ((w.an,'native','miracle'),(w.win,'native','miracle'),(w.ios,'classroom','lan')):
            b.click();self.assertEqual(w.engine,engine)
            w.route.setCurrentIndex(1);self.assertEqual(w.engine,other)
            self.assertIn(b.text(),w.title.text())
        w.show_wifi(['Ekran-Yansitma-5555','ABCDEFGHJKLM','4444'])
        self.assertTrue(w.qr.isVisible())
        w.idle();self.assertIsNone(w.qr.pixmap());self.assertFalse(w.code.text())
        w.close()
if __name__=='__main__':unittest.main(verbosity=2)
