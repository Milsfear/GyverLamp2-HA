import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('upgrade_extension', Path(__file__).resolve().parents[1] / 'firmware/upgrade_extension.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class UpgradeTests(unittest.TestCase):
    def make_sketch(self, root, version):
        folder = Path(root) / 'GyverLamp2'
        folder.mkdir()
        files = {'ha_extension.ino': 'old extension', 'ha_web_ota.ino': 'Extension ' + version,
                 'ha_ota_config.h': 'private config', 'GyverLamp2.ino': 'haWebOtaSetup(); haWebOtaLoop(); ESP8266WebServer server(80);',
                 'parsing.ino': 'haHandlePacket(buf)', '0_func.ino': 'haSendState();',
                 'effects.ino': 'void effectsRoutine() {\n  static byte prevEff = 255;\n  if (!effTmr.isReady()) return;\n  FastLED.setBrightness(thisBright);\n  if (prevEff != CUR_PRES.effect) {\n  }\n  switch (CUR_PRES.effect) {\n    case 11: // Weather\n      break;\n  }\n}\n',
                 'button.ino': 'void button() {\n  if (btn.isClick()) {\n    btnClicks++;\n  }\n  if (btnClicks > 0 && millis() - tmr > CLICKS_TOUT) {\n  }\n}\n'}
        for name, content in files.items():
            (folder / name).write_text(content)
        return folder, files

    def test_preserves_local_header_and_hooks(self):
        for version in ('0.2.2', '0.2.3'):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as root:
                folder, files = self.make_sketch(root, version)
                backup = mod.upgrade(folder)
                for name in (*mod.TABS, *mod.HOOK_FILES):
                    self.assertEqual((backup / name).read_text(), files[name])
                for name in ('ha_ota_config.h', 'GyverLamp2.ino', 'parsing.ino', '0_func.ino'):
                    self.assertEqual((folder / name).read_text(), files[name])
                self.assertIn('Extension 0.3.0', (folder / 'ha_web_ota.ino').read_text())
                self.assertIn('haRenderAlert()', (folder / 'effects.ino').read_text())
                self.assertIn('haConsumeAlertClick()', (folder / 'button.ino').read_text())
                self.assertIsNone(mod.upgrade(folder))

    def test_invalid_hook_does_not_change_sketch(self):
        with tempfile.TemporaryDirectory() as root:
            folder, files = self.make_sketch(root, '0.2.3')
            (folder / 'button.ino').write_text('unexpected')
            with self.assertRaises(ValueError):
                mod.upgrade(folder)
            self.assertEqual((folder / 'ha_extension.ino').read_text(), files['ha_extension.ino'])
            self.assertEqual((folder / 'effects.ino').read_text(), files['effects.ino'])
