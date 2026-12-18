# tests/test_player.py — movement, timers, combat API, XP and teleport.

import math

import pygame
import pytest

import player as player_mod
from camera import Camera
from collision import corners_clear
from player import Player
from settings import (
    LEVEL_UP_FLASH_DURATION,
    PLAYER_ATTACK_COOLDOWN,
    PLAYER_ATTACK_DAMAGE,
    PLAYER_ATTACK_DURATION,
    PLAYER_ATTACK_PER_LEVEL,
    PLAYER_ATTACK_RANGE,
    PLAYER_BASE_XP_PER_LEVEL,
    PLAYER_COLOR,
    PLAYER_HITBOX_SIZE,
    PLAYER_HP_PER_LEVEL,
    PLAYER_IDLE_ANIM_FRAME_TICKS,
    PLAYER_INVINCIBILITY_FRAMES,
    PLAYER_KNOCKBACK_FORCE,
    PLAYER_KNOCKBACK_FRICTION,
    PLAYER_MAX_HP,
    PLAYER_SIZE,
    PLAYER_SPEED,
    PLAYER_SPRITE_SIZE,
    PLAYER_WALK_ANIM_FRAME_TICKS,
    PLAYER_XP_SCALE,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TILE_FLOOR,
    TILE_SIZE,
    TILE_WALL,
)
from tilemap import TileMap


class FakeKeys:
    """Minimal stand-in for pygame.key.get_pressed()."""

    def __init__(self, *keys):
        self.pressed = set(keys)

    def __getitem__(self, key):
        return key in self.pressed


def _open_map(cols=30, rows=30):
    return TileMap([[TILE_FLOOR] * cols for _ in range(rows)])


def _walk_right(player, tilemap, frames):
    keys = FakeKeys(pygame.K_RIGHT)
    for _ in range(frames):
        player.handle_input(keys, tilemap)


# --------------------------------------------------------------------------- #
#  Movement                                                                   #
# --------------------------------------------------------------------------- #


def test_straight_movement_is_unchanged():
    tm = _open_map()
    p = Player(100.0, 100.0)
    _walk_right(p, tm, 20)
    assert p._x == pytest.approx(100 + 20 * PLAYER_SPEED)
    assert p._y == pytest.approx(100.0)


@pytest.mark.parametrize(
    "keys, expected_facing",
    [
        ((pygame.K_RIGHT, pygame.K_DOWN), Player.RIGHT),
        ((pygame.K_LEFT, pygame.K_UP), Player.LEFT),
        ((pygame.K_RIGHT, pygame.K_UP), Player.RIGHT),
        ((pygame.K_LEFT, pygame.K_DOWN), Player.LEFT),
        ((pygame.K_DOWN, pygame.K_RIGHT), Player.RIGHT),
        ((pygame.K_UP,), Player.UP),
        ((pygame.K_DOWN,), Player.DOWN),
        ((pygame.K_LEFT,), Player.LEFT),
        ((pygame.K_RIGHT,), Player.RIGHT),
    ],
)
def test_all_eight_directions_move_at_player_speed(keys, expected_facing):
    tm = _open_map()
    start_x, start_y = 300.0, 300.0
    p = Player(start_x, start_y)
    frames = 20
    fake = FakeKeys(*keys)
    for _ in range(frames):
        p.handle_input(fake, tm)

    total = math.hypot(p._x - start_x, p._y - start_y)
    assert total == pytest.approx(frames * PLAYER_SPEED, abs=1e-6)
    assert p.facing == expected_facing


def test_diagonal_movement_scales_each_axis():
    tm = _open_map()
    p = Player(300.0, 300.0)
    frames = 30
    fake = FakeKeys(pygame.K_RIGHT, pygame.K_DOWN)
    for _ in range(frames):
        p.handle_input(fake, tm)
    expected_axis = frames * PLAYER_SPEED / math.sqrt(2)
    assert p._x - 300.0 == pytest.approx(expected_axis, abs=1e-6)
    assert p._y - 300.0 == pytest.approx(expected_axis, abs=1e-6)
    assert math.hypot(p._x - 300.0, p._y - 300.0) == pytest.approx(
        frames * PLAYER_SPEED, abs=1e-6
    )


