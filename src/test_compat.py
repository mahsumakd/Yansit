"""Compatibility regression tests. Run with modern Python, no phone required."""
import os,sys,ast,unittest,subprocess,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import compat,check,launch,android,wfd
import app
from PyQt5.QtTest import QTest
from gi.repository import GLib

class Compatibility(unittest.TestCase):
    def test_grammar(self):
        for n in ('check.py','advertise','app.py','lite.py','android.py','wfd.py','engines.py','compat.py','launch.py'):
            ast.parse(Path(n).read_text(),feature_version=(3,5))
    def test_wlan(self):
        start='Wiphy phy0\n Supported interface modes:\n * P2P-client\n'
        self.assertIsNone(check.phy_support(''))
        self.assertFalse(check.phy_support(start+'Wiphy phy1\n * P2P-GO\n'))
        self.assertTrue(check.phy_support(start+' * P2P-GO\n'))
    def test_independent(self):
        v=dict(gio=True,player=True,nm=(1,14),radio='enabled',device=False,phy=True,wpa=True,ok=True,avahi=True,msg='ok')
        a,i=check.verdict(v)
        self.assertIn('eski',a);self.assertIn('deneyin',i)
        v.update(nm=(1,42),device=True,ok=False,msg='UxPlay eksik')
        a,i=check.verdict(v)
        self.assertIn('deneyin',a);self.assertIn('eksik',i)
    def test_no_pinless_downgrade(self):
        with patch('check.shutil.which',return_value='uxplay'),patch('check.run',return_value='UxPlay 1.62 -m -nh'):
            self.assertFalse(check.ux()[0])
        with patch('compat.run',return_value='Factory Details'):
            args=compat.ios_args('Ekran-Yansitma-4444','6754',True)
            self.assertIn('-avdec',args)
            self.assertIn('1280x720@30',args)
            self.assertEqual(args[args.index('-pin')+1],'6754')
        with patch('compat.run',return_value=''):
            self.assertNotIn('-avdec',compat.ios_args('Test','4545',True))
    def test_neighbours(self):
        out=b'192.168.49.1 lladdr 02:00:00:00:00:00 STALE\n192.168.49.5 FAILED\n'
        self.assertEqual(android.neighbours(out),['192.168.49.1'])
    def test_old_nm(self):
        with patch.object(android,'call',side_effect=[GLib.Error('ipv6.method unsupported'),('/p','/active',{})]) as mock:
            self.assertEqual(android.activate('/a','/b','00:00:00:00:00:00'),'/active')
            settings,_,_,opts=mock.call_args[0][3].unpack()
            self.assertEqual(settings['ipv6']['method'],'ignore')
            self.assertEqual(opts['persist'],'volatile')
    def test_compat_video(self):
        with patch.object(sys,'argv',['android.py','--safe']):
            response=wfd.Session('127.0.0.1',5000).respond('GET_PARAMETER * RTSP/1.0',{'cseq':'5'},'wfd_video_formats\r\n')
            self.assertIn('00000021',response)
            self.assertNotIn('00000061',response)
    def test_launcher(self):
        self.assertEqual(launch.choose(),'app.py')
        with patch.dict(sys.modules,{'PyQt5':None}):
            self.assertEqual(launch.choose(),'lite.py')
        self.assertEqual(launch.choose(True),'lite.py')
    def test_control(self):
        data=subprocess.check_output(['sh','Baslat.sh','--check']).decode()
        self.assertIn('Miracast',data);self.assertIn('AirPlay',data)
    def test_layout(self):
        a=app.QApplication.instance() or app.QApplication([])
        w=app.App();w.show()
        for x,y in [(800,600),(960,590),(1024,768),(1366,700),(1920,1080)]:
            w.resize(x,y)
            for b in (w.ios,w.an,w.win):
                b.click();QTest.qWait(25)
                self.assertLessEqual(w.area.horizontalScrollBar().maximum(),1)
                self.assertTrue(w.startbtn.isVisible())
                before=w.safe.isChecked()
                w.safe.click();self.assertNotEqual(w.safe.isChecked(),before)
                self.assertIn('Kapalı' if before else 'Açık',w.safe.text())
        w.close()
if __name__=='__main__':unittest.main(verbosity=2)
