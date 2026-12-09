from __future__ import annotations

import asyncio
import math
import queue
import socket
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
import pygame

from ai.agents.brt import BRTPolicy, worlds
from core import __version__
from core.models.action import GameAction
from network.client import ClientCallbacks, GameClient
from network.lan_discovery import broadcast_room, discover_room
from network.server import run_server
from services.game_service import GameService
from ai.inference.hidden_card_belief import RuleHiddenBelief

SCREEN_W = 1280
SCREEN_H = 720
LEFT_PANEL_W = 280
TABLE_RECT = pygame.Rect(LEFT_PANEL_W, 0, SCREEN_W - LEFT_PANEL_W, SCREEN_H)
HAND_PANEL = pygame.Rect(SCREEN_W - 344, 0, 344, SCREEN_H)
HAND_COLS = 4
HAND_PAGE_SIZE = HAND_COLS * 7
HAND_CARD_SIZE = 72
HAND_GAP = 8
BATTLE_CENTER_X = (LEFT_PANEL_W + HAND_PANEL.left) // 2
CARD_W = 66
CARD_H = 96
TRUMP_SIZE = 64
PREVIEW_SIZE = 92
CARD_GAP = 12

COLOR_BG = (18, 70, 52)
COLOR_TABLE = (22, 90, 66)
COLOR_PANEL = (22, 28, 33)
COLOR_TEXT = (235, 240, 240)
COLOR_DIM = (170, 180, 180)
COLOR_CARD = (245, 245, 235)
COLOR_CARD_BORDER = (60, 60, 50)
COLOR_TRUMP = (215, 192, 120)
COLOR_BTN = (70, 90, 110)
COLOR_BTN_HOVER = (90, 110, 130)
COLOR_BTN_DISABLED = (55, 60, 65)
COLOR_CONFIRM = (35, 45, 52)


@dataclass
class Button:
    rect: pygame.Rect
    label: str
    on_click: Callable[[], None]
    enabled: bool = True


@dataclass
class PendingAction:
    actor: str
    action: GameAction
    label: str
    detail_text: str = ""
    draw_value: int | None = None
    trump_card_id: str | None = None


def _load_font(size: int, bold: bool = False) -> pygame.font.Font:
    # Common Chinese fonts across Windows/macOS/Linux.
    candidates = [
        "microsoftyaheiui",
        "microsoftyahei",
        "simhei",
        "simsun",
        "pingfangsc",
        "hiraginosansgb",
        "wenquanyizenheifonts",
        "notosanscjk",
        "arialunicode",
    ]
    for name in candidates:
        path = pygame.font.match_font(name, bold=bold)
        if path:
            return pygame.font.Font(path, size)
    return pygame.font.SysFont(None, size, bold=bold)


