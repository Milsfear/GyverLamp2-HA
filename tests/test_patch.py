import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('apply_patch', Path(__file__).resolve().parents[1] / 'firmware/apply_patch.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class PatchTests(unittest.TestCase):
    def make_sketch(self, root):
        folder = Path(root) / 'GyverLamp2'; folder.mkdir()
        for name, data in {
            'GyverLamp2.ino':'#define GL_VERSION 23\nWiFiServer server(80);\nvoid setup() { startWiFi(); }\nvoid loop() { parsing(); }\n',
            'parsing.ino':'void parsing() {\n  buf[n] = NULL;\n  switch (x) { case 12: if (gotNTP) { ESPhttpUpdate.update(client, OTA); } break; }\n}\n',
            '0_func.ino':'void iAmOnline() {\n if (onlineTmr.isReady()) {\n  sendUDP(reply);\n }\n}\n',
            'effects.ino':'FastLED.setBrightness(thisBright);\ncase 11: // Weather\n  break;\n',
        }.items():
            (folder/name).write_text(data)
        return folder

    def test_patch_and_backup(self):
        with tempfile.TemporaryDirectory() as root:
            folder = self.make_sketch(root)
            backup = mod.patch(folder)
            self.assertIn('haHandlePacket', (folder/'parsing.ino').read_text())
            self.assertIn('haWebOtaSetup();', (folder/'GyverLamp2.ino').read_text())
            self.assertIn('haWebOtaLoop();', (folder/'GyverLamp2.ino').read_text())
            self.assertIn('ESP8266WebServer server(80);', (folder/'GyverLamp2.ino').read_text())
            self.assertNotIn('ESPhttpUpdate.update(client, OTA)', (folder/'parsing.ino').read_text())
            self.assertIn('HA_OTA_PASSWORD', (folder/'ha_ota_config.h').read_text())
            self.assertTrue((folder/'ha_web_ota.ino').exists())
            self.assertFalse((backup/'ha_ota_config.h').exists())
            self.assertIn('haSendState', (folder/'0_func.ino').read_text())
            self.assertIn('haDrawWeather', (folder/'effects.ino').read_text())
            self.assertIn('haDrawMessage', (folder/'effects.ino').read_text())
            self.assertNotIn('haDrawWeather', (backup/'effects.ino').read_text())
            with self.assertRaises(ValueError): mod.patch(folder)

    def test_invalid_anchor_no_writes(self):
        with tempfile.TemporaryDirectory() as root:
            folder = self.make_sketch(root)
            (folder/'effects.ino').write_text('unexpected')
            original = (folder/'parsing.ino').read_text()
            with self.assertRaises(ValueError): mod.patch(folder)
            self.assertEqual((folder/'parsing.ino').read_text(), original)
            self.assertFalse((folder/'ha_extension.ino').exists())