def test_facing_unchanged_without_input():
    tm = _open_map()
    p = Player(300.0, 300.0)
    p._direction = Player.LEFT
    p.handle_input(FakeKeys(), tm)
    assert p.facing == Player.LEFT
    assert (p._x, p._y) == (300.0, 300.0)
    # Public facing alias reflects the direction constant.
    assert p.facing == p._direction


def test_wall_blocks_movement():
    grid = [[TILE_FLOOR] * 10 for _ in range(10)]
    for row in range(10):
        grid[row][3] = TILE_WALL
    tm = TileMap(grid)
    p = Player(40.0, 40.0)
    _walk_right(p, tm, 100)
    assert p._x > 40.0
    assert p._x < 3 * TILE_SIZE  # never enters wall column 3
    assert corners_clear(p._x, p._y, PLAYER_SIZE, tm)

    x_after = p._x
    _walk_right(p, tm, 10)
    assert p._x == pytest.approx(x_after)


def test_wall_sliding_allows_vertical_movement():
    grid = [[TILE_FLOOR] * 10 for _ in range(10)]
    for row in range(10):
        grid[row][3] = TILE_WALL
    tm = TileMap(grid)
    p = Player(40.0, 40.0)
    fake = FakeKeys(pygame.K_RIGHT, pygame.K_DOWN)
    for _ in range(80):
        p.handle_input(fake, tm)
    assert p._x < 3 * TILE_SIZE          # blocked horizontally
    assert p._y > 40.0 + 100             # still slides downward
    assert corners_clear(p._x, p._y, PLAYER_SIZE, tm)


# --------------------------------------------------------------------------- #
#  Timers, knockback, teleport                                                #
# --------------------------------------------------------------------------- #


def test_attack_timers_tick_down():
    tm = _open_map()
    p = Player(100.0, 100.0)
    p.try_attack()
    assert p.is_attacking is True
    assert p.attack_timer == PLAYER_ATTACK_DURATION
    assert p.attack_cooldown_timer == PLAYER_ATTACK_COOLDOWN

    for _ in range(PLAYER_ATTACK_DURATION - 1):
        p.update_timers(tm)
        assert p.is_attacking is True
    p.update_timers(tm)
    assert p.attack_timer == 0
    assert p.is_attacking is False

    for _ in range(PLAYER_ATTACK_COOLDOWN - PLAYER_ATTACK_DURATION):
        p.update_timers(tm)
    assert p.attack_cooldown_timer == 0
    # Timers never go below zero.
    p.update_timers(tm)
    p.update_timers(tm)
    assert p.attack_timer == 0
    assert p.attack_cooldown_timer == 0
    assert p.invincibility_timer == 0
    assert p.level_up_flash_timer == 0


def test_handle_input_ticks_timers():
    tm = _open_map()
    p = Player(100.0, 100.0)
    p.attack_cooldown_timer = 3
    p.invincibility_timer = 3
    p.level_up_flash_timer = 3
    p.handle_input(FakeKeys(), tm)
    assert p.attack_cooldown_timer == 2
    assert p.invincibility_timer == 2
    assert p.level_up_flash_timer == 2


def test_knockback_moves_player_and_decays():
    tm = _open_map()
    p = Player(100.0, 100.0)
    # Player centre is (114, 114); push from directly left -> moves right.
    p.apply_knockback(50.0, 114.0)
    assert p.knockback_vx == pytest.approx(PLAYER_KNOCKBACK_FORCE)
    assert p.knockback_vy == pytest.approx(0.0)

    p.update_timers(tm)
    expected_x = 100.0 + PLAYER_KNOCKBACK_FORCE
    assert p._x == pytest.approx(expected_x)
    assert p.knockback_vx == pytest.approx(PLAYER_KNOCKBACK_FORCE * PLAYER_KNOCKBACK_FRICTION)
    assert p._y == pytest.approx(100.0)


def test_knockback_stops_at_wall():
    grid = [[TILE_FLOOR] * 10 for _ in range(10)]
    for row in range(10):
        grid[row][4] = TILE_WALL
    tm = TileMap(grid)
    p = Player(100.0, 100.0)
    p.knockback_vx = PLAYER_KNOCKBACK_FORCE
    p.knockback_vy = 0.0
    p.update_timers(tm)
    assert p._x == pytest.approx(100.0)
    assert p.knockback_vx == pytest.approx(0.0)


