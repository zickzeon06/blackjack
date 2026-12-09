from __future__ import annotations

import asyncio
from pathlib import Path
import threading

import websockets

from network.messages import Message
from network.protocol import PROTOCOL_VERSION, decode_action
from services.config_service import ConfigService
from services.game_service import GameService


class RoomServer:
    """One authoritative match. Connections, not payloads, own seats."""

    def __init__(self, project_root: Path, host: str | None = None, port: int | None = None) -> None:
        self.project_root = project_root
        self.config = ConfigService(project_root).load_network()
        if host is not None:
            self.config.host = host
        if port is not None:
            self.config.port = port
        self.game = GameService(project_root)
        self.clients: dict[str, object] = {}
        self._last_request: dict[object, int] = {}
        self._lock = asyncio.Lock()
        self._replay_saved = False

    async def run(self, stop_event: threading.Event | None = None) -> None:
        async with websockets.serve(
            self._handler, self.config.host, self.config.port,
            ping_interval=self.config.heartbeat_seconds, ping_timeout=self.config.timeout_seconds,
            close_timeout=1, max_size=65536,
        ):
            print(f"[server] listening on ws://{self.config.host}:{self.config.port}")
            if stop_event is None:
                await asyncio.Future()
            else:
                while not stop_event.is_set():
                    await asyncio.sleep(0.1)

    def _role(self, ws) -> str | None:
        return next((role for role, peer in self.clients.items() if peer is ws), None)

    def _drop(self, ws) -> None:
        for role, peer in list(self.clients.items()):
            if peer is ws:
                del self.clients[role]
        self._last_request.pop(ws, None)

    async def _send(self, ws, msg: Message) -> bool:
        try:
            # Leave time for the healthy peer to receive its state before its
            # command deadline, even when another peer's socket stops draining.
            send_timeout = min(2.0, self.config.timeout_seconds / 4)
            await asyncio.wait_for(ws.send(msg.to_json()), timeout=send_timeout)
            return True
        except Exception:
            self._drop(ws)
            return False

    async def _handler(self, ws) -> None:
        try:
            async for raw in ws:
                # Serialize mutation and publication so both views describe one
                # committed state. Fan-out is concurrent and timeout bounded.
                async with self._lock:
                    try:
                        msg = Message.from_json(raw)
                        if msg.type == "join":
                            await self._join(ws, msg)
                        elif msg.type in ("action", "settlement_confirm"):
                            await self._command(ws, msg)
                        elif msg.type == "heartbeat":
                            await self._send(ws, Message("heartbeat_ack", {}))
                        else:
                            await self._send(ws, Message("error", {"message": "未知消息类型"}))
                    except (ValueError, KeyError, TypeError) as exc:
                        await self._send(ws, Message("error", {"message": f"无效消息: {exc}"}))
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            async with self._lock:
                role = self._role(ws)
                self._drop(ws)
                if role:
                    await self._broadcast(Message("disconnect", {"role": role}))
                await self._broadcast_state()

    async def _join(self, ws, msg: Message) -> None:
        if msg.payload.get("protocol_version") != PROTOCOL_VERSION:
            await self._send(ws, Message("join_rejected", {"message": "联机协议不一致，请更新双方游戏"}))
            return
        expected = msg.payload.get("rule_version")
        if expected is not None and expected != self.game.engine.state.rule_version:
            await self._send(ws, Message("join_rejected", {"message": "规则或卡库版本不一致"}))
            return
        role = self._role(ws)
        if role is None:
            role = next((p for p in ("clancy", "hoffman") if p not in self.clients), None)
            if role is None:
                await self._send(ws, Message("join_rejected", {"message": "房间已满"}))
                return
            self.clients[role] = ws
            self._last_request[ws] = 0
        await self._send(ws, Message("join_ack", {"role": role, "protocol_version": PROTOCOL_VERSION}))
        await self._broadcast_state()

    async def _command(self, ws, msg: Message) -> None:
        role = self._role(ws)
        request_id = msg.payload.get("request_id")
        ok, code, message = False, "invalid_request", "请求无效"
        state = self.game.engine.state
        rd = state.round_state
        if role is None:
            code, message = "not_joined", "请先加入房间"
        elif type(request_id) is not int or request_id < 1:
            message = "缺少有效请求编号"
        elif request_id <= self._last_request[ws]:
            code, message = "duplicate_request", "请求已处理，请使用最新状态"
        else:
            self._last_request[ws] = request_id
            if msg.payload.get("player_id", role) != role:
                code, message = "wrong_player", "不能代替其他玩家操作"
            elif len(self.clients) != 2:
                code, message = "not_ready", "等待双方连接后继续"
            elif (msg.payload.get("match_id") != state.match_id
                  or msg.payload.get("round_index") != rd.round_index):
                code, message = "stale_state", "牌局已变化，请使用最新状态"
            elif state.match_over:
                code, message = "match_over", "对局已结束，请重新创建房间"
            elif msg.type == "action":
                if msg.payload.get("expected_sequence") != len(state.round_logs):
                    code, message = "stale_state", "手牌或回合状态已更新，请重新选择"
                else:
                    try:
                        _, action = decode_action(msg)
                        result = self.game.act(role, action)
                        ok, message = result.ok, result.message
                        code = "ok" if ok else "illegal_action"
                    except (ValueError, TypeError, KeyError):
                        code, message = "invalid_action", "动作格式无效"
            elif not rd.settlement_pending:
                code, message = "not_settling", "当前无需确认结算"
            else:
                # Both peers may confirm the same snapshot concurrently. Check
                # round identity, not exact sequence, to accept the second peer.
                if role not in rd.settlement_confirmed_by:
                    self.game.confirm_settlement(role)
                ok, code, message = True, "ok", "已确认结算"
        await self._send(ws, Message("command_result", {
            "request_id": request_id, "ok": ok, "code": code, "message": message,
        }))
        if ok:
            await self._broadcast(Message("action_result", {"actor": role, "message": message}))
        await self._broadcast_state()
        if state.match_over and not self._replay_saved:
            try:
                self.game.save_current_replay()
                self._replay_saved = True
            except OSError as exc:
                print(f"[server] replay save failed: {exc}")

    async def _broadcast_state(self) -> None:
        # Removal changes ready; republish to survivors (at most two seats).
        while self.clients:
            peers = list(self.clients.items())
            connected = sorted(self.clients)
            messages = []
            for role, ws in peers:
                obs = self.game.observation(role)
                obs["network"] = {"connected_roles": connected, "ready": len(connected) == 2,
                                  "ack_request_id": self._last_request.get(ws, 0)}
                messages.append(self._send(ws, Message("state", obs)))
            results = await asyncio.gather(*messages)
            if all(results):
                break

    async def _broadcast(self, msg: Message) -> None:
        await asyncio.gather(*(self._send(ws, msg) for ws in list(self.clients.values())))


async def run_server(project_root: Path, host: str | None = None, port: int | None = None,
                     stop_event: threading.Event | None = None) -> None:
    await RoomServer(project_root, host=host, port=port).run(stop_event)
