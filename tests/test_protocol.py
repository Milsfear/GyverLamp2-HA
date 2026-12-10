import asyncio
from datetime import datetime
import importlib
from pathlib import Path
import socket
import sys
import types
import unittest
from unittest.mock import patch

# Import pure transport/protocol without importing the HA entry point.
package = types.ModuleType('gyverlamp2')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'custom_components' / 'gyverlamp2')]
sys.modules['gyverlamp2'] = package
protocol = importlib.import_module('gyverlamp2.protocol')
client_module = importlib.import_module('gyverlamp2.client')
CLOCK = lambda: datetime(2026, 12, 6, 21, 55, 10)


class ProtocolTests(unittest.TestCase):
    def test_heartbeat(self):
        for packet, expected in [(b'GL_ONL0', 1), (b'GL_ONL39', 40), (b'GL_ONL9\0', 10), (b'GL_ONL40', None), (b'GL,0,1', None), (b'GL_ONL-1', None)]:
            self.assertEqual(protocol.parse_heartbeat(packet), expected)

    def test_control(self):
        self.assertEqual(protocol.control_packet(0, CLOCK()), b'GL,0,0,0,21,55,10')
        self.assertEqual(protocol.control_packet(5, CLOCK()), b'GL,0,5,0,21,55,10')
        with self.assertRaises(ValueError):
            protocol.control_packet(6, CLOCK())


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loop = asyncio.get_running_loop()
        self.peer = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.peer.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.peer.bind(('127.0.0.2', 0))
        self.peer.setblocking(False)
        self.port = self.peer.getsockname()[1]
        self.client = client_module.LampClient('127.0.0.2', self.port)
        await self.client.start()
        self.addCleanup(self.peer.close)
        self.addCleanup(self.client.close)

    async def beat(self, index):
        await self.loop.sock_sendto(self.peer, f'GL_ONL{index}'.encode(), ('127.0.0.1', self.port))
        await asyncio.sleep(.03)

    async def read(self):
        return (await asyncio.wait_for(self.loop.sock_recvfrom(self.peer, 128), 2))[0]

    async def test_real_udp_and_expiry(self):
        self.assertFalse(self.client.available)
        with patch.object(client_module, 'HEARTBEAT_TIMEOUT', .15):
            await self.beat(0)
            self.assertTrue(self.client.available)
            self.assertEqual(self.client.preset, 1)
            self.assertIsNone(self.client.power)
            await self.client.send(0, CLOCK)
            self.assertEqual(await self.read(), b'GL,0,0,0,21,55,10')
            self.assertFalse(self.client.power)
            await asyncio.sleep(.2)
            self.assertFalse(self.client.available)
            self.assertIsNone(self.client.power)

    async def test_preset_confirmed(self):
        await self.beat(0)
        with patch.object(client_module, 'COMMAND_INTERVAL', .05):
            task = asyncio.create_task(self.client.select_preset(3, 5, CLOCK))
            self.assertTrue((await self.read()).startswith(b'GL,0,5,'))
            await self.beat(1)
            self.assertTrue((await self.read()).startswith(b'GL,0,5,'))
            await self.beat(2)
            await task
            self.assertEqual(self.client.preset, 3)

    async def test_other_sender_ignored(self):
        other = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        other.bind(('127.0.0.3', 0))
        try:
            other.sendto(b'GL_ONL0', ('127.0.0.1', self.port))
            await asyncio.sleep(.04)
            self.assertFalse(self.client.available)
        finally:
            other.close()

    async def test_no_monitor(self):
        client = client_module.LampClient('127.0.0.2', self.port, False)
        try:
            await client.start()
            self.assertTrue(client.available)
            await client.send(1, CLOCK)
            self.assertEqual(await self.read(), b'GL,0,1,0,21,55,10')
        finally:
            client.close()


