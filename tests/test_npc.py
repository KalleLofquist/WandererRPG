# tests/test_npc.py — NPC dialogue, quest-state lines, E/Q finishing, rendering.

import pygame

import npc as npc_mod
from camera import Camera
from npc import NPC, _wrap_text
from quest import (
    DungeonClearQuest,
    STATE_ACTIVE,
    STATE_COMPLETE,
    STATE_INACTIVE,
    STATE_REWARDED,
)
from settings import (
    DUNGEON_KILL_QUEST_TARGET,
    NPC_COLOR,
    NPC_INTERACT_RADIUS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TILE_FLOOR,
    TILE_SIZE,
    TILE_WALL,
)
from tilemap import TileMap


class FakePlayer:
    def __init__(self, hp=10, max_hp=100):
        self.hp = hp
        self.max_hp = max_hp
        self.xp_gained = 0

    def add_xp(self, amount):
        self.xp_gained += amount


def _make_npc(lines=None):
    return NPC(5, 4, "Elder", lines if lines is not None else ["placeholder"])


def _complete_quest():
    q = DungeonClearQuest()
    q.accept()
    for _ in range(q.kills_needed):
        q.on_enemy_killed()
    assert q.state == STATE_COMPLETE
    return q


# --------------------------------------------------------------------------- #
#  Wrapping and rendering smoke                                               #
# --------------------------------------------------------------------------- #


def test_wrap_text_splits_long_lines_within_max_width():
    _, font_body, _ = npc_mod._get_fonts()
    text = (
        "Welcome, wanderer. These lands grow dangerous and dark creatures "
        "stir beneath the old keep to the south."
    )
    max_width = 200
    lines = _wrap_text(text, font_body, max_width)
    assert len(lines) > 1
    assert " ".join(lines) == text
    for line in lines:
        assert line
        assert font_body.size(line)[0] <= max_width


def test_wrap_text_short_string_is_single_line():
    _, font_body, _ = npc_mod._get_fonts()
    assert _wrap_text("Hello", font_body, 500) == ["Hello"]


def test_is_in_range_and_indicator_update():
    npc = _make_npc()
    near = pygame.Rect(npc.rect.centerx - 14, npc.rect.centery - 14, 28, 28)
    far = pygame.Rect(0, 0, 28, 28)

    assert npc.is_in_range(near) is True
    assert npc.is_in_range(far) is False

    npc.update(near)
    assert npc._show_indicator is True
    npc.update(far)
    assert npc._show_indicator is False


def test_indicator_is_hidden_while_talking():
    npc = _make_npc(["Hello there."])
    near = pygame.Rect(npc.rect.centerx - 14, npc.rect.centery - 14, 28, 28)

    npc.update(near)
    assert npc._show_indicator is True

    npc.interact()
    assert npc.is_talking is True
    assert npc._show_indicator is False
    npc.update(near)
    assert npc._show_indicator is False

    npc.close_dialogue()
    assert npc.is_talking is False
    npc.update(near)
    assert npc._show_indicator is True


def test_is_in_range_and_indicator_blocked_by_wall_with_tilemap(monkeypatch):
    monkeypatch.setattr(npc_mod, "NPC_INTERACT_RADIUS", 100)
    open_tm = TileMap([[TILE_FLOOR] * 5 for _ in range(3)])
    wall_grid = [[TILE_FLOOR] * 5 for _ in range(3)]
    wall_grid[1][2] = TILE_WALL
    wall_tm = TileMap(wall_grid)

    npc = NPC(1, 1, "Elder", ["Hello"])
    player = pygame.Rect(
        3 * TILE_SIZE + (TILE_SIZE - 28) // 2,
        1 * TILE_SIZE + (TILE_SIZE - 28) // 2,
        28,
        28,
    )

    assert npc.is_in_range(player, open_tm) is True
    assert npc.is_in_range(player, wall_tm) is False

    npc.update(player, wall_tm)
    assert npc._show_indicator is False
    npc.update(player, open_tm)
    assert npc._show_indicator is True


def test_is_in_range_boundary_is_inclusive():
    npc = _make_npc()
    # Player centre exactly NPC_INTERACT_RADIUS pixels to the left.
    at_edge = pygame.Rect(
        npc.rect.centerx - NPC_INTERACT_RADIUS - 14, npc.rect.centery - 14, 28, 28
    )
    assert npc.is_in_range(at_edge) is True
    just_outside = at_edge.move(-1, 0)
    assert npc.is_in_range(just_outside) is False


