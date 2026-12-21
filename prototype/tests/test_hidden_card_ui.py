from copy import deepcopy
import json

import pytest

from core.models.action import GameAction


@pytest.fixture
def app(temp_project, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    from ui.pygame_app import PygameGameUI
    import pygame
    ui = PygameGameUI(temp_project)
    ui.reset_match()
    ui.scene = "battle"
    yield ui
    pygame.quit()


def test_harvest_progress_visible_on_both_sides(app):
    player = app.game.engine.state.p1
    player.trump_hand = [app.card_defs["harvest"], app.card_defs["two_card"]]
    for progress in ("1/2", "0/2"):
        assert app.game.act("P1", GameAction("use_trump", trump_index=0)).ok
        app.lan_mode = False
        app.render()
        assert any("丰收" in text and progress in text for _, text in app.hover_targets)
        app.lan_mode = True
        app.lan_role = "P2"
        app.lan_state = app.game.observation("P2")
        app.render()
        assert any("丰收" in text and progress in text for _, text in app.hover_targets)


def test_local_actions_update_probabilities_even_without_rendering(app):
    initial = app.game.hidden_beliefs["P1"]
    app.game.act("P1", GameAction("hit"))
    value = app.game.observation("P1")["viewer"]["hand"][-1]
    assert initial.probabilities[value - 1] > 0
    assert app.game.hidden_beliefs["P1"].probabilities[value - 1] == 0
    app.render()
    app.game.act("P2", GameAction("stand"))
    app.game.act("P1", GameAction("stand"))
    assert app.game.hidden_beliefs["P1"].status == "revealed"
    app.render()


def test_lan_handles_every_snapshot_and_rejects_unsupported_deck_config(app):
    app.lan_mode = True
    obs = app.game.observation("P1")
    obs["rules"]["number_decks"] = 1
    obs["viewer"]["hidden_card"] = 1
    obs["viewer"]["hand"] = [2]
    obs["opponent"]["open_hand"] = [3, 4]
    app.lan_queue.put(("state", deepcopy(obs)))
    obs["opponent"]["open_hand"] = [3]
    app.lan_queue.put(("state", obs))
    app._process_lan_events()
    result = app.lan_hidden_tracker.update(app.observation())
    assert result.probabilities[0] == 0
    assert result.probabilities[3] == 0  # returned 4 must not be forgotten
    app.render()
    obs["opponent"]["has_hidden_card"] = False
    app.render()
    obs["opponent"]["has_hidden_card"] = True
    obs["rules"]["number_decks"] = 2
    assert app.lan_hidden_tracker.update(obs).status == "unavailable"
    app.render()
    del obs["rules"]
    app.render()


def test_probability_toggle_survives_reset(app):
    config = app.project_root / "configs" / "hidden_card.yaml"
    config.write_text("show_probabilities: false", encoding="utf-8")
    app.reset_match()
    assert not app.hidden_config.show_probabilities
    app.render()


def test_deduced_probability_can_render_before_reveal(app):
    truth = app.game.engine.state.p2.hidden_card.value
    app.game.engine.draw_specific_card_if_exists("P1", truth)
    app.game._observe_hidden()
    assert app.game.hidden_beliefs["P1"].status == "deduced"
    app.render()


def rendered_text(app, monkeypatch):
    lines = []
    original = app._blit_text

    def record(text, *args, **kwargs):
        lines.append(text)
        original(text, *args, **kwargs)

    monkeypatch.setattr(app, "_blit_text", record)
    return lines


def test_right_hand_empty_full_and_direct_play(app, monkeypatch):
    import pygame
    from ui.pygame_app import HAND_PANEL

    lines = rendered_text(app, monkeypatch)
    player = app.game.engine.state.p1
    player.trump_hand.clear()
    app.render()
    assert "0/25" in lines and "暂无王牌" in lines

    # Duplicate cards still have distinct slots. The last card must be usable.
    player.trump_hand = [app.card_defs["shield"]] * 25
    lines.clear()
    app.render()
    assert "25/25" in lines and any("已达上限" in line for line in lines)
    slots = list(app._hand_slots(app.observation()["viewer"]["trumps"]))
    assert len(slots) == 25
    for i, _, rect in slots:
        assert HAND_PANEL.contains(rect)
        assert all(not rect.colliderect(other) for _, _, other in slots[:i])
    point = slots[-1][2].center
    app._resolve_hover(point)
    assert app.card_defs["shield"].description in app.hover_text
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=point, button=1))
    app.handle_events()
    assert app.pending_action.action == GameAction("use_trump", trump_index=24)
    assert len(player.trump_hand) == 24
    lines.clear()
    app.render()
    assert "24/25" in lines and not any("已达上限" in line for line in lines)
    app._handle_click(slots[0][2].center)
    assert len(player.trump_hand) == 24
    app._handle_click(app._confirm_button_rect().center)
    assert app.pending_action is None
    assert app.game.act("P1", GameAction("stand")).ok
    app.render()
    app._resolve_hover(slots[0][2].center)
    assert app.card_defs["shield"].description in app.hover_text
    app._handle_click(slots[0][2].center)
    assert len(player.trump_hand) == 24


