"""Upgrade an already patched 0.2.2 sketch without changing its local settings."""
import argparse
from pathlib import Path
import shutil

TABS = ("ha_extension.ino", "ha_web_ota.ino")


def upgrade(folder):
    folder = Path(folder)
    source = Path(__file__).parent
    for name in (*TABS, "ha_ota_config.h"):
        if not (folder / name).is_file():
            raise ValueError(f"Missing {name}; use apply_patch.py for a clean sketch")
    # Check all required hooks before touching the local sketch.
    for name, hooks in {
        "GyverLamp2.ino": ("haWebOtaSetup();", "haWebOtaLoop();", "ESP8266WebServer server(80)"),
        "parsing.ino": ("haHandlePacket(buf)",),
        "0_func.ino": ("haSendState();",),
    }.items():
        contents = (folder / name).read_text(encoding="utf-8-sig")
        if not all(hook in contents for hook in hooks):
            raise ValueError(f"Missing extension hook in {name}")
    new = {name: (source / name).read_bytes() for name in TABS}
    if all((folder / name).read_bytes() == new[name] for name in TABS):
        return None
    if "Extension 0.2.2" not in (folder / "ha_web_ota.ino").read_text(encoding="utf-8-sig"):
        raise ValueError("Expected the 0.2.2 extension; inspect the local tabs before upgrading")
    backup = folder.with_name(folder.name + "-ha-tabs-0.2.2")
    backup.mkdir(exist_ok=False)
    for name in TABS:
        shutil.copy2(folder / name, backup / name)
    try:
        for name in TABS:
            (folder / name).write_bytes(new[name])
    except BaseException:
        for name in TABS:
            shutil.copy2(backup / name, folder / name)
        raise
    return backup


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sketch_folder", type=Path)
    result = upgrade(parser.parse_args().sketch_folder)
    print("Already up to date" if result is None else f"Updated extension tabs; backup: {result}")