def test_draw_smoke_including_indicator():
    npc = _make_npc(["Hello there."])
    cam = Camera(2000, 2000)
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    near = pygame.Rect(npc.rect.centerx - 14, npc.rect.centery - 14, 28, 28)
    npc.update(near)

    surface.fill((0, 0, 0))
    npc.draw(surface, cam)
    screen_rect = cam.apply(npc.rect)
    assert surface.get_at(screen_rect.center)[:3] == NPC_COLOR
    # The indicator surface/fonts are created lazily and cached.
    assert npc_mod._npc_indicator_surf is not None
    assert npc_mod._panel_surf is not None

    # Not talking -> draw_dialogue leaves the surface untouched.
    marker = (1, 2, 3)
    surface.fill(marker)
    npc.draw_dialogue(surface)
    assert surface.get_at((0, 0))[:3] == marker

    # Talking -> dialogue panel is rendered onto the surface.
    npc.interact()
    assert npc.is_talking is True
    surface.fill(marker)
    npc.draw_dialogue(surface)
    assert surface.get_at((20, SCREEN_HEIGHT - 140))[:3] != marker


def test_current_line_empty_when_no_lines():
    npc = NPC(0, 0, "Nobody", [])
    assert npc.current_line == ''


# --------------------------------------------------------------------------- #
#  Quest-state dialogue lines                                                 #
# --------------------------------------------------------------------------- #


def test_inactive_lines_use_quest_kills_needed():
    q = DungeonClearQuest()
    q.kills_needed = 7
    npc = _make_npc()
    npc.set_quest(q)

    npc.interact()
    assert npc.is_talking is True
    line0 = npc.current_line
    npc.interact()
    line1 = npc.current_line
    npc.interact()
    line2 = npc.current_line
    npc.interact()
    assert npc.is_talking is False

    assert "Welcome" in line0
    assert "old keep" in line1
    assert "Slay 7 of the beasts" in line2
    assert "Slay 4 " not in line2  # no hardcoded target
    # Finishing the inactive dialogue accepts the quest.
    assert q.state == STATE_ACTIVE


def test_inactive_lines_without_quest_use_default_target():
    npc = _make_npc()
    npc.interact()
    npc.interact()
    npc.interact()
    line2 = npc.current_line
    assert f"Slay {DUNGEON_KILL_QUEST_TARGET} of the beasts" in line2
    npc.interact()
    assert npc.is_talking is False


def test_active_lines_show_progress():
    q = DungeonClearQuest()
    q.accept()
    q.kills_current = 2
    npc = _make_npc()
    npc.set_quest(q)

    npc.interact()
    line0 = npc.current_line
    npc.interact()
    line1 = npc.current_line
    npc.interact()
    assert npc.is_talking is False

    assert f"{q.kills_current} of {q.kills_needed}" in line0
    assert "southern passage" in line1
    assert q.state == STATE_ACTIVE


def test_complete_and_rewarded_lines():
    q = _complete_quest()
    npc = _make_npc()
    npc.set_quest(q)
    npc.interact()
    complete_line0 = npc.current_line
    npc.interact()
    complete_line1 = npc.current_line
    assert "done it" in complete_line0
    assert "reward" in complete_line1
    npc.interact()  # closes without player -> stays COMPLETE

    q.state = STATE_REWARDED
    npc.interact()
    rewarded_line0 = npc.current_line
    npc.interact()
    rewarded_line1 = npc.current_line
    assert "Well done" in rewarded_line0
    assert "welcome" in rewarded_line1


# --------------------------------------------------------------------------- #
#  E-advance finishing flows                                                  #
# --------------------------------------------------------------------------- #


def test_e_advance_complete_grants_reward():
    q = _complete_quest()
    npc = _make_npc()
    npc.set_quest(q)
    player = FakePlayer(hp=20, max_hp=100)

    # Open, then advance to last page, then advance past it.
    npc.interact(player)
    npc.interact(player)
    assert npc.is_talking is True
    npc.interact(player)
    assert npc.is_talking is False
    assert npc._line_index == 0
    assert q.state == STATE_REWARDED
    assert player.xp_gained == 150
    assert player.hp == 100


def test_e_advance_complete_without_player_does_not_reward():
    q = _complete_quest()
    npc = _make_npc()
    npc.set_quest(q)

    for _ in range(3):
        npc.interact()
    assert q.state == STATE_COMPLETE


def test_e_advance_inactive_accepts_quest():
    q = DungeonClearQuest()
    npc = _make_npc()
    npc.set_quest(q)
    player = FakePlayer()

    npc.interact(player)
    npc.interact(player)
    npc.interact(player)
    assert npc.is_talking is True
    assert q.state == STATE_INACTIVE  # still on last page
    npc.interact(player)
    assert npc.is_talking is False
    assert q.state == STATE_ACTIVE


def test_e_advance_rewarded_keeps_rewarded():
    q = _complete_quest()
    player = FakePlayer()
    q.collect_reward(player)
    before_xp = player.xp_gained

    npc = _make_npc()
    npc.set_quest(q)
    for _ in range(3):
        npc.interact(player)
    assert q.state == STATE_REWARDED
    assert player.xp_gained == before_xp


