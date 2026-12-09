import asyncio
import json

import pytest

from core.models.action import GameAction
from network.messages import Message
from network.protocol import PROTOCOL_VERSION
from network.server import RoomServer


class Peer:
    def __init__(self, incoming=(), fail=False):
        self.sent = []
        self.incoming = iter(incoming)
        self.fail = fail

    async def send(self, raw):
        if self.fail:
            raise ConnectionError("dead recipient")
        self.sent.append(json.loads(raw))

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            value = next(self.incoming)
            return value.to_json() if isinstance(value, Message) else value
        except StopIteration:
            raise StopAsyncIteration


def join(**kw):
    return Message("join", {"protocol_version": PROTOCOL_VERSION, **kw})


def request(server, pid="P1", rid=1, kind="action", **kw):
    obs = server.game.observation(pid)
    return Message(kind, {"player_id": pid, "request_id": rid, "match_id": obs["match_id"],
                          "round_index": obs["round"]["index"], "expected_sequence": obs["observation_sequence"],
                          "action_type": "stand", **kw})


def result(peer):
    return next(msg["payload"] for msg in reversed(peer.sent) if msg["type"] == "command_result")


@pytest.fixture
def server(temp_project):
    return RoomServer(temp_project)


async def pair(server):
    a, b = Peer(), Peer()
    await server._join(a, join())
    await server._join(b, join())
    return a, b


def test_unjoined_or_impersonating_connection_cannot_change_game(server):
    async def check():
        stranger = Peer()
        before = len(server.game.engine.state.round_logs)
        await server._command(stranger, request(server))
        assert result(stranger)["code"] == "not_joined"
        a, b = await pair(server)
        await server._command(b, request(server))
        assert result(b)["code"] == "wrong_player"
        await server._command(b, request(server, rid=2, kind="settlement_confirm"))
        assert result(b)["code"] == "wrong_player"
        assert len(server.game.engine.state.round_logs) == before
    asyncio.run(check())


def test_repeat_join_never_delivers_other_private_view_and_disconnect_cleans_seat(server):
    async def check():
        a = Peer([join(), join()])
        await server._handler(a)
        assert [x["payload"]["role"] for x in a.sent if x["type"] == "join_ack"] == ["P1", "P1"]
        assert {x["payload"]["viewer"]["id"] for x in a.sent if x["type"] == "state"} == {"P1"}
        assert server.clients == {} and server._last_request == {}
    asyncio.run(check())


def test_full_room_and_bad_versions_cannot_acquire_seats(server):
    async def check():
        old, wrong = Peer(), Peer()
        await server._join(old, join(protocol_version=2))
        assert old.sent[-1]["type"] == "join_rejected"
        await server._join(wrong, join(rule_version="wrong"))
        assert not server.clients
        await pair(server)
        extra = Peer()
        await server._join(extra, join())
        assert extra.sent[-1]["type"] == "join_rejected"
        await server._command(extra, request(server))
        assert result(extra)["code"] == "not_joined"
    asyncio.run(check())


def test_dead_recipient_does_not_drop_healthy_player_and_pauses_room(server):
    async def check():
        a, b = await pair(server)
        b.fail = True
        await server._broadcast_state()
        assert server.clients == {"P1": a}
        assert a.sent[-1]["payload"]["network"]["ready"] is False
        await server._command(a, request(server))
        assert result(a)["code"] == "not_ready"
        replacement = Peer()
        await server._join(replacement, join())
        assert server.clients["P2"] is replacement
    asyncio.run(check())


def test_slow_recipient_is_evicted_before_healthy_command_deadline(server):
    async def check():
        a, b = await pair(server)
        server.config.timeout_seconds = 1
        async def never_send(raw):
            await asyncio.Future()
        b.send = never_send
        await asyncio.wait_for(server._broadcast_state(), .8)
        assert server.clients == {"P1": a}
        assert a.sent[-1]["payload"]["network"]["ready"] is False
    asyncio.run(check())


def test_duplicate_or_stale_slot_cannot_play_next_card(server):
    async def check():
        a, b = await pair(server)
        cards = [c for c in server.game.engine.trump_library.cards if "shield" in c.id][:2]
        server.game.engine.state.p1.trump_hand = cards[:]
        first = request(server, action_type="use_trump", trump_index=0)
        await server._command(a, first)
        assert result(a)["ok"]
        await server._command(a, first)
        assert result(a)["code"] == "duplicate_request"
        stale = Message("action", {**first.payload, "request_id": 2})
        await server._command(a, stale)
        assert result(a)["code"] == "stale_state"
        assert server.game.engine.state.p1.used_trumps == [cards[0].id]
        await server._command(a, request(server, rid=3, action_type="use_trump", trump_index=0))
        assert result(a)["ok"]
        assert server.game.engine.state.p1.used_trumps == [c.id for c in cards]
    asyncio.run(check())


def test_both_confirm_same_snapshot_successfully_but_old_round_is_rejected(server):
    async def check():
        a, b = await pair(server)
        server.game.act("P1", GameAction("stand"))
        server.game.act("P2", GameAction("stand"))
        ca = request(server, kind="settlement_confirm")
        cb = request(server, pid="P2", kind="settlement_confirm")
        old_round = server.game.engine.state.round_state.round_index
        await server._command(a, ca)
        assert result(a)["ok"]
        await server._command(b, cb)
        assert result(b)["ok"]
        assert server.game.engine.state.round_state.round_index == old_round + 1
        ca.payload["request_id"] = 2
        await server._command(a, ca)
        assert result(a)["code"] == "stale_state"
        assert not server.game.engine.state.round_state.settlement_confirmed_by
    asyncio.run(check())


@pytest.mark.parametrize("change", [{"request_id": True}, {"request_id": 0}, {"action_type": "unknown"},
                                     {"action_type": "use_trump", "trump_index": "0"}, {"match_id": "old"}])
def test_bad_requests_leave_state_unchanged(server, change):
    async def check():
        a, b = await pair(server)
        seq = len(server.game.engine.state.round_logs)
        await server._command(a, request(server, **change))
        assert not result(a)["ok"]
        assert len(server.game.engine.state.round_logs) == seq
    asyncio.run(check())


def test_malformed_json_does_not_end_connection(server):
    async def check():
        a = Peer(['[]', '{', '{"type":"join","payload":[]}', join()])
        await server._handler(a)
        assert sum(x["type"] == "error" for x in a.sent) == 3
        assert any(x["type"] == "join_ack" for x in a.sent)
    asyncio.run(check())