def test_knockback_below_threshold_is_ignored_and_cleared():
    tm = _open_map()
    p = Player(100.0, 100.0)
    p.knockback_vx = 0.4
    p.knockback_vy = 0.4
    p.update_timers(tm)
    assert (p._x, p._y) == (100.0, 100.0)
    assert (p.knockback_vx, p.knockback_vy) == (0.0, 0.0)


def test_knockback_zeroes_velocity_after_decaying_below_threshold():
    tm = _open_map()
    p = Player(100.0, 100.0)
    p.knockback_vx = 0.6
    p.knockback_vy = 0.0
    p.update_timers(tm)
    assert p._x == pytest.approx(100.6)
    assert p.knockback_vx == 0.0
    assert p.knockback_vy == 0.0


def test_apply_knockback_from_same_point_pushes_down():
    p = Player(100.0, 100.0)
    p.apply_knockback(p.rect.centerx, p.rect.centery)
    assert p.knockback_vx == pytest.approx(0.0)
    assert p.knockback_vy == pytest.approx(PLAYER_KNOCKBACK_FORCE)


def test_teleport_moves_and_clears_knockback_but_preserves_stats():
    p = Player(10.0, 20.0)
    p.hp = 33
    p.invincibility_timer = 7
    p.attack_cooldown_timer = 5
    p._direction = Player.LEFT
    p.knockback_vx = 5.0
    p.knockback_vy = -3.0
    p.add_xp(12)

    p.teleport(123.5, 456.25)

    assert p._x == 123.5
    assert p._y == 456.25
    assert p.rect.topleft == (123, 456)
    assert p.knockback_vx == 0.0
    assert p.knockback_vy == 0.0
    assert p.hp == 33
    assert p.invincibility_timer == 7
    assert p.attack_cooldown_timer == 5
    assert p.facing == Player.LEFT
    assert p.xp == 12


# --------------------------------------------------------------------------- #
#  Attack hitbox and per-swing hit tracking                                   #
# --------------------------------------------------------------------------- #


def test_attack_rect_per_direction():
    p = Player(100.0, 100.0)
    # Default facing is DOWN.
    assert p.facing == Player.DOWN
    assert p.get_attack_rect() == pygame.Rect(
        100, 100 + PLAYER_SIZE, PLAYER_SIZE, PLAYER_ATTACK_RANGE
    )

    p._direction = Player.RIGHT
    assert p.get_attack_rect() == pygame.Rect(
        100 + PLAYER_SIZE, 100, PLAYER_ATTACK_RANGE, PLAYER_SIZE
    )
    p._direction = Player.LEFT
    assert p.get_attack_rect() == pygame.Rect(
        100 - PLAYER_ATTACK_RANGE, 100, PLAYER_ATTACK_RANGE, PLAYER_SIZE
    )
    p._direction = Player.UP
    assert p.get_attack_rect() == pygame.Rect(
        100, 100 - PLAYER_ATTACK_RANGE, PLAYER_SIZE, PLAYER_ATTACK_RANGE
    )


def test_try_attack_respects_cooldown():
    p = Player(0.0, 0.0)
    p.try_attack()
    assert p.is_attacking is True
    p.attack_timer = 5
    p.try_attack()  # cooldown still running -> ignored
    assert p.attack_timer == 5
    assert p.attack_cooldown_timer == PLAYER_ATTACK_COOLDOWN


def test_try_mark_hit_once_per_swing_and_resets_on_new_swing():
    tm = _open_map()
    p = Player(100.0, 100.0)
    enemy = object()
    other = object()

    p.try_attack()
    assert p.try_mark_hit(enemy) is True
    assert p.try_mark_hit(enemy) is False
    assert p.try_mark_hit(other) is True
    assert p.try_mark_hit(other) is False

    # Expire the cooldown, start a new swing -> same enemy can be hit again.
    for _ in range(PLAYER_ATTACK_COOLDOWN):
        p.update_timers(tm)
    p.try_attack()
    assert p.try_mark_hit(enemy) is True


def test_hitbox_is_centered_and_smaller_than_rect():
    p = Player(100.0, 100.0)
    margin = (PLAYER_SIZE - PLAYER_HITBOX_SIZE) // 2
    assert p.hitbox == pygame.Rect(
        100 + margin, 100 + margin, PLAYER_HITBOX_SIZE, PLAYER_HITBOX_SIZE
    )