class ExtensionTests(unittest.TestCase):
    def test_extended_state(self):
        state = protocol.parse_extended(b'GL_HA,1,1,2,5,120,200,100,45,0,-3')
        self.assertEqual((state.power, state.preset, state.count, state.brightness, state.temperature), (True,2,5,120,-3))
        self.assertIsNone(protocol.parse_extended(b'GL_HA,1,1,2,5,999,200,100,45,0,-3'))
        self.assertIsNone(protocol.parse_extended(b'GL_HA,1,1,6,5,120,200,100,45,0,-3'))
        self.assertIsNone(protocol.parse_extended(b'GL_HA,2,1,2,5,120,200,100,45,0,-3'))
        self.assertIsNone(protocol.parse_extended(b'GL_HA,1,1,2,5,120,200,100,45,0,999').temperature)

    def test_commands(self):
        self.assertEqual(protocol.slave_brightness(100), b'GL,4,2,100')
        self.assertEqual(protocol.extended_packet('text', 'Hello 42!'), b'GL_HAC,text,HELLO 42!')
        self.assertEqual(protocol.extended_packet('temperature', -10), b'GL_HAC,temperature,-10')
        for command, value in [('brightness', 256), ('preset', 0), ('text','a,b'), ('text','Привет'), ('text','x'*49), ('temperature',81), ('other',1)]:
            with self.assertRaises(ValueError):
                protocol.extended_packet(command, value)

    def test_aliases(self):
        const = importlib.import_module('gyverlamp2.const')
        entry = types.SimpleNamespace(data={'preset_names':'Fire\nClock'}, options={'preset_names':'Fire\nFire'})
        self.assertEqual(const.preset_options(entry,3), ['1: Fire','2: Fire','3'])


class ExtensionTransportTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = TransportTests.asyncSetUp
    beat = TransportTests.beat
    read = TransportTests.read
    async def test_extended_actual_state(self):
        self.client.mode = 'extended'
        await self.beat(0)
        with self.assertRaises(OSError):
            await self.client.send_extended('power',1)
        async def state(power, bright):
            await self.loop.sock_sendto(self.peer, f'GL_HA,1,{power},1,5,{bright},200,100,0,0,999'.encode(), ('127.0.0.1',self.port))
            await asyncio.sleep(.03)
        await state(0,100)
        self.assertFalse(self.client.power)
        await self.client.send_extended('power',1)
        self.assertEqual(await self.read(),b'GL_HAC,power,1')
        self.assertFalse(self.client.power)  # not optimistic
        await state(1,100)
        self.assertTrue(self.client.power)
        await state(0,120)  # e.g. button/app
        self.assertFalse(self.client.power)
        self.assertEqual(self.client.brightness,120)

    async def test_slave_brightness(self):
        self.client.mode = 'slave'
        await self.beat(0)
        await self.client.set_brightness(80)
        self.assertEqual(await self.read(),b'GL,4,2,80')
        self.assertEqual(self.client.brightness,80)

class DiagnosticAndDebounceTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = TransportTests.asyncSetUp
    beat = TransportTests.beat
    read = TransportTests.read

    async def extended(self):
        self.client.mode = 'extended'
        await self.beat(0)
        self.client.datagram_received(b'GL_HA,1,1,1,5,120,200,100,45,0,999', ('127.0.0.2', self.port))

    async def test_latest_slider_value_only(self):
        await self.extended()
        with patch.object(client_module, 'SLIDER_DEBOUNCE', .08):
            self.client.queue_parameter('speed', 10)
            await asyncio.sleep(.03)
            self.client.queue_parameter('speed', 100)
            await asyncio.sleep(.03)
            self.client.queue_parameter('speed', 210)
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(self.loop.sock_recvfrom(self.peer, 128), .04)
            self.assertEqual(await self.read(), b'GL_HAC,speed,210')
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(self.loop.sock_recvfrom(self.peer, 128), .1)

    async def test_changed_preset_discards_pending_slider(self):
        await self.extended()
        with patch.object(client_module, 'SLIDER_DEBOUNCE', .05):
            self.client.queue_parameter('hue', 100)
            self.client.datagram_received(b'GL_HA,1,1,2,5,120,200,100,45,0,999', ('127.0.0.2', self.port))
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(self.loop.sock_recvfrom(self.peer, 128), .15)

    async def test_diagnostic(self):
        await self.extended()
        self.client.datagram_received(b'GL_DIAG,1,0.2.3,-65,123,1,2,15', ('127.0.0.2', self.port))
        d = self.client.diagnostic
        self.assertEqual((d.version, d.rssi, d.uptime, d.preset, d.effect, d.timer), ('0.2.3', -65, 123, 1, 2, 15))
        self.assertIsNone(protocol.parse_diagnostic(b'GL_DIAG,1,0.2.3,65,123,1,2,15'))
        self.assertEqual(protocol.extended_packet('color', 65535), b'GL_HAC,color,65535')
        self.assertEqual(protocol.extended_packet('timer', 0), b'GL_HAC,timer,0')
        with self.assertRaises(ValueError):
            protocol.extended_packet('timer', 1441)

    async def test_close_cancels_pending_slider(self):
        await self.extended()
        self.client.queue_parameter('brightness', 100)
        self.client.close()
        self.assertFalse(self.client._pending_parameters)