def test_lan_hand_uses_host_limit_and_preserves_page_indices(app, monkeypatch):
    from types import SimpleNamespace
    from ui.pygame_app import HAND_PAGE_SIZE

    lines = rendered_text(app, monkeypatch)
    app.lan_mode = True
    app.lan_role = "P2"
    assert app.game.act("P1", GameAction("stand")).ok
    obs = app.game.observation("P2")
    assert obs["rules"]["max_trump_in_hand"] == app.game.engine.config.max_trump_in_hand
    obs["rules"]["max_trump_in_hand"] = 40
    obs["viewer"]["trumps"] = ["shield"] * (HAND_PAGE_SIZE + 1)
    obs["available_actions"]["usable_trumps"] = [HAND_PAGE_SIZE]
    app.lan_state = obs
    sent = []
    monkeypatch.setattr(app, "_send_lan_action", sent.append)
    app.render()
    assert {"P2（你）", "P1（对手）", "第 1 小局    P1 先手", "轮到 P2"} <= set(lines)
    # P2 is local and acting, so the green turn strip belongs on the bottom.
    pixel = app.screen.get_at((10, app.screen.get_height() - 1))
    assert pixel.g > pixel.r
    assert f"{HAND_PAGE_SIZE + 1}/40" in lines
    point = next(app._hand_slots(obs["viewer"]["trumps"]))[2].center
    app._handle_click(point)
    assert not sent
    app._handle_click(next(b.rect.center for b in app.buttons if b.label == "下一页"))
    app.render()
    app.lan_client = SimpleNamespace(pending_request=3)
    app._handle_click(point)
    assert not sent
    app.lan_client.pending_request = None
    app._handle_click(point)
    assert sent == [GameAction("use_trump", trump_index=HAND_PAGE_SIZE)]
    obs["viewer"]["trumps"].pop()
    del obs["rules"]["max_trump_in_hand"]
    app.render()
    assert app.hand_page == 0 and f"{HAND_PAGE_SIZE}/?" in lines


def test_brt_panel_uses_player_evidence_and_only_opponent_stand(app):
    from ai.agents.brt import worlds

    app._go_battle()
    assert app.game.act("P1", GameAction("stand")).ok
    obs = app.observation()
    assert app._hidden_estimate(obs) == ("estimated", app.game.hidden_beliefs["P1"].probabilities)
    assert app.game.act("P2", GameAction("hit")).ok
    assert app.game.act("P1", GameAction("hit")).ok
    assert app.game.act("P2", GameAction("stand")).ok
    obs = app.observation()
    status, probabilities = app._hidden_estimate(obs)
    assert status == "weighted"
    assert sum(probabilities) == pytest.approx(1.)
    for total, _, probability in worlds(obs):
        assert probabilities[total - sum(obs["opponent"]["open_hand"]) - 1] == pytest.approx(probability)
    assert probabilities[obs["viewer"]["hidden_card"] - 1] == 0
    app.render()
    assert app.game.act("P1", GameAction("stand")).ok
    assert app._hidden_estimate(app.observation())[0] == "revealed"