# --------------------------------------------------------------------------- #
#  Damage, i-frames, XP, leveling                                             #
# --------------------------------------------------------------------------- #


def test_take_damage_returns_true_and_grants_iframes():
    p = Player(0.0, 0.0)
    assert p.take_damage(30) is True
    assert p.hp == PLAYER_MAX_HP - 30
    assert p.invincibility_timer == PLAYER_INVINCIBILITY_FRAMES


def test_take_damage_returns_false_during_iframes():
    p = Player(0.0, 0.0)
    p.invincibility_timer = 10
    assert p.take_damage(30) is False
    assert p.hp == PLAYER_MAX_HP
    assert p.invincibility_timer == 10


def test_take_damage_floors_at_zero_and_reports_death():
    p = Player(0.0, 0.0)
    assert p.take_damage(999) is True
    assert p.hp == 0
    assert p.is_dead is True


def test_take_damage_at_zero_hp_returns_false():
    p = Player(0.0, 0.0)
    p.hp = 0
    p.invincibility_timer = 0
    assert p.take_damage(10) is False
    assert p.hp == 0


def test_take_damage_non_positive_amount_is_noop():
    """M5: zero/negative damage must not hurt or grant i-frames."""
    for amount in (0, -1, -999):
        p = Player(0.0, 0.0)
        assert p.take_damage(amount) is False
        assert p.hp == PLAYER_MAX_HP
        assert p.invincibility_timer == 0


def test_take_damage_when_dead_does_not_grant_iframes(monkeypatch):
    """M5: a corpse hit must be fully inert (no i-frames, no sound)."""
    p = Player(0.0, 0.0)
    p.hp = 0
    p.invincibility_timer = 0
    played = []
    monkeypatch.setattr(
        player_mod.sounds, "play_hit_player", lambda: played.append(True)
    )
    assert p.take_damage(10) is False
    assert p.hp == 0
    assert p.invincibility_timer == 0
    assert played == []


def test_take_damage_plays_hit_sound_once(monkeypatch):
    played = []
    monkeypatch.setattr(
        player_mod.sounds, "play_hit_player", lambda: played.append(True)
    )
    p = Player(0.0, 0.0)
    assert p.take_damage(10) is True
    assert played == [True]
    # Second hit during i-frames is silent.
    assert p.take_damage(10) is False
    assert played == [True]


def test_take_damage_exact_lethal_sets_dead():
    p = Player(0.0, 0.0)
    assert p.take_damage(p.hp) is True
    assert p.hp == 0
    assert p.is_dead is True


def test_add_xp_below_threshold_does_not_level():
    p = Player(0.0, 0.0)
    p.add_xp(PLAYER_BASE_XP_PER_LEVEL - 1)
    assert p.level == 1
    assert p.xp == PLAYER_BASE_XP_PER_LEVEL - 1
    assert p.max_hp == PLAYER_MAX_HP
    assert p.attack_damage == PLAYER_ATTACK_DAMAGE


def test_level_up_grows_stats_and_scales_threshold():
    p = Player(0.0, 0.0)
    p.add_xp(PLAYER_BASE_XP_PER_LEVEL)
    assert p.level == 2
    assert p.xp == 0
    assert p.max_hp == PLAYER_MAX_HP + PLAYER_HP_PER_LEVEL
    assert p.hp == p.max_hp
    assert p.attack_damage == PLAYER_ATTACK_DAMAGE + PLAYER_ATTACK_PER_LEVEL
    assert p.xp_to_next_level == int(
        PLAYER_BASE_XP_PER_LEVEL * (PLAYER_XP_SCALE ** (p.level - 1))
    )
    assert p.level_up_flash_timer == LEVEL_UP_FLASH_DURATION


def test_level_up_heals_but_respects_new_max_hp():
    p = Player(0.0, 0.0)
    p.hp = 50
    p.add_xp(PLAYER_BASE_XP_PER_LEVEL)
    assert p.max_hp == PLAYER_MAX_HP + PLAYER_HP_PER_LEVEL
    assert p.hp == 50 + PLAYER_HP_PER_LEVEL