class PygameGameUI:
    def __init__(self, project_root: Path) -> None:
        pygame.init()
        pygame.display.set_caption(f"21 Trump {__version__}")
        self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
        self.clock = pygame.time.Clock()
        try:
            pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
            self._sound_ok = True
        except pygame.error:
            self._sound_ok = False
        self._notify_sound = self._make_notify_sound() if self._sound_ok else None
        self._settlement_sound_played = False

        self.project_root = project_root
        self.game = GameService(project_root, track_hidden=True)
        self.hidden_config = self.game.config_service.load_hidden_card()
        self.lan_hidden_tracker = RuleHiddenBelief()
        # Read sound toggle from game rules config (now that game service exists).
        try:
            rules = self.game.config_service.load_game_rules()
            self._sound_enabled = rules.sound_enabled
        except Exception:
            self._sound_enabled = True
        self.font = _load_font(20)
        self.font_sm = _load_font(16)
        self.font_card = _load_font(16, bold=True)
        self.font_tag = _load_font(14)
        self.font_lg = _load_font(26, bold=True)
        self.font_xl = _load_font(36, bold=True)

        self.running = True
        self.scene = "menu"  # menu | battle | lan
        self.lan_mode = False
        self.lan_role = ""
        self.lan_state: dict | None = None
        self.lan_client: GameClient | None = None
        self.lan_loop: asyncio.AbstractEventLoop | None = None
        self.lan_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.lan_status = "未连接"
        self.lan_server_thread: threading.Thread | None = None
        self.lan_server_stop: threading.Event | None = None
        self.lan_discovery_stop: threading.Event | None = None
        self.lan_server_port: int | None = None
        self.lan_searching = False
        self.lan_search_token = 0
        self.lan_connection_token = 0
        self.hand_page = 0
        self.hover_text = ""
        self.ui_logs: list[str] = ["牌局开始"]
        self.pending_action: PendingAction | None = None
        self.info_popup: str = ""

        self.card_defs = {c.id: c for c in self.game.config_service.load_trumps().cards}
        self.hover_targets: list[tuple[pygame.Rect, str]] = []
        self.buttons: list[Button] = []
        self.opponent = BRTPolicy(self.game.engine.config)

    def reset_match(self) -> None:
        self.game = GameService(self.project_root, track_hidden=True)
        self.hidden_config = self.game.config_service.load_hidden_card()
        self.opponent = BRTPolicy(self.game.engine.config)
        self.lan_hidden_tracker = RuleHiddenBelief()
        self.card_defs = {c.id: c for c in self.game.config_service.load_trumps().cards}
        self.ui_logs = ["新对局开始"]
        self.pending_action = None
        self.hand_page = 0
        self._settlement_sound_played = False

    def _make_notify_sound(self) -> "pygame.mixer.Sound | None":
        """Synthesise a short, crisp notification tone (two-note chime).

        No external audio file needed -- we generate a sine-wave envelope
        programmatically. The sound is a quick high->low two-note ping
        (~0.25s total) that reads as "something happened, your turn" rather
        than an alarm.
        """
        import math
        import struct

        sr = 44100
        # Two notes: 880Hz (A5) then 1320Hz (E6), each ~0.12s, with a soft
        # exponential decay so it's bell-like, not a buzzer.
        notes = [(880.0, 0.12), (1320.0, 0.13)]
        samples = bytearray()
        for freq, dur in notes:
            n = int(sr * dur)
            for i in range(n):
                t = i / sr
                # Exponential decay envelope (bell-like).
                env = math.exp(-t * 8.0)
                wave = math.sin(2 * math.pi * freq * t) * env * 0.35
                s = int(max(-1.0, min(1.0, wave)) * 32767)
                samples += struct.pack("<h", s)
        try:
            snd = pygame.sndarray.make_sound(np.frombuffer(bytes(samples), dtype=np.int16))
            snd.set_volume(0.5)
            return snd
        except (pygame.error, ValueError):
            return None

    def _play_notify(self) -> None:
        if self._sound_enabled and self._notify_sound is not None:
            try:
                self._notify_sound.play()
            except pygame.error:
                pass

    def _log(self, message: str) -> None:
        """Append a line to the in-game log and mirror it to the terminal.

        The on-screen log keeps only the last 18 lines (space is limited), so
        older messages are hidden in the UI. Mirroring to stdout preserves the
        full history in the terminal where the game was launched.
        """
        self.ui_logs.append(message)
        if len(self.ui_logs) > 18:
            self.ui_logs = self.ui_logs[-18:]
        print(message, flush=True)

    def run(self) -> None:
        while self.running:
            self.handle_events()
            self.tick_logic()
            self.render()
            self.clock.tick(60)
        self._stop_lan_discovery()
        self._stop_lan_client()
        self._stop_lan_server()
        pygame.quit()

    def observation(self) -> dict:
        if self.lan_mode and self.lan_state is not None:
            return self.lan_state
        return self.game.observation("clancy")

    def opponent_observation(self) -> dict:
        return self.game.observation("hoffman")

    def _process_lan_events(self) -> None:
        while True:
            try:
                kind, payload = self.lan_queue.get_nowait()
            except queue.Empty:
                return
            if kind == "lan_event":
                token, kind, payload = payload
                if token != self.lan_connection_token:
                    continue
            if kind == "disconnected":
                self.lan_state = None
                self.lan_role = ""
                self.lan_status = str(payload)
                if self.lan_mode:
                    self.scene = "lan"
                continue
            if kind == "discovery_result":
                token, room, error = payload
                if token != self.lan_search_token or not self.lan_mode:
                    continue
                self.lan_searching = False
                if room is None:
                    self.lan_status = error or "未发现局域网房间，请确认 Server 已创建"
                else:
                    self._start_lan_client(room.uri)
                continue
            if kind == "state":
                self.lan_state = payload if isinstance(payload, dict) else None
                if self.lan_state is not None:
                    self.lan_hidden_tracker.update(self.lan_state)
                    net = self.lan_state.get("network", {})
                    if net.get("ready"):
                        self.scene = "battle"
                    else:
                        roles = ", ".join(net.get("connected_roles", [])) or "无"
                        self.lan_status = f"已连接，等待另一方加入（当前: {roles}）"
                        if self.lan_mode:
                            self.scene = "lan"
            elif kind == "role":
                self.lan_role = str(payload)
                self.lan_status = f"已连接，身份: {self.lan_role}"
                self._log(self.lan_status)
            elif kind == "search_done":
                self.lan_searching = False
            elif kind == "message":
                msg = str(payload)
                self.lan_status = msg
                self._log(msg)
    def _send_lan_action(self, action: GameAction) -> None:
        if self.lan_client is None or self.lan_loop is None:
            self.info_popup = "局域网尚未连接"
            return
        asyncio.run_coroutine_threadsafe(self.lan_client.send_action(action, snapshot=self.lan_state), self.lan_loop)

    def _send_lan_settlement_confirm(self) -> None:
        if self.lan_client is None or self.lan_loop is None:
            self.info_popup = "局域网尚未连接"
            return
        asyncio.run_coroutine_threadsafe(self.lan_client.confirm_settlement(snapshot=self.lan_state), self.lan_loop)

    def _viewer_id(self) -> str:
        return self.lan_role if self.lan_mode and self.lan_role else "clancy"

    def _lan_waiting(self) -> bool:
        return bool(self.lan_mode and self.lan_client and self.lan_client.pending_request is not None)

    def tick_logic(self) -> None:
        self._process_lan_events()
        if self.scene != "battle":
            return
        if self.lan_mode:
            return
        obs = self.observation()
        if obs["match_over"]:
            return
        if obs["round"]["settlement_pending"]:
            return
        if self.pending_action is not None:
            return
        if obs["round"]["current_player"] == "hoffman":
            self._queue_opponent_action()

    def _queue_player_action(self, action: GameAction, label: str) -> None:
        if not self._can_act(self.observation()):
            return
        if self.lan_mode:
            self._send_lan_action(action)
            return
        self._execute_action_with_notice("clancy", action, label)

    def _queue_opponent_action(self) -> None:
        act = self.opponent.act_public(self.opponent_observation())
        self._execute_action_with_notice("hoffman", act, self._action_label("霍夫曼", act))

    def _action_label(self, who: str, action: GameAction) -> str:
        if action.action_type == "hit":
            return f"{who} 已执行 Hit"
        if action.action_type == "stand":
            return f"{who} 已执行 Stand"
        return f"{who} 已打出王牌"

    def _peek_next_draw_value(self) -> int | None:
        deck = self.game.engine.state.deck
        if deck:
            return deck[-1]
        return None

    def _execute_action_with_notice(self, actor: str, action: GameAction, label: str) -> None:
        before = self.game.observation(actor)
        trump_card_id: str | None = None
        if action.action_type == "use_trump" and action.trump_index is not None:
            trumps = before["viewer"]["trumps"]
            if 0 <= action.trump_index < len(trumps):
                trump_card_id = trumps[action.trump_index]

        res = self.game.act(actor, action)
        who = "你" if actor == "clancy" else "霍夫曼"
        self._log(f"[{who}] {res.message}")
        if not res.ok:
            self.info_popup = f"{who} 动作失败: {res.message}"
            return

        after = self.game.observation(actor)
        draw_value: int | None = None
        detail = "动作已执行"
        if action.action_type == "hit":
            b_hand = before["viewer"]["hand"]
            a_hand = after["viewer"]["hand"]
            if len(a_hand) > len(b_hand):
                draw_value = a_hand[-1]
            detail = f"抽到数字牌: {draw_value if draw_value is not None else '?'}"
        elif action.action_type == "stand":
            detail = "本回合选择停牌，等待对方行动/结算确认"
        elif action.action_type == "use_trump":
            card = self.card_defs.get(trump_card_id) if trump_card_id else None
            detail = card.description if card else "已打出王牌"

        self.pending_action = PendingAction(
            actor=actor,
            action=action,
            label=label,
            detail_text=detail,
            draw_value=draw_value,
            trump_card_id=trump_card_id,
        )
        # Play the notification chime so the player knows an action happened
        self._play_notify()

    def _confirm_pending_action(self) -> None:
        if self.pending_action is None:
            return
        self.pending_action = None

    def handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                return

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._handle_click(event.pos)

    def _resolve_hover(self, mouse: tuple[int, int]) -> None:
        self.hover_text = ""
        for rect, text in self.hover_targets:
            if rect.collidepoint(mouse):
                self.hover_text = text
                return

    def _handle_click(self, mouse: tuple[int, int]) -> bool:
        if self.info_popup:
            self.info_popup = ""
            return True

        for btn in self.buttons:
            if btn.enabled and btn.rect.collidepoint(mouse):
                btn.on_click()
                return True

        if self.scene != "battle":
            return False

        if HAND_PANEL.collidepoint(mouse):
            obs = self.observation()
            usable = self._usable_trumps(obs)
            for idx, card_id, rect in self._hand_slots(obs["viewer"]["trumps"]):
                if idx in usable and rect.collidepoint(mouse):
                    card = self.card_defs.get(card_id)
                    label = f"你 已打出 {card.name if card else card_id}"
                    self._queue_player_action(GameAction("use_trump", trump_index=idx), label)
                    return True
        return False

    def _can_act(self, obs: dict) -> bool:
        rd = obs["round"]
        return (not obs["match_over"] and not rd["settlement_pending"]
                and rd["current_player"] == self._viewer_id()
                and self.pending_action is None and not self._lan_waiting())

    def _usable_trumps(self, obs: dict) -> set[int]:
        return set(obs.get("available_actions", {}).get("usable_trumps", [])) if self._can_act(obs) else set()

    def _hand_slots(self, trumps: list[str]):
        # Drawing and hit testing share the same original indices, including duplicate cards.
        last = max(0, (len(trumps) - 1) // HAND_PAGE_SIZE)
        self.hand_page = min(max(0, self.hand_page), last)
        start = self.hand_page * HAND_PAGE_SIZE
        for slot, card_id in enumerate(trumps[start:start + HAND_PAGE_SIZE]):
            row, col = divmod(slot, HAND_COLS)
            x = HAND_PANEL.left + 16 + col * (HAND_CARD_SIZE + HAND_GAP)
            y = 110 + row * (HAND_CARD_SIZE + HAND_GAP)
            yield start + slot, card_id, pygame.Rect(x, y, HAND_CARD_SIZE, HAND_CARD_SIZE)

    def render(self) -> None:
        self.hover_targets.clear()
        self.buttons.clear()
        self.screen.fill(COLOR_BG)

        if self.scene == "menu":
            self._draw_menu_scene()
        elif self.scene == "lan":
            self._draw_lan_scene()
        elif self.scene == "battle":
            self._draw_battle_scene()

        self._resolve_hover(pygame.mouse.get_pos())
        self._draw_hover_tooltip()

        if self.info_popup:
            self._draw_popup(self.info_popup)

        pygame.display.flip()

    def _draw_menu_scene(self) -> None:
        pygame.draw.rect(self.screen, COLOR_PANEL, pygame.Rect(0, 0, LEFT_PANEL_W, SCREEN_H))
        pygame.draw.rect(self.screen, COLOR_TABLE, TABLE_RECT)

        self._blit_text(f"21 Trump  v{__version__}", LEFT_PANEL_W + 120, 90, self.font_xl)
        self._blit_text("主菜单", LEFT_PANEL_W + 150, 140, self.font_lg)

        x = LEFT_PANEL_W + 120
        y = 200
        w = 300
        h = 48
        gap = 8

        entries = [
            ("人机对战（BRT）", self._go_battle),
            ("局域网对战", self._go_lan),
            ("退出", self._quit_app),
        ]
        for row, (label, callback) in enumerate(entries):
            rect = pygame.Rect(x, y + row * (h + gap), w, h)
            self._draw_button(Button(rect, label, callback))

    def _draw_lan_scene(self) -> None:
        pygame.draw.rect(self.screen, COLOR_PANEL, pygame.Rect(0, 0, LEFT_PANEL_W, SCREEN_H))
        pygame.draw.rect(self.screen, COLOR_TABLE, TABLE_RECT)

        self._blit_text("局域网对战", LEFT_PANEL_W + 120, 90, self.font_xl)
        self._blit_text(self.lan_status, LEFT_PANEL_W + 120, 150, self.font, COLOR_DIM)

        x = LEFT_PANEL_W + 120
        y = 220
        w = 300
        h = 56
        gap = 18
        self._draw_button(Button(pygame.Rect(x, y, w, h), "创建房间（Server）", self._start_lan_server))
        self._draw_button(Button(pygame.Rect(x, y + h + gap, w, h), "加入房间（Client）", self._start_lan_client_discovery))
        self._draw_button(Button(pygame.Rect(x, y + 2 * (h + gap), w, h), "返回主菜单", self._go_menu))

        log_y = 430
        for line in self.ui_logs[-8:]:
            self._blit_text(line[:64], LEFT_PANEL_W + 120, log_y, self.font_sm, COLOR_DIM)
            log_y += 24

    def _draw_battle_scene(self) -> None:
        pygame.draw.rect(self.screen, COLOR_PANEL, pygame.Rect(0, 0, LEFT_PANEL_W, SCREEN_H))
        pygame.draw.rect(self.screen, COLOR_TABLE, TABLE_RECT)

        obs = self.observation()
        me = obs["viewer"]
        op = obs["opponent"]
        rd = obs["round"]

        self._draw_left_info(obs)
        self._draw_open_card_counter(obs)
        self._draw_table(me, op, rd)
        self._draw_logs()
        self._draw_hand_panel(obs)
        self._draw_turn_breathing_strip(rd)

        if self.pending_action is not None and not self.lan_mode:
            self._draw_confirm_box()
        # Settlement confirmation: in LAN mode, pending_action is never set
        # (actions go to the server, not through _execute_action_with_notice),
        # so we don't require it to be None. In local mode, wait for action
        # confirmations to finish first.
        show_settlement = rd["settlement_pending"] and (self.lan_mode or self.pending_action is None)
        if show_settlement:
            # Play the chime once when the settlement box first appears.
            if not self._settlement_sound_played:
                self._play_notify()
                self._settlement_sound_played = True
            if self.lan_mode:
                self._draw_lan_settlement_confirm_box(rd)
            else:
                self._draw_settlement_confirm_box(rd)
        else:
            self._settlement_sound_played = False

    def _draw_turn_breathing_strip(self, rd: dict) -> None:
        t = pygame.time.get_ticks() / 1000.0
        phase = (math.sin(t * 2.4) + 1.0) * 0.5
        if rd["current_player"] == "clancy":
            base = (30, 140, 80)
            y = SCREEN_H - 10
        else:
            base = (170, 70, 70)
            y = 0
        alpha = int(55 + phase * 70)
        surf = pygame.Surface((SCREEN_W, 10), pygame.SRCALPHA)
        surf.fill((base[0], base[1], base[2], alpha))
        self.screen.blit(surf, (0, y))

    def _draw_left_info(self, obs: dict) -> None:
        me, op, rd = obs["viewer"], obs["opponent"], obs["round"]
        avail = obs.get("available_actions", {})
        can_act = self._can_act(obs)
        self._blit_text(f"{op['name']}", 18, 26, self.font_lg)
        self._blit_text(f"HP: {op['hp']}", 18, 62)
        self._blit_text(f"王牌 {op['trump_count']} 张", 130, 62, self.font, COLOR_DIM)

        self._blit_text("伤害 / 目标", 18, 302, self.font)
        self._blit_text(f"{rd['damage']} / {rd['target']}", 18, 336, self.font_lg)

        self._blit_text(f"{me['name']}", 18, 560, self.font_lg)
        self._blit_text(f"HP: {me['hp']}", 18, 596)

        hit_btn = Button(
            rect=pygame.Rect(24, 420, 100, 36),
            label="Hit",
            on_click=lambda: self._queue_player_action(GameAction("hit"), "你 已执行 Hit"),
            enabled=can_act and avail.get("hit", False),
        )
        stand_btn = Button(
            rect=pygame.Rect(138, 420, 100, 36),
            label="Stand",
            on_click=lambda: self._queue_player_action(GameAction("stand"), "你 已执行 Stand"),
            enabled=can_act and avail.get("stand", False),
        )
        menu_btn = Button(
            rect=pygame.Rect(24, 468, 214, 36),
            label="返回主菜单",
            on_click=self._go_menu,
            enabled=self.pending_action is None,
        )
        self._draw_button(hit_btn)
        self._draw_button(stand_btn)
        self._draw_button(menu_btn)

        if can_act and not avail.get("hit", False):
            reason = "牌堆已空" if not obs.get("deck_remaining") else "明牌超目标"
            self._blit_text(f"{reason}，Hit 已禁用", 18, 518, self.font_sm, (230, 170, 120))

    def _draw_table(self, me: dict, op: dict, rd: dict) -> None:
        x = LEFT_PANEL_W + 30
        own = ([str(me["hidden_card"])] if me["hidden_card"] is not None else [])
        own.extend(map(str, me["hand"]))
        other = list(map(str, op["open_hand"]))
        score = str(op["score_open"])
        if op.get("has_hidden_card"):
            hidden = str(op["hidden_value"]) if op.get("hidden_known") else "?"
            other.insert(0, hidden)
            score += f"+{hidden}"
        self._draw_number_row(other, f"{score}/{rd['target']}", x, 188)
        self._draw_number_row(own, f"{me['score']}/{rd['target']}", x, 520)
        self._draw_trump_row(op["active_trump_details"], x, 302)
        self._draw_trump_row(me["active_trump_details"], x, 422)
        for player, label, y in ((op, "对手已打", 150), (me, "自己已打", 634)):
            names = [self.card_defs[c].name if c in self.card_defs else c for c in player["used_trumps"][-6:]]
            self._draw_short_line(label + "　" + ("、".join(names) or "无"), x, y, HAND_PANEL.left - x - 18)

    def _draw_number_row(self, values: list[str], score: str, x: int, y: int) -> None:
        room = HAND_PANEL.left - x - self.font_lg.size(score)[0] - 32
        gap = CARD_GAP if len(values) * (CARD_W + CARD_GAP) <= room else 5
        width = min(CARD_W, (room + gap) // max(1, len(values)) - gap)
        for value in values:
            self._draw_number_card(pygame.Rect(x, y, width, CARD_H), value, is_hidden=value == "?")
            x += width + gap
        self._blit_text(score, x + 4, y + 30, self.font_lg)


    # Rarity visual coding: border color + tag char on trump cards.
    RARITY_BORDER = {"common": (80, 60, 20), "powerful": (40, 90, 200), "rare": (190, 60, 30)}
    RARITY_TAG = {"common": "普", "powerful": "强", "rare": "稀"}

    def _rarity_of(self, card_id: str) -> str:
        card = self.card_defs.get(card_id)
        return card.rarity if card else "common"

    def _draw_trump_row(self, effects: list[dict], x: int, y: int) -> None:
        # Wrap crowded tables within the space between the two number rows.
        width = HAND_PANEL.left - x - 18
        cols = max(8, math.ceil(len(effects) / 3))
        rows = max(1, math.ceil(len(effects) / cols))
        w, h = min(68, width // cols - 4), min(TRUMP_SIZE, 92 // rows - 4)
        for i, effect in enumerate(effects):
            card_id = effect["card_id"]
            row, col = divmod(i, cols)
            rect = pygame.Rect(x + col * (w + 4), y + row * (h + 4), w, h)
            rarity = self._rarity_of(card_id)
            pygame.draw.rect(self.screen, COLOR_TRUMP, rect, border_radius=6)
            pygame.draw.rect(self.screen, self.RARITY_BORDER.get(rarity, (80, 60, 20)), rect, 2, border_radius=6)
            card = self.card_defs.get(card_id)
            title = card.name if card else card_id
            desc = card.description if card else card_id
            payload = effect["payload"]
            progress = ""
            if card and card.effect_type == "harvest" and "progress" in payload:
                progress = f"{payload['progress']}/{payload['trigger_every']}"
                desc += f" 当前进度 {progress}"
            self._center_label(title, rect.center, w - 4, (45, 30, 15))
            if h >= 60:
                self._blit_text(self.RARITY_TAG.get(rarity, "普"), rect.right - 20, rect.y + 2, self.font_sm, (60, 45, 20))
                if progress:
                    self._blit_text(progress, rect.x + 6, rect.bottom - 22, self.font_sm, (45, 30, 15))
            self.hover_targets.append((rect, f"{title} · {desc}"))


    def _draw_number_card(self, rect: pygame.Rect, value: str, is_hidden: bool) -> None:
        color = (48, 70, 84) if is_hidden else COLOR_CARD
        border = (110, 130, 150) if is_hidden else COLOR_CARD_BORDER
        text_color = (225, 230, 230) if is_hidden else (30, 30, 30)
        pygame.draw.rect(self.screen, color, rect, border_radius=6)
        pygame.draw.rect(self.screen, border, rect, 2, border_radius=6)
        txt = self.font_lg.render(value, True, text_color)
        self.screen.blit(txt, (rect.x + (rect.width - txt.get_width()) // 2, rect.y + 30))

    def _center_label(self, text: str, center: tuple[int, int], width: int, color: tuple[int, int, int],
                      font: pygame.font.Font | None = None) -> None:
        label = (font or self.font_sm).render(text, True, color)
        if label.get_width() > width:
            label = pygame.transform.smoothscale(label, (width, label.get_height()))
        self.screen.blit(label, label.get_rect(center=center))

    def _change_hand_page(self, delta: int) -> None:
        self.hand_page += delta

    def _draw_hand_panel(self, obs: dict) -> None:
        trumps = obs["viewer"]["trumps"]
        count = len(trumps)
        # Older LAN servers omitted the cap. Avoid claiming a local setting is the host's limit.
        limit = obs.get("rules", {}).get("max_trump_in_hand")
        full = limit is not None and count >= limit
        x, right = HAND_PANEL.left + 16, HAND_PANEL.right - 16
        accent = (255, 164, 101) if full else (238, 202, 123)
        pygame.draw.rect(self.screen, COLOR_PANEL, HAND_PANEL)
        self._blit_text("我的王牌", x, 22, self.font_lg)
        total = f"{count}/{limit if limit is not None else '?'}"
        self._blit_text(total, right - self.font_lg.size(total)[0], 22, self.font_lg, accent)
        bar = pygame.Rect(x, 63, right - x, 5)
        pygame.draw.rect(self.screen, (61, 72, 79), bar, border_radius=2)
        if limit and count:
            pygame.draw.rect(self.screen, accent, (x, bar.y, round(bar.w * min(1, count / limit)), bar.h), border_radius=2)
        hint = "已达上限，暂时无法补牌" if full else "悬停查看效果，点击出牌"
        self._blit_text(hint, x, 76, self.font_sm, accent if full else COLOR_DIM)
        usable = self._usable_trumps(obs)
        mouse = pygame.mouse.get_pos()
        for idx, card_id, rect in self._hand_slots(trumps):
            enabled = idx in usable
            hovered = rect.collidepoint(mouse)
            rarity = self._rarity_of(card_id)
            tag = {"common": "普通", "powerful": "强力", "rare": "稀有"}.get(rarity, "普通")
            card = self.card_defs.get(card_id)
            title = card.name if card else card_id
            desc = card.description if card else card_id
            fill = ((255, 230, 167) if hovered else (237, 215, 159)) if enabled else (54, 65, 73)
            ink = (38, 30, 20) if enabled else (193, 202, 208)
            border = self.RARITY_BORDER.get(rarity, (80, 60, 20)) if enabled else (82, 96, 105)
            pygame.draw.rect(self.screen, fill, rect, border_radius=7)
            pygame.draw.rect(self.screen, border, rect, 2, border_radius=7)
            if hovered and enabled:
                pygame.draw.rect(self.screen, accent, rect.inflate(4, 4), 2, border_radius=9)
            self._center_label(title, (rect.centerx, rect.y + 25), rect.w - 10, ink, self.font_card)
            self._center_label(tag, (rect.centerx, rect.y + 50), rect.w - 10,
                               border if enabled else COLOR_DIM, self.font_tag)
            self.hover_targets.append((rect, f"{title} · {desc}"))

        if not trumps:
            self._blit_text("暂无王牌", x, 124, self.font, COLOR_DIM)
        pages = math.ceil(count / HAND_PAGE_SIZE)
        if pages > 1:
            self._draw_button(Button(pygame.Rect(x, 670, 82, 32), "上一页",
                                     lambda: self._change_hand_page(-1), self.hand_page > 0))
            self._center_label(f"{self.hand_page + 1}/{pages}", (HAND_PANEL.centerx, 686), 110, COLOR_TEXT)
            self._draw_button(Button(pygame.Rect(right - 82, 670, 82, 32), "下一页",
                                     lambda: self._change_hand_page(1), self.hand_page + 1 < pages))


    def _confirm_box_rect(self) -> pygame.Rect:
        return pygame.Rect(BATTLE_CENTER_X - 280, 220, 560, 220)

    def _confirm_button_rect(self) -> pygame.Rect:
        box = self._confirm_box_rect()
        y = box.bottom + 16
        return pygame.Rect(box.centerx - 60, y, 120, 40)

    def _draw_confirm_box(self) -> None:
        box = self._confirm_box_rect()
        self.hover_targets = [(r, text) for r, text in self.hover_targets if not r.colliderect(box)]
        pygame.draw.rect(self.screen, COLOR_CONFIRM, box, border_radius=8)
        pygame.draw.rect(self.screen, (130, 150, 170), box, 2, border_radius=8)

        assert self.pending_action is not None
        self._blit_text("动作确认", box.x + 20, box.y + 16, self.font_lg)
        self._blit_text(self.pending_action.label, box.x + 20, box.y + 56, self.font)
        self._blit_text(self.pending_action.detail_text, box.x + 20, box.y + 90, self.font_sm)

        if self.pending_action.draw_value is not None:
            rect = pygame.Rect(box.x + 24, box.y + 122, CARD_W, CARD_H)
            self._draw_number_card(rect, str(self.pending_action.draw_value), is_hidden=False)

        if self.pending_action.trump_card_id is not None:
            rect = pygame.Rect(box.x + 24, box.y + 126, PREVIEW_SIZE, PREVIEW_SIZE)
            pygame.draw.rect(self.screen, (216, 190, 120), rect, border_radius=6)
            pygame.draw.rect(self.screen, (90, 68, 26), rect, 2, border_radius=6)
            card = self.card_defs.get(self.pending_action.trump_card_id)
            title = card.name if card else self.pending_action.trump_card_id
            self._blit_text(title[:6], rect.x + 8, rect.y + 34, self.font_sm, (45, 30, 15))

        confirm_rect = self._confirm_button_rect()
        confirm_btn = Button(confirm_rect, "确认", self._confirm_pending_action, True)
        self._draw_button(confirm_btn)

    def _draw_settlement_confirm_box(self, rd: dict) -> None:
        box = pygame.Rect(BATTLE_CENTER_X - 320, 150, 640, 300)
        self.hover_targets = [(r, text) for r, text in self.hover_targets if not r.colliderect(box)]
        pygame.draw.rect(self.screen, (42, 44, 60), box, border_radius=8)
        pygame.draw.rect(self.screen, (150, 170, 180), box, 2, border_radius=8)
        self._blit_text("结算确认", box.x + 20, box.y + 16, self.font_lg)

        s = self.game.engine.state
        c = s.clancy
        h = s.hoffman
        target = s.round_state.target_score
        winner = rd["pending_winner"]
        if winner == "clancy":
            result_text = f"预计胜者：克兰西（伤害 {rd['pending_damage']}）"
        elif winner == "hoffman":
            result_text = f"预计胜者：霍夫曼（伤害 {rd['pending_damage']}）"
        else:
            result_text = "预计结果：平局（伤害 0）"
        self._blit_text(result_text, box.x + 20, box.y + 56, self.font)

        # Cards and score comparison
        c_cards = ([c.hidden_card.value] if c.hidden_card else []) + [x.value for x in c.hand]
        h_cards = ([h.hidden_card.value] if h.hidden_card else []) + [x.value for x in h.hand]
        self._blit_text(f"克兰西数字牌: {c_cards}  总点数: {c.total_score}", box.x + 20, box.y + 92, self.font_sm)
        self._blit_text(f"霍夫曼数字牌: {h_cards}  总点数: {h.total_score}", box.x + 20, box.y + 118, self.font_sm)
        self._blit_text(f"目标点数: {target}（对比 |C-{target}| 与 |H-{target}|）", box.x + 20, box.y + 144, self.font_sm, COLOR_DIM)

        # Damage-affecting active trumps
        def damage_trumps(player_id: str) -> list[str]:
            p = s.get_player(player_id)
            out: list[str] = []
            for a in p.active_trumps:
                if "damage_delta" in a.payload:
                    d = self.card_defs.get(a.card_id)
                    name = d.name if d else a.card_id
                    out.append(f"{name}(全局伤害{a.payload['damage_delta']:+d})")
                elif "shield_delta" in a.payload:
                    d = self.card_defs.get(a.card_id)
                    name = d.name if d else a.card_id
                    out.append(f"{name}(自己败时减伤{a.payload['shield_delta']:+d})")
            return out

        c_dt = damage_trumps("clancy")
        h_dt = damage_trumps("hoffman")
        self._draw_short_line("克兰西伤害相关王牌　" + ("、".join(c_dt) or "无"), box.x + 20, box.y + 178, box.w - 40)
        self._draw_short_line("霍夫曼伤害相关王牌　" + ("、".join(h_dt) or "无"), box.x + 20, box.y + 204, box.w - 40)

        self._blit_text(
            f"已确认：{', '.join(rd['settlement_confirmed_by']) if rd['settlement_confirmed_by'] else '无'}",
            box.x + 20,
            box.y + 236,
            self.font_sm,
            COLOR_DIM,
        )
        c_rect = pygame.Rect(box.centerx - 130, box.bottom + 16, 120, 40)
        o_rect = pygame.Rect(box.centerx + 10, box.bottom + 16, 120, 40)
        c_enabled = "clancy" not in rd["settlement_confirmed_by"]
        o_enabled = "hoffman" not in rd["settlement_confirmed_by"]

        def _settle(pid: str) -> None:
            if self.game.confirm_settlement(pid) and self.game.engine.state.match_over:
                replay = self.game.save_current_replay(ai_opponent="BRT")
                self._log(f"对局结束，回放: {replay}")

        self._draw_button(Button(c_rect, "我方确认", lambda: _settle("clancy"), c_enabled))
        self._draw_button(Button(o_rect, "对方确认", lambda: _settle("hoffman"), o_enabled))

    def _draw_lan_settlement_confirm_box(self, rd: dict) -> None:
        box = pygame.Rect(BATTLE_CENTER_X - 320, 150, 640, 300)
        self.hover_targets = [(r, text) for r, text in self.hover_targets if not r.colliderect(box)]
        pygame.draw.rect(self.screen, (42, 44, 60), box, border_radius=8)
        pygame.draw.rect(self.screen, (150, 170, 180), box, 2, border_radius=8)
        self._blit_text("结算确认", box.x + 20, box.y + 16, self.font_lg)

        winner = rd["pending_winner"]
        if winner == "clancy":
            result_text = f"预计胜者：克兰西（伤害 {rd['pending_damage']}）"
        elif winner == "hoffman":
            result_text = f"预计胜者：霍夫曼（伤害 {rd['pending_damage']}）"
        else:
            result_text = "预计结果：平局（伤害 0）"
        self._blit_text(result_text, box.x + 20, box.y + 56, self.font)

        settlement = (self.lan_state or {}).get("settlement", {})
        c = settlement.get("clancy", {})
        h = settlement.get("hoffman", {})
        self._blit_text(f"克兰西数字牌: {c.get('cards', '?')}  总点数: {c.get('score', '?')}", box.x + 20, box.y + 92, self.font_sm)
        self._blit_text(f"霍夫曼数字牌: {h.get('cards', '?')}  总点数: {h.get('score', '?')}", box.x + 20, box.y + 118, self.font_sm)
        self._blit_text(f"目标点数: {rd['target']}", box.x + 20, box.y + 144, self.font_sm, COLOR_DIM)
        self._blit_text(
            f"已确认：{', '.join(rd['settlement_confirmed_by']) if rd['settlement_confirmed_by'] else '无'}",
            box.x + 20,
            box.y + 206,
            self.font_sm,
            COLOR_DIM,
        )

        already = self._viewer_id() in rd["settlement_confirmed_by"]
        c_rect = pygame.Rect(box.centerx - 70, box.bottom + 16, 140, 40)
        self._draw_button(Button(c_rect, "等待确认" if self._lan_waiting() else "确认结算",
                                 self._send_lan_settlement_confirm, not already and not self._lan_waiting()))

    def _hidden_estimate(self, obs: dict) -> tuple[str, tuple[float, ...]]:
        belief = (self.lan_hidden_tracker.update(obs) if self.lan_mode
                  else self.game.hidden_beliefs["clancy"])
        rd = obs["round"]
        if (not self.lan_mode
                and belief.status == "estimated" and rd["last_action_was_stand"]
                and rd["last_actor_id"] == obs["opponent"]["id"]):
            # Use the same public scenarios as BRT, from the human's seat.
            visible = sum(obs["opponent"]["open_hand"])
            weights = [0.] * 11
            for total, _, probability in worlds(obs):
                weights[total - visible - 1] = probability
            return "weighted", tuple(weights)
        return belief.status, belief.probabilities

    def _draw_open_card_counter(self, obs: dict) -> None:
        me, op = obs["viewer"], obs["opponent"]
        if self.hidden_config.show_probabilities:
            status, probabilities = self._hidden_estimate(obs)
            if status == "no_hidden":
                return
            x0, y0 = LEFT_PANEL_W + 36, 70
            label = {"estimated": "对手暗牌 · 规则排除", "revealed": "对手暗牌 · 已揭晓",
                     "deduced": "对手暗牌 · 规则确定",
                     "weighted": "对手暗牌 · 根据对手停牌加权估计",
                     "unavailable": "对手暗牌推测 · 信息不足"}[status]
            self._blit_text(label, x0, y0 - 24, self.font_sm, COLOR_DIM)
            for i, probability in enumerate(probabilities):
                rect = pygame.Rect(x0 + i * 52, y0, 46, 68)
                active = probability > 0
                color = (236, 238, 224) if active else (80, 92, 98)
                ink = (40, 40, 36) if active else (185, 192, 196)
                pygame.draw.rect(self.screen, color, rect, border_radius=5)
                value_text = self.font_sm.render(str(i + 1), True, ink)
                self.screen.blit(value_text, value_text.get_rect(center=(rect.centerx, rect.y + 14)))
                percent = "—" if status == "unavailable" else (f"{probability:.0%}" if probability in (0, 1) else f"{probability:.1%}")
                percent_text = self.font_sm.render(percent, True, ink)
                self.screen.blit(percent_text, percent_text.get_rect(center=(rect.centerx, rect.y + 39)))
                pygame.draw.rect(self.screen, (55, 66, 72), (rect.x + 5, rect.y + 57, 36, 4))
                if active:
                    pygame.draw.rect(self.screen, (47, 165, 137), (rect.x + 5, rect.y + 57, max(1, round(36 * probability)), 4))
            return
        # Optional legacy visible-card counter.
        x0 = LEFT_PANEL_W + 36
        y0 = 76
        visible = list(me["hand"]) + list(op["open_hand"])
        if me.get("hidden_card") is not None:
            visible.append(me["hidden_card"])
        for i, v in enumerate(range(1, 12)):
            rect = pygame.Rect(x0 + i * (36 + 6), y0, 36, 52)
            used = v in visible
            if used:
                color = (80, 92, 98)
                text_color = (165, 172, 176)
                border = (90, 102, 108)
            else:
                color = (236, 238, 224)
                text_color = (40, 40, 36)
                border = (110, 120, 108)
            pygame.draw.rect(self.screen, color, rect, border_radius=5)
            pygame.draw.rect(self.screen, border, rect, 2, border_radius=5)
            self._blit_text(str(v), rect.x + 12, rect.y + 14, self.font_sm, text_color)
        self._blit_text("明牌反向统计（暗掉=已在场）", x0, y0 - 24, self.font_sm, COLOR_DIM)

    def _draw_short_line(self, text: str, x: int, y: int, width: int) -> None:
        shown = text
        if self.font_sm.size(text)[0] > width:
            while shown and self.font_sm.size(shown + "…")[0] > width:
                shown = shown[:-1]
            shown += "…"
            self.hover_targets.append((pygame.Rect(x, y, width, 21), text))
        self._blit_text(shown, x, y, self.font_sm, COLOR_DIM)

    def _draw_logs(self) -> None:
        self._blit_text("对局日志", 18, 106, self.font)
        for i, line in enumerate(self.ui_logs[-7:]):
            self._draw_short_line(line, 18, 138 + i * 21, LEFT_PANEL_W - 36)

    def _draw_hover_tooltip(self) -> None:
        if not self.hover_text or self.info_popup:
            return
        mx, my = pygame.mouse.get_pos()
        lines = [""]
        for char in self.hover_text:
            if self.font_sm.size(lines[-1] + char)[0] > 368:
                lines.append("")
            lines[-1] += char
        labels = [self.font_sm.render(line, True, (24, 24, 24)) for line in lines]
        width = max(label.get_width() for label in labels) + 20
        step = self.font_sm.get_linesize()
        x = HAND_PANEL.left - width - 10 if HAND_PANEL.collidepoint(mx, my) else mx + 14
        rect = pygame.Rect(x, my + 12, width, len(labels) * step + 16)
        rect.clamp_ip(self.screen.get_rect().inflate(-20, -20))
        pygame.draw.rect(self.screen, (245, 240, 220), rect, border_radius=6)
        pygame.draw.rect(self.screen, (100, 85, 35), rect, 1, border_radius=6)
        for i, label in enumerate(labels):
            self.screen.blit(label, (rect.x + 10, rect.y + 8 + i * step))


    def _draw_popup(self, msg: str) -> None:
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 120))
        self.screen.blit(overlay, (0, 0))
        box = pygame.Rect(320, 260, 640, 160)
        pygame.draw.rect(self.screen, COLOR_CONFIRM, box, border_radius=10)
        pygame.draw.rect(self.screen, (150, 170, 180), box, 2, border_radius=10)
        self._blit_text(msg, box.x + 20, box.y + 54, self.font)
        self._blit_text("点击任意位置关闭", box.x + 20, box.y + 96, self.font_sm, COLOR_DIM)

    def _draw_button(self, button: Button) -> None:
        self.buttons.append(button)
        mouse = pygame.mouse.get_pos()
        if not button.enabled:
            color = COLOR_BTN_DISABLED
        elif button.rect.collidepoint(mouse):
            color = COLOR_BTN_HOVER
        else:
            color = COLOR_BTN
        pygame.draw.rect(self.screen, color, button.rect, border_radius=6)
        pygame.draw.rect(self.screen, (150, 170, 180), button.rect, 1, border_radius=6)
        label = self.font.render(button.label, True, COLOR_TEXT if button.enabled else (130, 140, 145))
        self.screen.blit(
            label,
            (button.rect.x + (button.rect.width - label.get_width()) // 2, button.rect.y + (button.rect.height - label.get_height()) // 2),
        )

    def _blit_text(
        self,
        text: str,
        x: int,
        y: int,
        font: pygame.font.Font | None = None,
        color: tuple[int, int, int] = COLOR_TEXT,
    ) -> None:
        f = font or self.font
        surf = f.render(text, True, color)
        self.screen.blit(surf, (x, y))

    def _lan_placeholder(self) -> None:
        self.info_popup = "局域网对战请使用命令行: --mode server / --mode client"

    def _go_lan(self) -> None:
        self.scene = "lan"
        self.lan_status = "选择创建房间或加入房间"

    def _stop_lan_discovery(self) -> None:
        if self.lan_discovery_stop is not None:
            self.lan_discovery_stop.set()
            self.lan_discovery_stop = None

    def _stop_lan_client(self) -> None:
        self.lan_connection_token += 1
        if self.lan_loop is not None and self.lan_client is not None:
            closing = self.lan_client.close()
            try:
                asyncio.run_coroutine_threadsafe(closing, self.lan_loop)
            except RuntimeError:
                closing.close()  # The owning thread already closed its event loop.
        self.lan_loop = None
        self.lan_client = None
        self.lan_state = None
        self.lan_role = ""
        self.lan_searching = False

    def _stop_lan_server(self) -> None:
        if self.lan_server_stop is not None:
            self.lan_server_stop.set()
        self.lan_server_stop = None
        self.lan_server_thread = None
        self.lan_server_port = None

    def _find_free_port(self, preferred: int) -> int:
        for port in range(preferred, preferred + 50):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                try:
                    sock.bind(("0.0.0.0", port))
                except OSError:
                    continue
                return port
        raise OSError("没有找到可用的局域网端口")

    def _start_lan_server(self) -> None:
        cfg = self.game.config_service.load_network()
        self.lan_search_token += 1
        self._stop_lan_client()
        self._stop_lan_discovery()
        self._stop_lan_server()
        self.lan_mode = True
        try:
            port = self._find_free_port(cfg.port)
        except OSError as exc:
            self.lan_status = f"创建房间失败: {exc}"
            return
        self.lan_server_port = port
        stop_event = threading.Event()
        self.lan_server_stop = stop_event
        token = self.lan_connection_token

        def server_runner() -> None:
            try:
                asyncio.run(run_server(self.project_root, port=port, stop_event=stop_event))
            except Exception as exc:
                self.lan_queue.put(("lan_event", (token, "message", f"Server 异常: {exc}")))

        self.lan_server_thread = threading.Thread(target=server_runner, daemon=True)
        self.lan_server_thread.start()
        self.lan_discovery_stop = threading.Event()
        threading.Thread(target=broadcast_room,
                         args=(self.lan_discovery_stop, port, cfg.discovery_port), daemon=True).start()
        self._start_lan_client(f"ws://127.0.0.1:{port}")

    def _start_lan_client_discovery(self) -> None:
        if self.lan_searching:
            self.lan_status = "正在搜索中，请稍等..."
            return
        self._stop_lan_client()
        self._stop_lan_discovery()
        self._stop_lan_server()
        cfg = self.game.config_service.load_network()
        self.lan_mode = True
        self.lan_searching = True
        self.lan_search_token += 1
        token = self.lan_search_token
        self.lan_status = "正在自动搜索局域网房间..."
        self._log(self.lan_status)

        def worker() -> None:
            room, error = None, None
            try:
                room = discover_room(cfg.discovery_port, timeout=10.0)
            except Exception as exc:
                error = f"搜索失败: {exc}"
            finally:
                self.lan_queue.put(("discovery_result", (token, room, error)))

        threading.Thread(target=worker, daemon=True).start()

    def _start_lan_client(self, uri: str) -> None:
        self.lan_mode = True
        self.lan_state = None
        self.lan_hidden_tracker = RuleHiddenBelief()
        self.pending_action = None
        self.hand_page = 0
        self.lan_status = f"正在连接 {uri}"
        token = self.lan_connection_token

        def emit(kind: str, payload) -> None:
            self.lan_queue.put(("lan_event", (token, kind, payload)))

        def on_message(msg: str) -> None:
            if msg.startswith("joined as "):
                emit("role", msg.removeprefix("joined as ").strip())
            emit("message", msg)

        cfg = self.game.config_service.load_network()
        loop = asyncio.new_event_loop()
        client = GameClient(uri, ClientCallbacks(
            on_state=lambda payload: emit("state", payload), on_message=on_message,
            on_disconnect=lambda reason: emit("disconnected", reason)),
            rule_version=self.game.engine.state.rule_version,
            heartbeat_seconds=cfg.heartbeat_seconds, timeout_seconds=cfg.timeout_seconds)
        self.lan_loop, self.lan_client = loop, client

        def runner() -> None:
            asyncio.set_event_loop(loop)
            async def session() -> None:
                for attempt in range(20):
                    if client.closing:
                        return
                    try:
                        await client.connect()
                        break
                    except Exception:
                        if attempt == 19:
                            raise
                        await asyncio.sleep(0.25)
                await client.wait_closed()
            try:
                loop.run_until_complete(session())
            except Exception as exc:
                emit("disconnected", f"连接失败: {exc}")
            finally:
                loop.run_until_complete(client.close())
                tasks = list(asyncio.all_tasks(loop))
                for task in tasks:
                    task.cancel()
                if tasks:
                    loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
                loop.close()

        threading.Thread(target=runner, daemon=True).start()

    def _go_battle(self) -> None:
        self.reset_match()
        self.scene = "battle"

    def _go_menu(self) -> None:
        self.hand_page = 0
        self.pending_action = None
        self.lan_mode = False
        self.lan_search_token += 1
        self._stop_lan_discovery()
        self._stop_lan_client()
        self._stop_lan_server()
        self.scene = "menu"

    def _quit_app(self) -> None:
        self.lan_search_token += 1
        self._stop_lan_discovery()
        self._stop_lan_client()
        self._stop_lan_server()
        self.running = False


def run_gui(project_root: Path) -> None:
    app = PygameGameUI(project_root)
    app.run()
