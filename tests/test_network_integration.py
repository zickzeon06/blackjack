import asyncio
import threading

import websockets

from core.models.action import GameAction
from network.client import ClientCallbacks, GameClient
from network.server import RoomServer
from network.messages import Message
from network.protocol import PROTOCOL_VERSION


async def eventually(predicate, timeout=4):
    async def poll():
        while not predicate():
            await asyncio.sleep(0.01)
    await asyncio.wait_for(poll(), timeout)


def test_real_two_clients_actions_confirmation_and_disconnect(temp_project):
    async def check():
        room = RoomServer(temp_project)
        disconnected = []
        clients = []
        async with websockets.serve(room._handler, "127.0.0.1", 0, close_timeout=1) as listener:
            uri = f"ws://127.0.0.1:{listener.sockets[0].getsockname()[1]}"
            for _ in range(2):
                client = GameClient(uri, ClientCallbacks(lambda s: None, lambda m: None, disconnected.append),
                                    rule_version=room.game.engine.state.rule_version)
                clients.append(client)
                await client.connect()
                await eventually(lambda: client.player_id)
            a, b = clients
            await eventually(lambda: all(c.last_state and c.last_state["network"]["ready"] for c in clients))
            old = a.last_state
            assert await a.send_action(GameAction("stand"), snapshot=old)
            assert not await a.send_action(GameAction("stand"), snapshot=old)
            await eventually(lambda: a.pending_request is None and b.last_state["round"]["current_player"] == "P2")
            assert await b.send_action(GameAction("stand"))
            await eventually(lambda: all(c.last_state["round"]["settlement_pending"] and c.pending_request is None for c in clients))
            snapshots = [c.last_state for c in clients]
            assert all(await asyncio.gather(*(c.confirm_settlement(snapshot=s) for c, s in zip(clients, snapshots))))
            await eventually(lambda: all(c.last_state["round"]["index"] == 2 and c.pending_request is None for c in clients))
            assert [c.player_id for c in clients] == ["P1", "P2"]
            assert all(c.last_state["round"]["opening_player"] == "P2" for c in clients)
            assert not a.last_state["available_actions"]["stand"]
            assert await b.send_action(GameAction("stand"))
            await eventually(lambda: all(c.last_state["round"]["current_player"] == "P1" for c in clients))
            assert all(c.last_state["round"]["opening_player"] == "P2" for c in clients)
            await b.close()
            await eventually(lambda: not a.last_state["network"]["ready"])
            assert not await a.send_action(GameAction("hit"))
            # An unexpected socket close clears the remaining client state.
            await room.clients["P1"].close()
            await a.wait_closed()
            assert a.last_state is None and a.player_id == "" and disconnected
            await a.close()
            assert all(c._recv_task.done() for c in clients)
    asyncio.run(check())


def test_room_stop_releases_port_and_recreation_has_new_match(temp_project):
    async def check():
        # Reserve an OS-assigned port, then give it to the public run lifecycle.
        import socket
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        room = RoomServer(temp_project, host="127.0.0.1", port=port)
        stop = threading.Event()
        task = asyncio.create_task(room.run(stop))
        async def connect_when_ready():
            for _ in range(100):
                try:
                    import inspect
                    options = {"proxy": None} if "proxy" in inspect.signature(websockets.connect).parameters else {}
                    return await websockets.connect(f"ws://127.0.0.1:{port}", **options)
                except OSError:
                    await asyncio.sleep(.01)
            raise AssertionError("server never listened")
        ws = await connect_when_ready()
        stop.set()
        await asyncio.wait_for(task, 4)
        await ws.wait_closed()
        newer = RoomServer(temp_project, host="127.0.0.1", port=port)
        assert newer.game.engine.state.match_id != room.game.engine.state.match_id
        stop2 = threading.Event()
        task2 = asyncio.create_task(newer.run(stop2))
        ws2 = await connect_when_ready()
        stop2.set()
        await asyncio.wait_for(task2, 4)
        await ws2.wait_closed()
    asyncio.run(check())


def test_missing_command_ack_closes_connection_instead_of_retrying(temp_project):
    async def check():
        room = RoomServer(temp_project)
        received = []
        async def silent_server(ws):
            await ws.recv()
            await ws.send(Message("join_ack", {"role": "P1", "protocol_version": PROTOCOL_VERSION}).to_json())
            obs = room.game.observation("P1")
            obs["network"] = {"ready": True, "ack_request_id": 0}
            await ws.send(Message("state", obs).to_json())
            async for raw in ws:
                received.append(raw)  # deliberately omit the command result/state
        async with websockets.serve(silent_server, "127.0.0.1", 0) as listener:
            uri = f"ws://127.0.0.1:{listener.sockets[0].getsockname()[1]}"
            client = GameClient(uri, ClientCallbacks(lambda s: None, lambda m: None), timeout_seconds=.2)
            try:
                await client.connect()
                await eventually(lambda: client.last_state is not None)
                assert await client.send_action(GameAction("stand"))
                await asyncio.wait_for(client.wait_closed(), 3)
                assert client.last_state is None and client.pending_request is None
                assert len(received) == 1
            finally:
                await client.close()
    asyncio.run(check())