# --------------------------------------------------------------------------- #
#  Q-close finishing flows                                                    #
# --------------------------------------------------------------------------- #


def test_q_when_not_talking_is_noop():
    q = DungeonClearQuest()
    npc = _make_npc()
    npc.set_quest(q)
    npc.close_dialogue(FakePlayer())
    assert npc.is_talking is False
    assert q.state == STATE_INACTIVE


def test_q_early_on_inactive_leaves_quest_inactive():
    q = DungeonClearQuest()
    npc = _make_npc()
    npc.set_quest(q)
    player = FakePlayer()

    npc.interact(player)  # opens at page 0 of 3
    assert npc.is_talking is True
    npc.close_dialogue(player)
    assert npc.is_talking is False
    assert q.state == STATE_INACTIVE
    assert player.xp_gained == 0


def test_q_on_last_inactive_page_accepts_quest():
    q = DungeonClearQuest()
    npc = _make_npc()
    npc.set_quest(q)
    player = FakePlayer()

    npc.interact(player)   # page 0
    npc.interact(player)   # page 1
    npc.interact(player)   # page 2 (last)
    assert npc.is_talking is True
    npc.close_dialogue(player)
    assert npc.is_talking is False
    assert q.state == STATE_ACTIVE


def test_q_on_last_inactive_page_without_player_still_accepts():
    q = DungeonClearQuest()
    npc = _make_npc()
    npc.set_quest(q)
    npc.interact()
    npc.interact()
    npc.interact()
    npc.close_dialogue()
    assert q.state == STATE_ACTIVE


def test_q_early_on_complete_leaves_complete_and_unrewarded():
    q = _complete_quest()
    npc = _make_npc()
    npc.set_quest(q)
    player = FakePlayer()

    npc.interact(player)  # page 0 of 2
    npc.close_dialogue(player)
    assert npc.is_talking is False
    assert q.state == STATE_COMPLETE
    assert player.xp_gained == 0
    assert player.hp == 10


def test_q_on_last_complete_page_grants_reward():
    q = _complete_quest()
    npc = _make_npc()
    npc.set_quest(q)
    player = FakePlayer(hp=20, max_hp=100)

    npc.interact(player)  # page 0
    npc.interact(player)  # page 1 (last)
    assert npc.is_talking is True
    npc.close_dialogue(player)
    assert npc.is_talking is False
    assert q.state == STATE_REWARDED
    assert player.xp_gained == 150
    assert player.hp == 100


def test_q_on_last_complete_page_without_player_stays_complete():
    q = _complete_quest()
    npc = _make_npc()
    npc.set_quest(q)
    npc.interact()
    npc.interact()
    npc.close_dialogue()
    assert q.state == STATE_COMPLETE


def test_q_early_close_then_reopen_starts_from_first_line():
    q = DungeonClearQuest()
    npc = _make_npc()
    npc.set_quest(q)

    npc.interact()  # page 0
    first_line = npc.current_line
    npc.interact()  # page 1
    npc.close_dialogue()  # early close (page 1 of 3)
    assert npc.is_talking is False
    assert q.state == STATE_INACTIVE

    npc.interact()  # reopen -> resets to page 0
    assert npc.is_talking is True
    assert npc.current_line == first_line


# --------------------------------------------------------------------------- #
#  Empty dialogue and idempotent reward                                       #
# --------------------------------------------------------------------------- #


def test_interact_with_empty_dialogue_lines_does_not_crash():
    npc = NPC(0, 0, "Nobody", [])
    # Force the empty-lines edge case directly (interact normally rebuilds).
    npc.is_talking = True
    npc._line_index = 0
    npc.interact()  # advancing past the (empty) list closes cleanly
    assert npc.is_talking is False
    assert npc._line_index == 0


def test_close_dialogue_with_empty_lines_does_not_crash():
    q = DungeonClearQuest()
    npc = NPC(0, 0, "Nobody", [])
    npc.set_quest(q)
    npc.is_talking = True
    npc._dialogue_lines = []
    npc._line_index = 0
    npc.close_dialogue()  # on_last_page is trivially true -> finish, no crash
    assert npc.is_talking is False
    assert npc._line_index == 0
    assert q.state == STATE_ACTIVE  # inactive finish still accepts the quest


def test_reward_is_not_granted_twice_across_reopen():
    q = _complete_quest()
    npc = _make_npc()
    npc.set_quest(q)
    player = FakePlayer(hp=20, max_hp=100)

    # First full conversation grants the reward.
    npc.interact(player)
    npc.interact(player)
    npc.close_dialogue(player)
    assert q.state == STATE_REWARDED
    assert player.xp_gained == 150

    # Reopening after the reward (now REWARDED lines) must not grant again.
    npc.interact(player)
    npc.interact(player)
    npc.close_dialogue(player)
    assert q.state == STATE_REWARDED
    assert player.xp_gained == 150
