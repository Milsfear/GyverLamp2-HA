DOMAIN = "gyverlamp2"
DEFAULT_PORT = 61197
DEFAULT_NAME = "GyverLamp2"
CONF_MONITOR = "monitor_heartbeat"
CONF_PRESET_COUNT = "preset_count"
MAX_PRESETS = 40
CONF_PRESET_NAMES = "preset_names"
CONF_MODE = "control_mode"
MODE_STOCK = "stock"
MODE_SLAVE = "slave"
MODE_EXTENDED = "extended"


def settings(entry):
    return {**entry.data, **entry.options}


def preset_options(entry, count):
    names = settings(entry).get(CONF_PRESET_NAMES, "").splitlines()
    return [f"{n}: {names[n-1].strip()}" if n <= len(names) and names[n-1].strip() else str(n)
            for n in range(1, count + 1)]