class AlertProtocolTests(unittest.TestCase):
    def test_profiles_and_packet(self):
        alerts = importlib.import_module('gyverlamp2.alerts')
        critical = alerts.get_profile({}, 1)
        self.assertEqual(alerts.alert_packet(1, 123, critical),
                         b'GL_ALERTC,1,1,1,0,16711680,204,10,0,1,123')
        self.assertEqual(alerts.alert_packet(1, 123, critical, test=True),
                         b'GL_ALERTC,1,1,1,0,16711680,204,10,5,1,123')
        self.assertEqual(alerts.alert_packet(1, 456), b'GL_ALERTC,1,0,1,456')
        self.assertEqual(alerts.parse_alert(b'GL_ALERT,1,1,123').profile, 1)
        for packet in (b'GL_ALERT,1,6,123', b'GL_ALERT,1,0,-1',
                       b'GL_ALERT,2,1,123', b'GL_ALERT,1,1,2147483648'):
            self.assertIsNone(alerts.parse_alert(packet))
        with self.assertRaises(ValueError):
            alerts.AlertProfile(3, 0xFF0000, 80, 20, 10, 1)


class AlertTransportTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = TransportTests.asyncSetUp
    beat = TransportTests.beat
    read = TransportTests.read

    async def ready(self):
        self.client.mode = 'extended'
        await self.beat(0)
        self.client.datagram_received(b'GL_HA,1,0,1,5,120,200,100,45,0,999', ('127.0.0.2', self.port))
        self.client.datagram_received(b'GL_ALERT,1,0,0', ('127.0.0.2', self.port))

    def ack(self, profile, packet):
        token = int(packet.decode().split(',')[-1])
        self.client.datagram_received(f'GL_ALERT,1,{profile},{token}'.encode(), ('127.0.0.2', self.port))

    async def test_start_ack_and_profile_scoped_stop(self):
        alerts = importlib.import_module('gyverlamp2.alerts')
        await self.ready()
        with patch.object(client_module, 'COMMAND_INTERVAL', .01):
            task = asyncio.create_task(self.client.send_alert(1, alerts.get_profile({}, 1)))
            packet = await self.read()
            self.assertTrue(packet.startswith(b'GL_ALERTC,1,1,1,'))
            self.ack(1, packet)
            await task
            self.assertFalse(self.client.power)
            self.assertEqual(self.client.alert.profile, 1)
            await self.client.send_alert(2)
            task = asyncio.create_task(self.client.send_alert(1))
            packet = await self.read()
            self.assertTrue(packet.startswith(b'GL_ALERTC,1,0,1,'))
            self.ack(0, packet)
            await task
            self.assertEqual(self.client.alert.profile, 0)

    async def test_test_refuses_active_alert_and_missing_preset(self):
        alerts = importlib.import_module('gyverlamp2.alerts')
        await self.ready()
        self.client.datagram_received(b'GL_ALERT,1,1,7', ('127.0.0.2', self.port))
        with self.assertRaises(OSError):
            await self.client.send_alert(2, alerts.get_profile({}, 2), test=True)
        with self.assertRaises(ValueError):
            await self.client.send_alert(5, alerts.AlertProfile(4, 0, 80, 5, 5, 6))

    async def test_retry_uses_same_token(self):
        alerts = importlib.import_module('gyverlamp2.alerts')
        await self.ready()
        task = asyncio.create_task(self.client.send_alert(1, alerts.get_profile({}, 1)))
        packet1 = await self.read()
        packet2 = await self.read()
        self.assertEqual(packet1, packet2)
        self.ack(1, packet2)
        await task


if __name__ == '__main__':
    unittest.main()
