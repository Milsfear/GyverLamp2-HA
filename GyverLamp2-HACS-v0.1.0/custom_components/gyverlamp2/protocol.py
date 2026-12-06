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
