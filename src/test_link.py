"""Wi-Fi Direct activation cases with simulated D-Bus and a deterministic clock."""
import socket,unittest
from unittest.mock import patch,Mock
from gi.repository import GLib
import android as a

LOCAL='192.168.49.9'
GO='192.168.49.1'
DEV='/dev/p2p'
ACTIVE='/active'

def event():
    data={'role':a.V('s','client')}
    for key,value in [('IpAddr',LOCAL),('IpAddrMask','255.255.255.0'),('IpAddrGo',GO)]:
        data[key]=a.V('ay',socket.inet_aton(value))
    return a.V('(a{sv})',(data,))

class LinkTests(unittest.TestCase):
    def setUp(self):
        self.now=0
        self.watch=a.LinkWatch(DEV)
        self.state={'State':2,'StateReason':(100,0),'ActiveConnection':ACTIVE,'IpInterface':'p2p-wlan0-0',
            'Ip4Config':'/conf','AddressData':[dict(address=LOCAL,prefix=24)],'Gateway':'',
            'Dhcp4Config':'/','Options':{}}
        self.start=lambda:None
        for key,settings in [('time.sleep',dict(side_effect=self.sleep)),
            ('time.monotonic',dict(side_effect=lambda:self.now)),('android.check',{}),
            ('android.say',{}),('android.get',dict(side_effect=self.get)),
            ('android.subprocess.run',dict(return_value=Mock(stdout=b'')))]:
            job=patch(key,**settings)
            setattr(self,key.split('.')[-1]+'_mock',job.start())
            self.addCleanup(job.stop)
    def sleep(self,t):
        self.now+=t
        self.start()
    def get(self,path,iface,key):
        if key not in self.state:raise GLib.Error(key)
        return self.state[key]
    def run_link(self):
        return a.address(ACTIVE,DEV,self.watch)
    def group(self):
        self.watch.event(None,None,None,None,'GroupStarted',event())
    def test_wpa_group_without_dhcp_or_neighbour(self):
        self.group()
        self.assertEqual(self.run_link(),(LOCAL,GO))
        self.run_mock.assert_not_called()
    def test_group_after_42_seconds(self):
        self.state.update(State=1,StateReason=(50,0))
        def step():
            if self.now>=42:
                self.group()
                self.state.update(State=2,StateReason=(100,0))
        self.start=step
        self.assertEqual(self.run_link(),(LOCAL,GO))
        self.assertGreaterEqual(self.now,42)
        self.assertGreater(self.say_mock.call_count,10)
    def test_only_same_subnet_hosts(self):
        self.assertEqual(a.valid_peers(LOCAL,24,[LOCAL,'192.168.49.0','192.168.49.255',
            '192.168.20.5','127.0.0.1','abc',GO]),{GO})
        self.assertFalse(a.valid_peers('127.0.0.1',8,['127.0.0.2']))
    def test_ignore_invalid_wpa_event(self):
        self.assertIsNone(a.group_addresses({'role':'GO'}))
        self.assertIsNone(a.group_addresses({'role':'client','IpAddr':[1,2]}))
    def test_dhcp_router_without_gateway(self):
        self.state.update(Dhcp4Config='/dhcp',Options={'routers':GO})
        self.assertEqual(self.run_link(),(LOCAL,GO))
    def test_dhcp_server(self):
        self.state.update(Dhcp4Config='/dhcp',Options={'dhcp_server_identifier':GO})
        self.assertEqual(self.run_link(),(LOCAL,GO))
    def test_gateway(self):
        self.state.update(Gateway=GO)
        self.assertEqual(self.run_link(),(LOCAL,GO))
    def test_neighbour(self):
        self.run_mock.return_value.stdout=b'192.168.49.1 lladdr 02:00:00:00:00:02 REACHABLE\n192.168.49.2 lladdr 02:00:00:00:00:04 FAILED\n'
        self.assertEqual(self.run_link(),(LOCAL,GO))
        self.assertEqual(self.run_mock.call_args.args[0][-1],'p2p-wlan0-0')
    def test_ambiguous_neighbours(self):
        self.run_mock.return_value.stdout=b'192.168.49.1 lladdr 02:00:00:00:00:02 STALE\n192.168.49.2 lladdr 02:00:00:00:00:04 REACHABLE\n'
        with self.assertRaisesRegex(a.Problem,'WD4'):self.run_link()
        self.assertLess(self.now,13)
    def test_foreign_session(self):
        self.group()
        self.state.update(ActiveConnection='/different')
        with self.assertRaisesRegex(a.Problem,'WD4'):self.run_link()
    def test_negotiation_failure(self):
        self.state.update(State=4,StateReason=(120,11))
        with self.assertRaisesRegex(a.Problem,'WD1.*NM 11'):self.run_link()
    def test_dhcp_failure(self):
        self.state.update(State=4,StateReason=(120,5))
        with self.assertRaisesRegex(a.Problem,'WD3.*NM 5'):self.run_link()
    def test_lost_failure_reason(self):
        self.watch.event(None,None,DEV,None,'StateChanged',a.V('(uuu)',(120,70,18)))
        self.state.update(State=4,StateReason=(30,0))
        with self.assertRaisesRegex(a.Problem,'WD2.*NM 18'):self.run_link()
    def test_timeout(self):
        self.state.update(State=1,StateReason=(50,0))
        with self.assertRaisesRegex(a.Problem,'WD1'):self.run_link()
        self.assertTrue(50<=self.now<51)
    def test_dhcp_timeout(self):
        self.state.update(State=1,StateReason=(70,0))
        with self.assertRaisesRegex(a.Problem,'WD3'):self.run_link()
        self.assertTrue(50<=self.now<66)
    def test_cancel(self):
        self.check_mock.side_effect=SystemExit
        with self.assertRaises(SystemExit):self.run_link()
        self.assertFalse(self.get_mock.called)
    def test_unsubscribe(self):
        with patch.object(a,'bus',create=True) as bus:
            bus.signal_subscribe.side_effect=[1,2]
            with self.assertRaises(SystemExit):
                with self.watch:raise SystemExit
            self.assertEqual(bus.signal_unsubscribe.call_count,2)
if __name__=='__main__':unittest.main()
