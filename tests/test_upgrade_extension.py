import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('upgrade_extension', Path(__file__).resolve().parents[1] / 'firmware/upgrade_extension.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class UpgradeTests(unittest.TestCase):
    def test_preserves_local_header_and_hooks(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / 'GyverLamp2'
            folder.mkdir()
            files = {'ha_extension.ino': 'old extension', 'ha_web_ota.ino': 'Extension 0.2.2',
                     'ha_ota_config.h': 'private config', 'GyverLamp2.ino': 'haWebOtaSetup(); haWebOtaLoop(); ESP8266WebServer server(80);',
                     'parsing.ino': 'haHandlePacket(buf)', '0_func.ino': 'haSendState();'}
            for name, content in files.items():
                (folder / name).write_text(content)
            backup = mod.upgrade(folder)
            self.assertEqual((backup / 'ha_extension.ino').read_text(), 'old extension')
            for name in ('ha_ota_config.h', 'GyverLamp2.ino', 'parsing.ino', '0_func.ino'):
                self.assertEqual((folder / name).read_text(), files[name])
            self.assertIn('Extension 0.2.3', (folder / 'ha_web_ota.ino').read_text())
            self.assertIsNone(mod.upgrade(folder))
