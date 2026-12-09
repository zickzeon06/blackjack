from __future__ import annotations

import json
import socket
import threading
import time
from dataclasses import dataclass

DISCOVERY_MAGIC = "trump21_lan_room"


@dataclass(slots=True)
class DiscoveredRoom:
    host: str
    port: int
    name: str = "21 Trump Room"

    @property
    def uri(self) -> str:
        return f"ws://{self.host}:{self.port}"


def _local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def broadcast_room(stop_event: threading.Event, websocket_port: int, discovery_port: int) -> None:
    payload = json.dumps(
        {
            "magic": DISCOVERY_MAGIC,
            "name": "21 Trump Room",
            "host": _local_ip(),
            "port": websocket_port,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        while not stop_event.is_set():
            try:
                sock.sendto(payload, ("255.255.255.255", discovery_port))
            except OSError:
                pass
            stop_event.wait(1.0)


def discover_room(discovery_port: int, timeout: float = 8.0) -> DiscoveredRoom | None:
    deadline = time.monotonic() + timeout
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("", discovery_port))
        except OSError:
            return None
        sock.settimeout(0.5)
        while time.monotonic() < deadline:
            try:
                raw, addr = sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                return None
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(payload, dict) or payload.get("magic") != DISCOVERY_MAGIC:
                continue
            port = payload.get("port")
            if type(port) is not int or not 1 <= port <= 65535:
                continue
            # The sender address is reachable on this LAN; an advertised host
            # may be an unrelated VPN/default-route interface.
            host = addr[0]
            return DiscoveredRoom(host=host, port=port, name=str(payload.get("name") or "21 Trump Room"))
    return None
