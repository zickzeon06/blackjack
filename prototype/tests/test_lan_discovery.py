import json

from network.lan_discovery import DISCOVERY_MAGIC, discover_room


class Datagram:
    def __init__(self, payloads):
        self.payloads = iter(payloads)
    def __enter__(self):
        return self
    def __exit__(self, *args):
        pass
    def setsockopt(self, *args):
        pass
    def bind(self, *args):
        pass
    def settimeout(self, *args):
        pass
    def recvfrom(self, *args):
        try:
            return json.dumps(next(self.payloads)).encode(), ("192.168.1.8", 12345)
        except StopIteration:
            raise OSError("closed")


def test_malformed_packets_are_skipped_and_sender_address_is_used(monkeypatch):
    # JSON may decode successfully to a non-object or an invalid port type.
    payloads = [[], None, 42] + [{"magic": DISCOVERY_MAGIC, "port": p}
                               for p in ("invalid", -1, 0, 65536, True, None)]
    payloads.append({"magic": DISCOVERY_MAGIC, "host": "10.99.0.1", "port": 11111})
    monkeypatch.setattr("network.lan_discovery.socket.socket", lambda *a: Datagram(payloads))
    room = discover_room(11112, timeout=1)
    assert room.host == "192.168.1.8" and room.port == 11111


def test_socket_failure_returns_no_room(monkeypatch):
    monkeypatch.setattr("network.lan_discovery.socket.socket", lambda *a: Datagram([]))
    assert discover_room(11112, timeout=1) is None
