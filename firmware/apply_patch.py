"""Apply the optional extension to a COPY of the original v0.23b sketch folder."""
import argparse
from pathlib import Path
import re
import shutil


def replace_once(text, pattern, replacement):
    result, count = re.subn(pattern, replacement, text)
    if count != 1:
        raise ValueError(f"Expected exactly one upstream anchor, got {count}: {pattern}")
    return result


def patch(directory):
    directory = Path(directory)
    main = (directory / 'GyverLamp2.ino').read_text(encoding='utf-8-sig')
    if not re.search(r'#define\s+GL_VERSION\s+23\b', main):
        raise ValueError('Only upstream GL_VERSION 23 is supported')
    if (directory / 'ha_extension.ino').exists():
        raise ValueError('Extension already present')
    changes = {}
    def change(filename, pattern, replacement):
        text = changes.get(filename)
        if text is None:
            text = (directory / filename).read_text(encoding='utf-8-sig')
        changes[filename] = replace_once(text, pattern, replacement)
    change('parsing.ino', r'(buf\[n\]\s*=\s*NULL\s*;)', r'\1\n    if (haHandlePacket(buf)) return;')
    change('0_func.ino', r'(void iAmOnline\(\)\s*\{[^}]*?sendUDP\(reply\);)', r'\1\n    haSendState();')
    change('effects.ino', r'(FastLED\.setBrightness\(thisBright\);)', r'\1\n  if (haDrawMessage()) { FastLED.show(); return; }')
    change('effects.ino', r'(case 11:\s*//[^\n]*\n\s*)break;', r'\1haDrawWeather();\n      break;')
    # All anchors were verified before touching files. Keep the original in a sibling backup.
    backup = directory.with_name(directory.name + '-before-ha')
    if backup.exists():
        raise ValueError(f'Backup already exists: {backup}')
    shutil.copytree(directory, backup)
    for filename, text in changes.items():
        (directory/filename).write_text(text, encoding='utf-8')
    shutil.copyfile(Path(__file__).with_name('ha_extension.ino'), directory/'ha_extension.ino')
    return backup


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sketch_folder', type=Path)
    args = parser.parse_args()
    print('Patched. Original backup:', patch(args.sketch_folder))
