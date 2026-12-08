import importlib.util
from pathlib import Path
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer

spec = importlib.util.spec_from_file_location('bootstrap_ota', Path(__file__).resolve().parents[1] / 'firmware/bootstrap_ota.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class BootstrapTests(unittest.TestCase):
    def test_image_header(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / 'firmware.bin'
            p.write_bytes(b'\x00bad')
            with self.assertRaises(ValueError):
                mod.firmware_bytes(p)
            p.write_bytes(b'\xe9test')
            self.assertEqual(mod.firmware_bytes(p), b'\xe9test')

    def test_http_checks_and_payload(self):
        data = b'\xe9test'
        server = HTTPServer(('127.0.0.1', 0), mod.make_handler('127.0.0.1', data))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        headers = {'Host': mod.HOSTNAME, 'User-Agent': 'ESP8266-http-Update',
                   'x-ESP8266-mode': 'sketch', 'x-ESP8266-free-space': '10000',
                   'x-ESP8266-chip-size': '4194304'}
        def request(path, h):
            conn = HTTPConnection('127.0.0.1', server.server_port, timeout=3)
            try:
                conn.request('GET', path, headers=h)
                response = conn.getresponse()
                return response.status, response.read(), response.getheader('x-MD5')
            finally:
                conn.close()
        try:
            self.assertEqual(request('/other.bin', headers)[0], 404)
            self.assertEqual(request(mod.UPDATE_PATH, {})[0], 403)
            self.assertEqual(request(mod.UPDATE_PATH, {**headers, 'x-ESP8266-mode': 'spiffs'})[0], 403)
            self.assertEqual(request(mod.UPDATE_PATH, {**headers, 'x-ESP8266-free-space': '1'})[0], 413)
            self.assertEqual(request(mod.UPDATE_PATH, {**headers, 'x-ESP8266-chip-size': '1048576'})[0], 413)
            status, body, digest = request(mod.UPDATE_PATH, headers)
            self.assertEqual((status, body, digest), (200, data, mod.md5(data).hexdigest()))
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_probe_only(self):
        data = b'\xe9test'
        server = HTTPServer(('127.0.0.1', 0), mod.make_handler('127.0.0.1', data, probe_only=True))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        conn = HTTPConnection('127.0.0.1', server.server_port, timeout=3)
        try:
            conn.request('GET', mod.UPDATE_PATH, headers={
                'Host': mod.HOSTNAME, 'User-Agent': 'ESP8266-http-Update',
                'x-ESP8266-mode': 'sketch', 'x-ESP8266-free-space': '10000',
                'x-ESP8266-chip-size': '4194304', 'x-ESP8266-sketch-size': '5',
                'x-ESP8266-sketch-md5': mod.md5(data).hexdigest()})
            response = conn.getresponse()
            self.assertEqual(response.status, 304)
            self.assertEqual(response.read(), b'')
            self.assertIsNone(response.getheader('x-MD5'))
        finally:
            conn.close()
            server.shutdown()
            server.server_close()
            thread.join()
