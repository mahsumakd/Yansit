import io,os,socket,tempfile,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import Mock,patch,call
import check,android,engines,radio

class BundleTests(unittest.TestCase):
    def test_no_active_card_or_unsafe_name(self):
        data='wlx1:wifi:connected\nwlan0:wifi:disconnected\n-bad:wifi:disconnected\n../../xx:wifi:disconnected\nwlan3:wifi:connecting\n'
        self.assertEqual(radio.candidates(data),['wlan0'])
        self.assertEqual(radio.candidates(data+'p2p-dev-wlan0:wifi-p2p:connected'),[])
        with self.assertRaises(ValueError):radio.manage('-unsafe',False)

    def test_inactive_console_denied(self):
        with ExitStack() as stack:
            x,y=socket.socketpair()
            stack.enter_context(x);stack.enter_context(y)
            x.sendall(b'M')
            with patch.object(radio,'active',return_value=False),patch.object(radio,'session') as job:
                radio.serve(y,Path('.'))
                self.assertEqual(x.recv(32),b'DENIED\n')
                job.assert_not_called()

    def test_unknown_command_denied(self):
        with ExitStack() as stack:
            x,y=socket.socketpair()
            stack.enter_context(x);stack.enter_context(y)
            x.sendall(b'!')
            with patch.object(radio,'active',return_value=True):
                radio.serve(y,Path('.'))
                self.assertEqual(x.recv(32),b'DENIED\n')

    def test_no_change_when_radio_busy(self):
        conn=Mock()
        with patch.object(radio,'free',return_value=[]),patch.object(radio,'manage') as manage:
            radio.session(conn,os.getuid(),Path('.'))
            conn.sendall.assert_called_once_with(b'NO_FREE_WIFI\n')
            manage.assert_not_called()

    def test_isolated_bus(self):
        xml=ET.fromstring(radio.config('/run/example/bus',os.getuid()))
        self.assertEqual(xml.findtext('auth'),'EXTERNAL')
        self.assertEqual(xml.findtext('listen'),'unix:path=/run/example/bus')
        self.assertTrue(xml.find('./policy/deny[@user="*"]') is not None)
        self.assertIsNone(xml.find('./policy/allow[@own="*"]'))

    def workflow(self,fail=False,changed=False):
        with ExitStack() as s:
            folder=Path(s.enter_context(tempfile.TemporaryDirectory()))
            def replace(name,**kw):return s.enter_context(patch.object(radio,name,**kw))
            replace('free',side_effect=[['wlan2'],[] if changed else ['wlan2']])
            replace('alive',side_effect=[True,True,True,True,False])
            replace('child',side_effect=[Mock(),OSError() if fail else Mock()])
            replace('ready',return_value=True)
            manage=replace('manage')
            replace('shutdown')
            s.enter_context(patch('pathlib.Path.is_socket',return_value=True))
            for name in ('os.chown','os.chmod','time.sleep'):s.enter_context(patch(name))
            conn=Mock()
            if fail:
                with self.assertRaises(OSError):radio.session(conn,os.getuid(),folder)
            else:radio.session(conn,os.getuid(),folder)
            if changed:
                manage.assert_not_called()
                conn.sendall.assert_called_once_with(b'NO_FREE_WIFI\n')
            else:
                self.assertEqual(manage.call_args_list,[call('wlan2',False),call('wlan2',True)])
                self.assertFalse((folder/'radio').exists())
                if not fail:self.assertTrue(conn.sendall.call_args[0][0].startswith(b'BUS unix:path='))
    def test_restore_on_exit(self):self.workflow()
    def test_restore_on_startup_failure(self):self.workflow(fail=True)
    def test_recheck_before_switch(self):self.workflow(changed=True)

    def test_abi(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ('uxplay-3','uxplay-4','miracle-sinkctl'):
                f=Path(d)/name;f.touch();f.chmod(0o755)
            with patch.object(check,'BIN',Path(d)),patch('ctypes.CDLL',side_effect=[Mock(),OSError(),Mock(),OSError(),OSError()]):
                self.assertTrue(check.receiver_tool('uxplay').endswith('uxplay-4'))
                self.assertTrue(check.receiver_tool('uxplay').endswith('uxplay-3'))
                self.assertIsNone(check.receiver_tool('uxplay'))
                self.assertEqual(check.receiver_tool('miracle-sinkctl'),d+'/miracle-sinkctl')

    def test_advertisement(self):
        x,y=socket.socketpair()
        x.sendall(b'NAME Ekran-Yansitma-3210\nPEER abcdef123456\n');x.close()
        with patch.object(android,'BIN',Path('.')),patch.object(android,'connect_radio',return_value=y),patch.object(android,'check'),patch.object(android,'say') as say:
            self.assertEqual(android.discover(),'abcdef123456')
            say.assert_called_once_with('Ekran-Yansitma-3210','NAME')

    def test_bundled_miracle(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'miracle-sinkctl'
            f.write_text("""#!/usr/bin/python3
import sys,os
assert os.environ['DBUS_SYSTEM_BUS_ADDRESS']=='unix:path=/run/ekran-yansitma-0-123/bus'
for cmd in sys.stdin:
    if cmd.strip()=='list':
        print('LINK INTERFACE FRIENDLY-NAME MANAGED\\n 8 wlan0 Ekran-Yansitma-7777 yes\\nLINK PEER-ID FRIENDLY-NAME CONNECTED',flush=True)
    if cmd.strip()=='run 8':
        print('now running on link 8\\n[\\033[32mCONNECT\\033[0m] Peer: 1\\n[DISCONNECT] Peer: 1',flush=True)
    if cmd.strip()=='quit':break
""")
            f.chmod(0o755)
            x,y=socket.socketpair()
            with x,y,patch.object(engines,'BIN',Path(d)),patch.object(engines,'receiver_tool',return_value=str(f)),patch.object(android,'connect_radio',return_value=y),patch.object(android,'check'),patch.object(android,'cancelled',return_value=False),patch.object(engines,'say') as say:
                x.sendall(b'BUS unix:path=/run/ekran-yansitma-0-123/bus\n')
                engines.miracle()
                say.assert_any_call('Ekran-Yansitma-7777','MIRACLE')
                self.assertTrue(any('bağlantı bildirdi' in c[0][0] for c in say.call_args_list))

if __name__=='__main__':unittest.main()
