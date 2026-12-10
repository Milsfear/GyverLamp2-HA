"""Local UDP protocol for AlexGyver GyverLamp2 v0.23b (not GyverLamp v1)."""
from datetime import datetime
import re

_HEARTBEAT = re.compile(rb"GL_ONL([0-9]{1,2})\x00?")


def parse_heartbeat(packet: bytes) -> int | None:
    """Return the one-based active preset, or None for unrelated packets."""
    match = _HEARTBEAT.fullmatch(packet)
    if match is None:
        return None
    index = int(match.group(1))
    return index + 1 if 0 <= index < 40 else None


def control_packet(command: int, now: datetime) -> bytes:
    """Encode supported controls, including current local time."""
    if command not in (0, 1, 4, 5):
        raise ValueError("Unsupported control command")
    day = (now.weekday() + 1) % 7  # firmware: Sunday=0
    return f"GL,0,{command},{day},{now.hour},{now.minute},{now.second}".encode("ascii")


from dataclasses import dataclass

@dataclass(frozen=True)
class ExtendedState:
    power: bool
    preset: int
    count: int
    brightness: int
    speed: int
    scale: int
    hue: int
    rotation: bool
    temperature: int | None


def parse_extended(packet: bytes) -> ExtendedState | None:
    try:
        fields = packet.decode("ascii").rstrip("\x00").split(",")
        if len(fields) != 11 or fields[:2] != ["GL_HA", "1"]:
            return None
        power, preset, count, bright, speed, scale, hue, rotation, temp = map(int, fields[2:])
        if not (power in (0, 1) and rotation in (0, 1) and 1 <= preset <= count <= 40
                and all(0 <= v <= 255 for v in (bright, speed, scale, hue))
                and (temp == 999 or -80 <= temp <= 80)):
            return None
        return ExtendedState(bool(power), preset, count, bright, speed, scale, hue, bool(rotation), None if temp == 999 else temp)
    except (ValueError, UnicodeError):
        return None


def slave_brightness(value: int) -> bytes:
    if not 1 <= value <= 255:
        raise ValueError("Brightness must be 1–255")
    return f"GL,4,2,{value}".encode("ascii")


def extended_packet(command: str, value: int | str) -> bytes:
    bounds = {"power": (0, 1), "preset": (1, 40), "brightness": (1, 255),
              "speed": (0, 255), "scale": (0, 255), "hue": (0, 255),
              "rotation": (0, 1), "temperature": (-80, 80), "timer": (0, 1440), "restart": (1, 1), "color": (0, 65535)}
    if command == "text":
        if not isinstance(value, str) or not re.fullmatch(r"[A-Z0-9 .:+!?/_-]{1,48}", value.upper(), flags=re.ASCII) or not value.isascii():
            raise ValueError("Text: 1–48 ASCII letters, digits or supported punctuation")
        value = value.upper()
    elif command not in bounds or not isinstance(value, int) or not bounds[command][0] <= value <= bounds[command][1]:
        raise ValueError("Invalid extension command or value")
    return f"GL_HAC,{command},{value}".encode("ascii")


@dataclass(frozen=True)
class DiagnosticState:
    version: str
    rssi: int
    uptime: int
    preset: int
    effect: int
    timer: int


def parse_diagnostic(packet: bytes) -> DiagnosticState | None:
    try:
        f = packet.decode("ascii").rstrip("\x00").split(",")
        if len(f) != 8 or f[:2] != ["GL_DIAG", "1"]:
            return None
        rssi, uptime, preset, effect, timer = map(int, f[3:])
        if not (re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", f[2]) and -127 <= rssi <= 0
                and 0 <= uptime <= 4294967295 and 1 <= preset <= 40
                and 0 <= effect <= 255 and 0 <= timer <= 1440):
            return None
        return DiagnosticState(f[2], rssi, uptime, preset, effect, timer)
    except (ValueError, UnicodeError):
        return None
