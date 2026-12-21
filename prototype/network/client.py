from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass
from typing import Callable

import websockets

from core.models.action import GameAction
from network.messages import Message
from network.protocol import PROTOCOL_VERSION, encode_action


@dataclass
class ClientCallbacks:
    on_state: Callable[[dict], None]
    on_message: Callable[[str], None]
    on_disconnect: Callable[[str], None] | None = None


class GameClient:
    """One live connection with bounded requests and explicit task ownership."""

    def __init__(self, uri: str, callbacks: ClientCallbacks, *, rule_version: str | None = None,
                 heartbeat_seconds: float = 3, timeout_seconds: float = 12) -> None:
        self.uri = uri
        self.callbacks = callbacks
        self.rule_version = rule_version
        self.heartbeat_seconds = heartbeat_seconds
        self.timeout_seconds = timeout_seconds
        self.player_id = ""
        self.ws = None
        self.last_state: dict | None = None
        self.pending_request: int | None = None
        self._next_request = 0
        self._recv_task: asyncio.Task | None = None
        self._request_timer: asyncio.Task | None = None
        self._closed = asyncio.Event()
        self.closing = False

    async def connect(self) -> None:
        if self.closing:
            raise RuntimeError("连接已取消")
        # LAN traffic must connect directly even when Windows has a web proxy.
        proxy_options = {"proxy": None} if "proxy" in inspect.signature(websockets.connect).parameters else {}
        ws = await websockets.connect(self.uri, open_timeout=self.timeout_seconds,
                                      ping_interval=self.heartbeat_seconds, ping_timeout=self.timeout_seconds,
                                      close_timeout=1, max_size=65536, **proxy_options)
        if self.closing:
            await ws.close()
            raise RuntimeError("连接已取消")
        self.ws = ws
        try:
            await ws.send(Message("join", {"protocol_version": PROTOCOL_VERSION,
                                          "rule_version": self.rule_version}).to_json())
        except Exception:
            await ws.close()
            self.ws = None
            raise
        self._recv_task = asyncio.create_task(self._recv_loop(ws))

    async def wait_closed(self) -> None:
        await self._closed.wait()

    async def _recv_loop(self, ws) -> None:
        reason = "连接已断开，请重新加入房间"
        try:
            async for raw in ws:
                msg = Message.from_json(raw)
                if msg.type == "join_ack":
                    if msg.payload.get("protocol_version") != PROTOCOL_VERSION:
                        reason = "联机协议不一致，请更新双方游戏"
                        break
                    self.player_id = msg.payload.get("role", "")
                    self.callbacks.on_message(f"joined as {self.player_id}")
                elif msg.type == "join_rejected":
                    reason = msg.payload.get("message", "加入失败")
                    break
                elif msg.type == "state":
                    self.last_state = msg.payload
                    ack = msg.payload.get("network", {}).get("ack_request_id", 0)
                    if self.pending_request is not None and ack >= self.pending_request:
                        self.pending_request = None
                        if self._request_timer:
                            self._request_timer.cancel()
                    self.callbacks.on_state(msg.payload)
                elif msg.type == "command_result":
                    if not msg.payload.get("ok"):
                        self.callbacks.on_message(msg.payload.get("message", "操作未执行"))
                    # Keep pending until the subsequent authoritative state.
                elif msg.type != "heartbeat_ack":
                    self.callbacks.on_message(f"[{msg.type}] {msg.payload}")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            reason = f"连接中断: {exc}"
        finally:
            await ws.close()
            if self.ws is ws:
                self.ws = None
            self.player_id = ""
            self.last_state = None
            self.pending_request = None
            if self._request_timer and self._request_timer is not asyncio.current_task():
                self._request_timer.cancel()
            self._closed.set()
            if not self.closing:
                self.callbacks.on_message(reason)
                if self.callbacks.on_disconnect:
                    self.callbacks.on_disconnect(reason)

    async def _request_timeout(self, request_id: int) -> None:
        await asyncio.sleep(self.timeout_seconds)
        if self.pending_request == request_id:
            self.callbacks.on_message("操作确认超时，连接已关闭，请重新加入确认牌局状态")
            # Do not unlock/retry an action with an unknown outcome.
            if self.ws:
                await self.ws.close()

    async def _send_command(self, msg: Message, snapshot: dict | None) -> bool:
        if self.closing or self.ws is None or not self.player_id or snapshot is None:
            return False
        if self.pending_request is not None:
            self.callbacks.on_message("上一操作正在确认，请稍等")
            return False
        if not snapshot.get("network", {}).get("ready") or snapshot.get("match_over"):
            return False
        self._next_request += 1
        request_id = self._next_request
        msg.payload.update(request_id=request_id, match_id=snapshot["match_id"],
                           round_index=snapshot["round"]["index"],
                           expected_sequence=snapshot["observation_sequence"])
        self.pending_request = request_id
        try:
            await self.ws.send(msg.to_json())
        except Exception as exc:
            self.callbacks.on_message(f"发送失败: {exc}")
            if self.ws:
                await self.ws.close()
            return False
        if self.pending_request == request_id:
            self._request_timer = asyncio.create_task(self._request_timeout(request_id))
        return True

    async def send_action(self, action: GameAction, *, snapshot: dict | None = None) -> bool:
        snapshot = self.last_state if snapshot is None else snapshot
        if snapshot is None or snapshot["round"].get("settlement_pending"):
            return False
        avail = snapshot.get("available_actions", {})
        if action.action_type in ("hit", "stand") and not avail.get(action.action_type, False):
            return False
        if action.action_type == "use_trump" and action.trump_index not in avail.get("usable_trumps", []):
            return False
        return await self._send_command(encode_action(self.player_id, action), snapshot)

    async def confirm_settlement(self, *, snapshot: dict | None = None) -> bool:
        snapshot = self.last_state if snapshot is None else snapshot
        if snapshot is None or not snapshot["round"].get("settlement_pending"):
            return False
        if self.player_id in snapshot["round"].get("settlement_confirmed_by", []):
            return False
        return await self._send_command(Message("settlement_confirm", {"player_id": self.player_id}), snapshot)

    async def close(self) -> None:
        self.closing = True
        if self.ws:
            await self.ws.close()
        tasks = [task for task in (self._recv_task, self._request_timer)
                 if task is not None and task is not asyncio.current_task()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self.ws = None
        self.last_state = None
        self.player_id = ""
        self.pending_request = None
        self._closed.set()
