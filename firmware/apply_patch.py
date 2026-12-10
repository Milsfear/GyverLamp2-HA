"""Apply HA and password-protected Web OTA to a COPY of the original v0.23b sketch."""
import argparse
from pathlib import Path
import re
import secrets
import shutil


def replace_once(text, pattern, replacement):
    result, count = re.subn(pattern, replacement, text)
    if count != 1:
        raise ValueError(f"Expected exactly one upstream anchor, got {count}: {pattern}")
    return result


def patch_alert_hooks(effects, button):
    """Split the stock renderer at its side-effect-free drawing section."""
    effects = replace_once(effects, r"(void effectsRoutine\(\) \{)",
        r"bool haRenderAlert();\nvoid haRenderEffect(int thisLength, byte thisScale, byte thisBright);\n\1")
    effects = replace_once(effects, r"  static byte prevEff = 255;\s*\n", "")
    effects = replace_once(effects, r"(if \(!effTmr\.isReady\(\)\) return;)", r"\1\n  if (haRenderAlert()) return;")
    effects = replace_once(effects, r"(  if \(prevEff != CUR_PRES\.effect\) \{)",
        r"  haRenderEffect(thisLength, thisScale, thisBright);\n}\n\n"
        r"void haRenderEffect(int thisLength, byte thisScale, byte thisBright) {\n"
        r"  static byte prevEff = 255;\n\1")
    button = replace_once(button, r"(void button\(\) \{)",
        r"bool haAlertIsActive();\nbool haConsumeAlertClick();\n\1")
    button = replace_once(button, r"(if \(btn\.isClick\(\)\) \{)",
        r"\1\n    if (haConsumeAlertClick()) { btnClicks = 0; return; }")
    button = replace_once(button, r"(  if \(btnClicks > 0 && millis\(\) - tmr > CLICKS_TOUT\) \{)",
        r"  if (haAlertIsActive()) { btnClicks = 0; return; }\n\1")
    return effects, button


def patch(directory):
    directory = Path(directory)
    main = (directory / 'GyverLamp2.ino').read_text(encoding='utf-8-sig')
    if not re.search(r'#define\s+GL_VERSION\s+23\b', main):
        raise ValueError('Only upstream GL_VERSION 23 is supported')
    additions = ('ha_extension.ino', 'ha_web_ota.ino', 'ha_ota_config.h')
    if any((directory / name).exists() for name in additions):
        raise ValueError('Extension already present; start from a clean working sketch')
    changes = {}

    def change(filename, pattern, replacement):
        text = changes.get(filename)
        if text is None:
            text = (directory / filename).read_text(encoding='utf-8-sig')
        changes[filename] = replace_once(text, pattern, replacement)

    change('GyverLamp2.ino', r'WiFiServer\s+server\s*\(\s*80\s*\)\s*;',
           '#include <ESP8266WebServer.h>\n#include <ESP8266HTTPUpdateServer.h>\n'
           '#include "ha_ota_config.h"\nESP8266WebServer server(80);')
    change('GyverLamp2.ino', r'(\bstartWiFi\(\)\s*;)', r'haWebOtaSetup();\n  \1')
    change('GyverLamp2.ino', r'(\bparsing\(\)\s*;)', r'\1\n  haWebOtaLoop();')
    change('parsing.ino', r'(buf\[n\]\s*=\s*NULL\s*;)', r'\1\n    if (haHandlePacket(buf)) return;')
    # Protect the custom firmware from being replaced by the upstream app's OTA button.
    change('parsing.ino',
           r'case 12:\s*if\s*\(gotNTP\)\s*\{[\s\S]*?ESPhttpUpdate\.update\(client,\s*OTA\);\s*\}\s*break;',
           'case 12: DEBUGLN("Use local Web OTA /update"); break;')
    change('0_func.ino', r'(void iAmOnline\(\)\s*\{[^}]*?sendUDP\(reply\);)', r'\1\n    haSendState();')
    change('effects.ino', r'(FastLED\.setBrightness\(thisBright\);)', r'\1\n  if (haDrawMessage()) { FastLED.show(); return; }')
    change('effects.ino', r'(case 11:\s*//[^\n]*\n\s*)break;', r'\1haDrawWeather();\n      break;')

    effects, button = patch_alert_hooks(changes["effects.ino"], (directory / "button.ino").read_text(encoding="utf-8-sig"))
    changes["effects.ino"] = effects
    changes["button.ino"] = button

    # Verify all anchors and source files before touching the working copy.
    source = Path(__file__).parent
    extra = {name: (source / name).read_bytes() for name in additions[:2]}
    backup = directory.with_name(directory.name + '-before-ha')
    if backup.exists():
        raise ValueError(f'Backup already exists: {backup}')
    password = secrets.token_urlsafe(24)
    credentials = ('#pragma once\n#define HA_OTA_USERNAME "admin"\n'
                   f'#define HA_OTA_PASSWORD "{password}"\n')
    shutil.copytree(directory, backup)
    for filename, contents in changes.items():
        (directory / filename).write_text(contents, encoding='utf-8')
    for name, contents in extra.items():
        (directory / name).write_bytes(contents)
    (directory / 'ha_ota_config.h').write_text(credentials, encoding='utf-8')
    return backup


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sketch_folder', type=Path)
    args = parser.parse_args()
    print('Patched. Original backup:', patch(args.sketch_folder))
    print('Web OTA username: admin')
    print('Web OTA password: see the local ha_ota_config.h (keep private).')
