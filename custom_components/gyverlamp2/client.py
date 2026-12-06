"""Asynchronous UDP transport with passive heartbeat and rate-limited controls."""
import asyncio
from collections.abc import Callable
from datetime import datetime
import logging
import socket

from .const import MODE_STOCK, MODE_SLAVE, MODE_EXTENDED
from .protocol import control_packet, parse_heartbeat, parse_extended, slave_brightness, extended_packet

_LOGGER = logging.getLogger(__name__)
HEARTBEAT_TIMEOUT = 15.0
COMMAND_INTERVAL = 0.65


class LampClient(asyncio.DatagramProtocol):
    def __init__(self, host: str, port: int, monitor: bool = True, mode: str = MODE_STOCK) -> None:
        self.host = host
        self.port = port
        self.monitor = monitor
        self.mode = mode
        self.extended = None
        self.brightness = None
        self.last_text = None
        self._extended_expiry = None
        self.loop = asyncio.get_running_loop()
        self.transport: asyncio.DatagramTransport | None = None
        self.online = asyncio.Event()
        self.preset: int | None = None
        self.power: bool | None = None  # last request only; never inferred from heartbeat
        self._callbacks: set[Callable[[], None]] = set()
        self._expiry: asyncio.TimerHandle | None = None
        self._lock = asyncio.Lock()
        self._changed = asyncio.Event()
        self._last_send = float("-inf")

    @property
    def available(self) -> bool:
        return self.transport is not None and (not self.monitor or self.online.is_set())

    def subscribe(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._callbacks.add(callback)
        return lambda: self._callbacks.discard(callback)

    def _notify(self) -> None:
        self._changed.set()
        for callback in tuple(self._callbacks):
            callback()

    async def start(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # Linux delivers LAN broadcasts to all matching SO_REUSEADDR sockets.
            # This allows multiple lamps in a group without SO_REUSEPORT.
            if self.monitor:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setblocking(False)
            sock.bind(("0.0.0.0", self.port if self.monitor else 0))
            transport, _ = await self.loop.create_datagram_endpoint(lambda: self, sock=sock)
            self.transport = transport
        except BaseException:
            sock.close()
            raise

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if not self.monitor or addr[0] != self.host:
            return
        if self.mode == MODE_EXTENDED:
            state = parse_extended(data)
            if state is not None:
                changed = self.extended != state
                self.extended = state
                self.preset, self.power, self.brightness = state.preset, state.power, state.brightness
                if self._extended_expiry:
                    self._extended_expiry.cancel()
                self._extended_expiry = self.loop.call_later(HEARTBEAT_TIMEOUT, self._expire_extended)
                if changed:
                    self._notify()
                return
        preset = parse_heartbeat(data)
        if preset is None:
            return
        changed = not self.online.is_set() or self.preset != preset
        self.preset = preset
        self.online.set()
        if self._expiry:
            self._expiry.cancel()
        self._expiry = self.loop.call_later(HEARTBEAT_TIMEOUT, self._mark_offline)
        if changed:
            self._notify()

    def _expire_extended(self):
        self._extended_expiry = None
        self.extended = None
        self.power = None
        self.brightness = None
        self._notify()

    def _mark_offline(self) -> None:
        self._expiry = None
        self.online.clear()
        self.power = None
        self.preset = None
        self.brightness = None
        self.extended = None
        if self._extended_expiry:
            self._extended_expiry.cancel()
            self._extended_expiry = None
        self._notify()

    def error_received(self, exc: Exception) -> None:
        _LOGGER.warning("UDP error for %s:%s: %s", self.host, self.port, exc)

    def connection_lost(self, exc: Exception | None) -> None:
        self.transport = None
        if self._expiry:
            self._expiry.cancel()
            self._expiry = None
        self.online.clear()
        self.power = None
        self.preset = None
        self.brightness = None
        self.extended = None
        if self._extended_expiry:
            self._extended_expiry.cancel()
            self._extended_expiry = None
        self._notify()

    async def send(self, command: int, clock: Callable[[], datetime]) -> None:
        async with self._lock:
            await self._send_locked(command, clock)

    async def _send_locked(self, command: int, clock: Callable[[], datetime]) -> None:
        await self._send_raw_locked(control_packet(command, clock()))
        if command in (0, 1) and self.mode != MODE_EXTENDED:
            self.power = bool(command)
            self._notify()

    async def _send_raw_locked(self, packet: bytes):
        remaining = COMMAND_INTERVAL - (self.loop.time() - self._last_send)
        if remaining > 0:
            await asyncio.sleep(remaining)
        if not self.available or self.transport is None:
            raise OSError("Lamp unavailable")
        self.transport.sendto(packet, (self.host, self.port))
        self._last_send = self.loop.time()

    async def set_brightness(self, value):
        if self.mode == MODE_EXTENDED:
            await self.send_extended("brightness", value)
        elif self.mode == MODE_SLAVE:
            async with self._lock:
                await self._send_raw_locked(slave_brightness(value))
                self.brightness = value
                self._notify()
        else:
            raise OSError("Brightness is not supported in stock mode")

    async def send_extended(self, command, value):
        async with self._lock:
            if self.mode != MODE_EXTENDED or self.extended is None:
                raise OSError("No extended firmware state received")
            await self._send_raw_locked(extended_packet(command, value))
            if command == "text":
                self.last_text = value.upper()
                self._notify()

    async def select_preset(self, target: int, count: int, clock: Callable[[], datetime]) -> None:
        # Avoid GL,0,6: stock firmware reuses its preset argument as weekday
        # when NTP is unavailable. Use confirmed next/previous steps instead.
        async with self._lock:
            if self.preset is None or not 1 <= self.preset <= count or not 1 <= target <= count:
                raise OSError("Preset unknown or configured preset count incorrect")
            forward = (target - self.preset) % count
            backward = (self.preset - target) % count
            direction = 1 if forward <= backward else -1
            for _ in range(min(forward, backward)):
                before = self.preset
                if before is None:
                    raise OSError("Lamp unavailable")
                expected = (before - 1 + direction) % count + 1
                self._changed.clear()
                await self._send_locked(5 if direction == 1 else 4, clock)
                deadline = self.loop.time() + 3.0
                while self.preset == before and self.available:
                    try:
                        await asyncio.wait_for(self._changed.wait(), max(0, deadline - self.loop.time()))
                    except TimeoutError as err:
                        raise OSError("No preset confirmation; check that lamp is on") from err
                    self._changed.clear()
                if self.preset != expected:
                    raise OSError("Unexpected preset; verify count and disable auto rotation during selection")

    def close(self) -> None:
        if self._extended_expiry:
            self._extended_expiry.cancel()
            self._extended_expiry = None
        if self._expiry:
            self._expiry.cancel()
            self._expiry = None
        if self.transport is not None:
            self.transport.close()
            self.transport = None
        self.online.clear()
