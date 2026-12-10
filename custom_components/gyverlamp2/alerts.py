"""Alert profiles and wire format; no Home Assistant dependencies."""
from dataclasses import dataclass
import re

PROFILE_KEYS = ("critical", "warning", "info", "success", "custom")
EFFECTS = ("blink", "pulse", "solid", "double", "preset")
DEFAULTS = (
    (0, 0xFF0000, 80, 10, 0, 1),
    (1, 0xFF8000, 70, 5, 30, 1),
    (1, 0x0080FF, 60, 5, 10, 1),
    (3, 0x00FF00, 70, 5, 5, 1),
    (4, 0xFFFFFF, 70, 5, 10, 1),
)


@dataclass(frozen=True)
class AlertProfile:
    effect: int
    rgb: int
    brightness: int  # percent
    rate: int        # tenths of Hz
    duration: int    # seconds, zero = until stopped
    preset: int      # one-based

    def __post_init__(self):
        if not all(type(v) is int and lo <= v <= hi for v, lo, hi in (
            (self.effect, 0, 4), (self.rgb, 0, 0xFFFFFF),
            (self.brightness, 1, 100), (self.rate, 2, 20),
            (self.duration, 0, 600), (self.preset, 1, 40),
        )):
            raise ValueError("Invalid alert profile")
        if self.effect == 3 and self.rate > 10:
            raise ValueError("Double flash rate must not exceed 1 Hz")

    def as_dict(self):
        return dict(effect=self.effect, rgb=self.rgb, brightness=self.brightness,
                    rate=self.rate, duration=self.duration, preset=self.preset)


def get_profile(options, profile):
    if not 1 <= profile <= len(PROFILE_KEYS):
        raise ValueError("Unknown alert profile")
    saved = options.get("alert_profiles", {}).get(PROFILE_KEYS[profile - 1])
    if saved is not None:
        return AlertProfile(**saved)
    return AlertProfile(*DEFAULTS[profile - 1])


@dataclass(frozen=True)
class AlertState:
    profile: int  # zero means inactive
    token: int


def parse_alert(packet):
    try:
        f = packet.decode("ascii").rstrip("\x00").split(",")
        if len(f) != 4 or f[:2] != ["GL_ALERT", "1"]:
            return None
        if not all(re.fullmatch(r"[0-9]{1,10}", x) for x in f[2:]):
            return None
        profile, token = map(int, f[2:])
        if not 0 <= profile <= 5 or not 0 <= token <= 2147483647:
            return None
        return AlertState(profile, token)
    except (ValueError, UnicodeError):
        return None


def alert_packet(profile, token, config=None, *, test=False):
    if type(profile) is not int or not 1 <= profile <= 5:
        raise ValueError("Invalid profile")
    if type(token) is not int or not 1 <= token <= 2147483647:
        raise ValueError("Invalid request token")
    if config is None:
        if test:
            raise ValueError("Test requires a profile")
        return f"GL_ALERTC,1,0,{profile},{token}".encode("ascii")
    duration = 5 if test else config.duration
    brightness = max(1, round(config.brightness * 255 / 100))
    return (f"GL_ALERTC,1,1,{profile},{config.effect},{config.rgb},{brightness},"
            f"{config.rate},{duration},{config.preset},{token}").encode("ascii")
