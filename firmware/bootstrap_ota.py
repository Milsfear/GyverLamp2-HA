"""Serve ONE locally compiled ESP8266 sketch for a one-time stock OTA migration.

Only the explicitly selected lamp IP and stock firmware update path are accepted.
This does not change DNS, send UDP commands or flash anything by itself.
Remove the temporary DNS rewrite and firewall exception immediately after use.
"""
import argparse
from hashlib import md5, sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from ipaddress import IPv4Address
from pathlib import Path

HOSTNAME = "ota.alexgyver.ru"
UPDATE_PATH = "/GL2_latest.bin"


def firmware_bytes(path):
    data = Path(path).read_bytes()
    if not data or data[0] != 0xE9 or len(data) >= 0x400000:
        raise ValueError("Expected a compiled ESP8266 sketch .bin (not a flash dump)")
    return data


def make_handler(lamp_ip, data, probe_only=False):
    digest = md5(data).hexdigest()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.client_address[0] != lamp_ip or self.path != UPDATE_PATH:
                self.send_error(404)
                return
            if (self.headers.get("Host", "").split(":")[0].lower() != HOSTNAME
                    or self.headers.get("User-Agent") != "ESP8266-http-Update"
                    or self.headers.get("x-ESP8266-mode", "sketch") != "sketch"):
                self.send_error(403)
                return
            try:
                free = int(self.headers["x-ESP8266-free-space"])
                chip_size = int(self.headers["x-ESP8266-chip-size"])
            except (TypeError, ValueError):
                self.send_error(400, "Missing OTA size headers")
                return
            current_md5 = self.headers.get("x-ESP8266-sketch-md5", "").lower()
            print("ESP8266 OTA request:", flush=True)
            for name in ("x-ESP8266-sketch-size", "x-ESP8266-sketch-md5",
                         "x-ESP8266-sdk-version", "x-ESP8266-version",
                         "x-ESP8266-chip-size", "x-ESP8266-free-space"):
                print(f"  {name}: {self.headers.get(name, '(not supplied)')}", flush=True)
            print(f"  Local binary MD5: {digest}", flush=True)
            print(f"  Local binary size: {len(data)}", flush=True)
            if current_md5:
                print(f"  MD5 match: {current_md5 == digest}", flush=True)
            if probe_only:
                self.send_response(304)
                self.send_header("Connection", "close")
                self.end_headers()
                print("Probe only: HTTP 304; no firmware bytes sent.", flush=True)
                return
            if chip_size != 0x400000 or free < len(data):
                self.send_error(413, "Unexpected flash size or insufficient OTA space")
                return
            print(f"Lamp requested firmware: flash={chip_size}, OTA free={free}", flush=True)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("x-MD5", digest)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)
            print("Firmware sent. This is NOT confirmation of a successful flash.", flush=True)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", required=True, type=IPv4Address, help="Laptop LAN IPv4")
    parser.add_argument("--lamp-ip", required=True, type=IPv4Address)
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--probe-only", action="store_true", help="Log running sketch metadata and return HTTP 304 without serving firmware")
    args = parser.parse_args()
    if (args.bind.is_unspecified or args.bind.is_loopback or args.bind.is_multicast
            or args.lamp_ip.is_unspecified or args.lamp_ip.is_loopback or args.lamp_ip.is_multicast):
        parser.error("Use specific LAN IPv4 addresses")
    data = firmware_bytes(args.file)
    print(f"Firmware: {args.file} ({len(data)} bytes)\nSHA256: {sha256(data).hexdigest()}", flush=True)
    with HTTPServer((str(args.bind), 80), make_handler(str(args.lamp_ip), data, probe_only=args.probe_only)) as server:
        print(f"Ready on {args.bind}:80 for {args.lamp_ip} only; path {UPDATE_PATH}", flush=True)
        if args.probe_only:
            print("PROBE ONLY: firmware transfer disabled.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
