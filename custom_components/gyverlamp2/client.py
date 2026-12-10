"""Asynchronous UDP transport with passive heartbeat and rate-limited controls."""
import asyncio
from collections.abc import Callable
from datetime import datetime
import logging
import socket
import secrets

from .alerts import parse_alert, alert_packet
from .const import MODE_STOCK, MODE_SLAVE, MODE_EXTENDED
from .protocol import control_packet, parse_heartbeat, parse_extended, slave_brightness, extended_packet, parse_diagnostic

_LOGGER = logging.getLogger(__name__)
HEARTBEAT_TIMEOUT = 15.0
COMMAND_INTERVAL = 0.65
SLIDER_DEBOUNCE = 1.0


class LampClient(asyncio.DatagramProtocol):
    def __init__(self, host: str, port: int, monitor: bool = True, mode: str = MODE_STOCK) -> None:
        self.host = host
        self.port = port
        self.monitor = monitor
        self.mode = mode
        self.extended = None
        self.diagnostic = None
        self.alert = None
        self._alert_expiry = None
        self._diagnostic_expiry = None
        self._pending_parameters = {}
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
            alert = parse_alert(data)
            if alert is not None:
                changed = alert != self.alert
                self.alert = alert
                if self._alert_expiry:
                    self._alert_expiry.cancel()
                self._alert_expiry = self.loop.call_later(HEARTBEAT_TIMEOUT, self._expire_alert)
                if changed:
                    self._notify()
                return
            diagnostic = parse_diagnostic(data)
            if diagnostic is not None:
                changed = diagnostic != self.diagnostic
                self.diagnostic = diagnostic
                if self._diagnostic_expiry:
                    self._diagnostic_expiry.cancel()
                self._diagnostic_expiry = self.loop.call_later(HEARTBEAT_TIMEOUT, self._expire_diagnostic)
                if changed:
                    self._notify()
                return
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

    def _expire_alert(self):
        self._alert_expiry = None
        self.alert = None
        self._notify()

    def _clear_alert(self):
        if self._alert_expiry:
            self._alert_expiry.cancel()
            self._alert_expiry = None
        self.alert = None

    def _expire_diagnostic(self):
        self._diagnostic_expiry = None
        self.diagnostic = None
        self._notify()

    def _clear_diagnostic(self):
        if self._diagnostic_expiry:
            self._diagnostic_expiry.cancel()
            self._diagnostic_expiry = None
        self.diagnostic = None

    def _expire_extended(self):
        self._extended_expiry = None
        self.extended = None
        self._clear_diagnostic()
        self._clear_alert()
        self.cancel_parameters()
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
        self._clear_diagnostic()
        self._clear_alert()
        self.cancel_parameters()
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
        self._clear_diagnostic()
        self._clear_alert()
        self.cancel_parameters()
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

    async def _send_raw_locked(self, packet: bytes, *, preset=None, effect=None):
        remaining = COMMAND_INTERVAL - (self.loop.time() - self._last_send)
        if remaining > 0:
            await asyncio.sleep(remaining)
        if not self.available or self.transport is None:
            raise OSError("Lamp unavailable")
        if preset is not None and (self.extended is None or self.extended.preset != preset):
            raise OSError("Preset changed before queued command")
        if effect is not None and (self.diagnostic is None or self.diagnostic.effect != effect
                                   or self.diagnostic.preset != preset):
            raise OSError("Effect changed before queued command")
        self.transport.sendto(packet, (self.host, self.port))
        self._last_send = self.loop.time()

    def cancel_parameters(self):
        for task in self._pending_parameters.values():
            task.cancel()
        self._pending_parameters.clear()

    def queue_parameter(self, command, value):
        """Debounce each slider; keep only its latest value."""
        if command not in ("brightness", "speed", "scale", "hue", "color"):
            raise ValueError("Not a slider parameter")
        if not self.available:
            raise OSError("Lamp unavailable")
        if self.mode == MODE_EXTENDED and self.extended is not None:
            packet = extended_packet(command, value)
            preset = self.extended.preset if command != "brightness" else None
            effect = 2 if command == "color" else None
            if effect is not None and (self.diagnostic is None or self.diagnostic.effect != effect
                                       or self.diagnostic.preset != preset):
                raise OSError("Select a preset using the Color effect")
        elif self.mode == MODE_SLAVE and command == "brightness":
            packet = slave_brightness(value)
            preset = effect = None
        else:
            raise OSError("No compatible firmware state received")
        conflicts = {"color": ("color", "hue", "scale"), "hue": ("hue", "color"), "scale": ("scale", "color")}
        for key in conflicts.get(command, (command,)):
            old = self._pending_parameters.pop(key, None)
            if old:
                old.cancel()

        async def send_latest():
            try:
                await asyncio.sleep(SLIDER_DEBOUNCE)
                async with self._lock:
                    if self.mode == MODE_EXTENDED and self.extended is None:
                        return
                    await self._send_raw_locked(packet, preset=preset, effect=effect)
                    if self.mode == MODE_SLAVE:
                        self.brightness = value
                        self._notify()
            except asyncio.CancelledError:
                raise
            except OSError as err:
                _LOGGER.warning("Queued %s not sent to %s: %s", command, self.host, err)
            finally:
                if self._pending_parameters.get(command) is asyncio.current_task():
                    self._pending_parameters.pop(command, None)

        self._pending_parameters[command] = self.loop.create_task(send_latest())

    async def send_alert(self, profile, config=None, *, test=False):
        """One local command, retry the same token until acknowledged."""
        async with self._lock:
            if self.mode != MODE_EXTENDED or self.extended is None or self.alert is None:
                raise OSError("Alert mode requires firmware 0.3.0")
            if test and self.alert.profile:
                raise OSError("Stop the active alert before testing")
            if config is not None and config.effect == 4 and config.preset > self.extended.count:
                raise ValueError("Alert preset no longer exists")
            if config is None and self.alert.profile != profile:
                return
            token = secrets.randbelow(2147483647) + 1
            if token == self.alert.token:
                token = token % 2147483647 + 1
            packet = alert_packet(profile, token, config, test=test)
            for _ in range(3):
                await self._send_raw_locked(packet)
                deadline = self.loop.time() + 1.5
                while self.alert is not None and self.available:
                    if self.alert.token == token:
                        if config is None or self.alert.profile == profile:
                            return
                        raise OSError("Alert was cancelled or replaced")
                    self._changed.clear()
                    try:
                        await asyncio.wait_for(self._changed.wait(), max(0, deadline - self.loop.time()))
                    except TimeoutError:
                        break
                if not self.available or self.alert is None:
                    break
            raise OSError("No alert acknowledgement; check lamp state before retrying")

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
        self.cancel_parameters()
        self._clear_diagnostic()
        self._clear_alert()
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
