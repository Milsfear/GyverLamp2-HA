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

if __name__ == '__main__':
    unittest.main()
