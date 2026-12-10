"""Upgrade a patched 0.2.2/0.2.3 sketch, retaining its local settings."""
import argparse
from pathlib import Path
import shutil
import sys

# Also work when loaded directly by unit tests.
sys.path.insert(0, str(Path(__file__).parent))
from apply_patch import patch_alert_hooks

TABS = ("ha_extension.ino", "ha_web_ota.ino")
HOOK_FILES = ("effects.ino", "button.ino")


def upgrade(folder):
    folder = Path(folder)
    source = Path(__file__).parent
    for name in (*TABS, *HOOK_FILES, "ha_ota_config.h"):
        if not (folder / name).is_file():
            raise ValueError(f"Missing {name}; use apply_patch.py for a clean sketch")
    for name, hooks in {
        "GyverLamp2.ino": ("haWebOtaSetup();", "haWebOtaLoop();", "ESP8266WebServer server(80)"),
        "parsing.ino": ("haHandlePacket(buf)",),
        "0_func.ino": ("haSendState();",),
    }.items():
        contents = (folder / name).read_text(encoding="utf-8-sig")
        if not all(hook in contents for hook in hooks):
            raise ValueError(f"Missing extension hook in {name}")
    new = {name: (source / name).read_bytes() for name in TABS}
    old = (folder / "ha_web_ota.ino").read_text(encoding="utf-8-sig")
    effects, button = [(folder / name).read_text(encoding="utf-8-sig") for name in HOOK_FILES]
    if all((folder / name).read_bytes() == new[name] for name in TABS):
        if "haRenderAlert()" not in effects or "haConsumeAlertClick()" not in button:
            raise ValueError("Missing alert hooks; restore the backup before upgrading")
        return None
    version = next((v for v in ("0.2.2", "0.2.3") if f"Extension {v}" in old), None)
    if version is None:
        raise ValueError("Expected extension 0.2.2 or 0.2.3; inspect the local tabs")
    effects, button = patch_alert_hooks(effects, button)
    new["effects.ino"] = effects.encode("utf-8")
    new["button.ino"] = button.encode("utf-8")
    backup = folder.with_name(folder.name + "-ha-tabs-" + version + "-before-0.3.0")
    backup.mkdir(exist_ok=False)
    for name in new:
        shutil.copy2(folder / name, backup / name)
    try:
        for name, data in new.items():
            (folder / name).write_bytes(data)
    except BaseException:
        for name in new:
            shutil.copy2(backup / name, folder / name)
        raise
    return backup


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sketch_folder", type=Path)
    result = upgrade(parser.parse_args().sketch_folder)
    print("Already up to date" if result is None else f"Updated extension and alert hooks; backup: {result}")