def test_add_xp_can_chain_multiple_level_ups():
    p = Player(0.0, 0.0)
    level2_cost = PLAYER_BASE_XP_PER_LEVEL
    level3_cost = int(PLAYER_BASE_XP_PER_LEVEL * PLAYER_XP_SCALE)
    p.add_xp(level2_cost + level3_cost + 5)

    assert p.level == 3
    assert p.xp == 5
    assert p.max_hp == PLAYER_MAX_HP + 2 * PLAYER_HP_PER_LEVEL
    assert p.attack_damage == PLAYER_ATTACK_DAMAGE + 2 * PLAYER_ATTACK_PER_LEVEL
    assert p.xp_to_next_level == int(
        PLAYER_BASE_XP_PER_LEVEL * (PLAYER_XP_SCALE ** 2)
    )


# --------------------------------------------------------------------------- #
#  Rendering smoke tests                                                      #
# --------------------------------------------------------------------------- #


def test_player_selects_idle_and_walk_rows_for_facing_direction():
    p = Player(100.0, 100.0)
    assert p._spritesheet is not None
    assert p._spritesheet[0][0].get_size() == (
        PLAYER_SPRITE_SIZE,
        PLAYER_SPRITE_SIZE,
    )
    expected_rows = {
        Player.RIGHT: (1, 9),
        Player.DOWN: (0, 5),
        Player.LEFT: (2, 7),
        Player.UP: (3, 11),
    }
    for direction, (idle_row, walk_row) in expected_rows.items():
        p._direction = direction
        p._moving = False
        p._anim_col = 1
        assert p._current_sprite_frame() is p._spritesheet[idle_row][1]
        p._moving = True
        p._anim_col = 2
        assert p._current_sprite_frame() is p._spritesheet[walk_row][2]


def test_idle_and_walk_animations_advance():
    tm = _open_map()
    p = Player(100.0, 100.0)
    assert p._moving is False
    assert p._anim_col == 0

    for _ in range(PLAYER_IDLE_ANIM_FRAME_TICKS):
        p.handle_input(FakeKeys(), tm)
    assert p._moving is False
    assert p._anim_col == 1

    for _ in range(PLAYER_WALK_ANIM_FRAME_TICKS):
        p.handle_input(FakeKeys(pygame.K_RIGHT), tm)
    assert p._moving is True
    assert p._anim_col == 2


def test_player_draw_uses_sprite_frame_when_available():
    p = Player(100.0, 100.0)
    cam = Camera(2000, 2000)
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    surface.fill((0, 0, 0))

    p.draw(surface, cam)

    frame = p._current_sprite_frame()
    assert frame is not None
    expected = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    expected.fill((0, 0, 0))
    screen_rect = cam.apply(p.rect)
    sprite_rect = frame.get_rect(center=screen_rect.center)
    expected.blit(frame, sprite_rect.topleft)
    assert pygame.image.tobytes(surface, "RGB") == pygame.image.tobytes(expected, "RGB")


def test_player_draw_falls_back_without_spritesheet(monkeypatch):
    monkeypatch.setattr(player_mod.assets, "load_spritesheet", lambda *args: None)
    p = Player(100.0, 100.0)
    assert p._spritesheet is None
    cam = Camera(2000, 2000)
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    surface.fill((0, 0, 0))

    p.draw(surface, cam)

    screen_rect = cam.apply(p.rect)
    assert surface.get_at((screen_rect.x + 2, screen_rect.y + 2))[:3] == PLAYER_COLOR


def test_draw_smoke_while_attacking_and_flashing():
    p = Player(100.0, 100.0)
    cam = Camera(2000, 2000)
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    p.is_attacking = True
    p.level_up_flash_timer = 10

    # Pre-allocated attack surfaces exist with the expected dimensions.
    assert p._attack_surface.get_size() == (PLAYER_ATTACK_RANGE, PLAYER_SIZE)
    assert p._attack_surface_vertical.get_size() == (PLAYER_SIZE, PLAYER_ATTACK_RANGE)

    for direction in (Player.RIGHT, Player.DOWN, Player.LEFT, Player.UP):
        p._direction = direction
        surface.fill((0, 0, 0))
        p.draw(surface, cam)

    # Invincibility flash skips drawing on some frames without error.
    p.invincibility_timer = 6
    p.draw(surface, cam)