def test_menu_has_one_brt_opponent_and_lan(app):
    from ai.agents.brt import BRTPolicy

    app._go_menu()
    app.render()
    assert [b.label for b in app.buttons] == ["人机对战（BRT）", "局域网对战", "退出"]
    app.buttons[0].on_click()
    assert app.scene == "battle"
    assert isinstance(app.opponent, BRTPolicy)
    assert app.game.act("P1", GameAction("stand")).ok
    expected = app.opponent.act_public(app.game.observation("P2"))
    app.tick_logic()
    assert app.pending_action.actor == "P2"
    assert app.pending_action.action == expected
    app.render()


def test_brt_opens_second_round_and_ui_keeps_seats(app, monkeypatch):
    for seat in ("P1", "P2"):
        assert app.game.act(seat, GameAction("stand")).ok
    app.game.confirm_settlement("P2")
    app.game.confirm_settlement("P1")
    lines = rendered_text(app, monkeypatch)
    app.render()
    assert {"P1（你）", "P2（对手）", "第 2 小局    P2 先手"} <= set(lines)
    assert not app._can_act(app.observation())
    app.tick_logic()
    assert app.pending_action.actor == "P2"


def test_local_final_confirmation_saves_replay(app):
    state = app.game.engine.state
    state.p1.hp = state.p2.hp = 1
    state.round_state.target_score = 21
    from core.models.card import NumberCard
    state.p1.hand = [NumberCard(11)]
    state.p2.hand = [NumberCard(1)]
    state.p1.hidden_card = state.p2.hidden_card = None
    state.p2.wins = 99
    for pid in ("P1", "P2"):
        assert app.game.act(pid, GameAction("stand")).ok
    for label in ("P1 确认", "P2 确认"):
        app.render()
        next(b for b in app.buttons if b.label == label).on_click()
    assert state.match_over and state.p2.hp == 0
    saved, = (app.project_root / "data/replays").glob("*.json")
    payload = json.loads(saved.read_text(encoding="utf-8"))
    assert payload["ai_opponent"] == "BRT"


def test_stale_lan_events_cannot_reopen_battle_after_leaving(app):
    app.lan_mode = True
    token = app.lan_connection_token
    obs = app.game.observation("P1")
    obs["network"] = {"ready": True}
    app.lan_queue.put(("lan_event", (token, "state", obs)))
    app._go_menu()
    app._process_lan_events()
    assert app.scene == "menu" and app.lan_state is None


def test_leave_room_signals_server_shutdown(app):
    import threading
    event = threading.Event()
    app.lan_server_stop = event
    app.lan_server_port = 11111
    app._go_menu()
    assert event.is_set()
    assert app.lan_server_stop is None and app.lan_server_port is None


def test_discovery_failure_finishes_search_and_stale_result_is_ignored(app):
    app.lan_mode = True
    app.lan_searching = True
    token = app.lan_search_token
    app.lan_queue.put(("discovery_result", (token, None, "bad packet")))
    app._process_lan_events()
    assert not app.lan_searching and app.lan_status == "bad packet"
    app._go_menu()
    app.lan_queue.put(("discovery_result", (token, None, "late")))
    app._process_lan_events()
    assert app.scene == "menu" and app.lan_status != "late"


def test_gui_create_leave_recreate_starts_fresh_room(app, monkeypatch):
    import socket
    import time
    monkeypatch.setattr("ui.pygame_app.broadcast_room", lambda *args: None)
    (app.project_root / "configs" / "network.yaml").write_text("host: 127.0.0.1\nport: 11111\n")
    def free_port(_preferred):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return sock.getsockname()[1]
    monkeypatch.setattr(app, "_find_free_port", free_port)
    def until(predicate):
        deadline = time.monotonic() + 5
        while not predicate() and time.monotonic() < deadline:
            app._process_lan_events()
            time.sleep(.01)
        assert predicate(), (app.lan_status, app.ui_logs)
    ids = []
    for _ in range(2):
        try:
            app._start_lan_server()
            server_thread = app.lan_server_thread
            client_loop = app.lan_loop
            until(lambda: app.lan_state is not None)
            ids.append(app.lan_state["match_id"])
        finally:
            app._go_menu()
        server_thread.join(timeout=5)
        assert not server_thread.is_alive()
        until(client_loop.is_closed)
        assert app.scene == "menu" and app.lan_state is None
    assert ids[0] != ids[1]
