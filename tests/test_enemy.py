# tests/test_enemy.py — enemy AI states, attack rect, knockback and rendering.

import math

import pygame
import pytest

from camera import Camera
from enemy import Enemy, STATE_CHASE, STATE_PATROL
from settings import (
    ENEMY_ATTACK_COOLDOWN,
    ENEMY_ATTACK_RANGE,
    ENEMY_COLOR,
    ENEMY_DAMAGE,
    ENEMY_DETECT_RADIUS,
    ENEMY_HIT_COLOR,
    ENEMY_HIT_FLASH_FRAMES,
    ENEMY_KNOCKBACK_FORCE,
    ENEMY_KNOCKBACK_FRICTION,
    ENEMY_LOSE_RADIUS,
    ENEMY_MAX_HP,
    ENEMY_SIZE,
    ENEMY_SPEED,
    ENEMY_WAYPOINT_ARRIVE_DIST,
    ENEMY_XP_VALUE,
    HUD_HP_BAR_BG_COLOR,
    PLAYER_HITBOX_SIZE,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TILE_FLOOR,
    TILE_SIZE,
    TILE_WALL,
)
from tilemap import TileMap

FAR_PLAYER = pygame.Rect(5000, 5000, 28, 28)


def _open_map(cols=40, rows=40):
    return TileMap([[TILE_FLOOR] * cols for _ in range(rows)])


def _player_rect_at(center_x, center_y):
    return pygame.Rect(center_x - 14, center_y - 14, 28, 28)


# --------------------------------------------------------------------------- #
#  Construction and stats                                                     #
# --------------------------------------------------------------------------- #


def test_defaults_and_waypoint_conversion():
    e = Enemy(5 * TILE_SIZE, 6 * TILE_SIZE, (4, 3), (8, 3))
    assert e.rect == pygame.Rect(5 * TILE_SIZE, 6 * TILE_SIZE, ENEMY_SIZE, ENEMY_SIZE)
    assert e.hp == ENEMY_MAX_HP
    assert e.max_hp == ENEMY_MAX_HP
    assert e.damage == ENEMY_DAMAGE
    assert e._speed == ENEMY_SPEED
    assert e.xp_value == ENEMY_XP_VALUE
    assert e.state == STATE_PATROL
    assert e._waypoints == [
        (4 * TILE_SIZE, 3 * TILE_SIZE),
        (8 * TILE_SIZE, 3 * TILE_SIZE),
    ]
    assert e.is_dead is False
    assert e._direction == Enemy.DOWN


def test_custom_stats_override_defaults():
    e = Enemy(0, 0, (1, 1), (2, 2), hp=80, speed=2.0, damage=15, xp_value=35)
    assert e.hp == 80
    assert e.max_hp == 80
    assert e._speed == 2.0
    assert e.damage == 15
    assert e.xp_value == 35


# --------------------------------------------------------------------------- #
#  Patrol / chase AI                                                          #
# --------------------------------------------------------------------------- #


def test_patrol_switches_waypoint_on_arrival_and_moves_between():
    tm = _open_map()
    # Spawn exactly on waypoint 0 (tile 5,5).
    e = Enemy(5 * TILE_SIZE, 5 * TILE_SIZE, (5, 5), (9, 5))

    e.update(FAR_PLAYER, tm)
    assert e.state == STATE_PATROL
    # Already within arrival distance of waypoint 0 -> switches to waypoint 1.
    assert e._waypoint_index == 1
    assert e._x == pytest.approx(5 * TILE_SIZE)

    start_x = e._x
    for _ in range(10):
        e.update(FAR_PLAYER, tm)
    assert e._x > start_x
    assert e._direction == Enemy.RIGHT

    # Keep walking until it arrives at waypoint 1 and switches back.
    switched = False
    for _ in range(300):
        e.update(FAR_PLAYER, tm)
        if e._waypoint_index == 0:
            switched = True
            break
    assert switched is True
    end_x = 9 * TILE_SIZE
    assert e._x == pytest.approx(end_x, abs=ENEMY_WAYPOINT_ARRIVE_DIST + ENEMY_SPEED + 1e-6)


def test_patrol_switches_waypoint_when_stuck():
    grid = [[TILE_WALL] * 5 for _ in range(5)]
    grid[2][2] = TILE_FLOOR
    tm = TileMap(grid)
    # Enemy box exactly covers the single floor tile (2,2).
    e = Enemy(2 * TILE_SIZE, 2 * TILE_SIZE, (2, 2), (4, 4))

    e.update(FAR_PLAYER, tm)  # at waypoint 0 -> switch to waypoint 1
    assert e._waypoint_index == 1
    e.update(FAR_PLAYER, tm)  # blocked on both axes -> switch back to 0
    assert e._waypoint_index == 0
    assert e.rect.topleft == (2 * TILE_SIZE, 2 * TILE_SIZE)


def test_patrol_switches_waypoint_when_sliding_along_wall_without_progress():
    grid = [[TILE_FLOOR] * 7 for _ in range(5)]
    grid[2][3] = TILE_WALL
    tm = TileMap(grid)
    e = Enemy(2 * TILE_SIZE, 2 * TILE_SIZE, (2, 2), (4, 2))

    e.update(FAR_PLAYER, tm)  # at waypoint 0 -> switch to waypoint 1
    assert e._waypoint_index == 1

    start = (e._x, e._y)
    e.update(FAR_PLAYER, tm)  # x blocked by wall, y step is zero -> no progress
    assert e._waypoint_index == 0
    assert (e._x, e._y) == pytest.approx(start)


def test_detects_player_within_detect_radius():
    tm = _open_map()
    e = Enemy(5 * TILE_SIZE, 5 * TILE_SIZE, (5, 5), (9, 5))
    # Enemy centre: (5*32 + 16, 5*32 + 16) = (176, 176).
    player = _player_rect_at(176 + ENEMY_DETECT_RADIUS - 10, 176)
    e.update(player, tm)
    assert e.state == STATE_CHASE


def test_stays_patrolling_when_player_far():
    tm = _open_map()
    e = Enemy(5 * TILE_SIZE, 5 * TILE_SIZE, (5, 5), (9, 5))
    player = _player_rect_at(176 + ENEMY_DETECT_RADIUS + 10, 176)
    e.update(player, tm)
    assert e.state == STATE_PATROL


def test_chase_gives_up_beyond_lose_radius():
    tm = _open_map()
    # Between detect and lose radius -> chase persists.
    e = Enemy(5 * TILE_SIZE, 5 * TILE_SIZE, (5, 5), (9, 5))
    e.state = STATE_CHASE
    mid = int((ENEMY_DETECT_RADIUS + ENEMY_LOSE_RADIUS) / 2)
    e.update(_player_rect_at(176 + mid, 176), tm)
    assert e.state == STATE_CHASE

    # Beyond lose radius -> back to patrol.
    e2 = Enemy(5 * TILE_SIZE, 5 * TILE_SIZE, (5, 5), (9, 5))
    e2.state = STATE_CHASE
    e2.update(_player_rect_at(int(176 + ENEMY_LOSE_RADIUS + 20), 176), tm)
    assert e2.state == STATE_PATROL


def test_enemy_cannot_detect_player_through_wall():
    grid = [[TILE_FLOOR] * 10 for _ in range(5)]
    for row in range(5):
        grid[row][5] = TILE_WALL
    tm = TileMap(grid)
    e = Enemy(3 * TILE_SIZE, 2 * TILE_SIZE, (2, 2), (4, 2))
    player = _player_rect_at(
        7 * TILE_SIZE + TILE_SIZE // 2,
        2 * TILE_SIZE + TILE_SIZE // 2,
    )

    e.update(player, tm)

    assert e.state == STATE_PATROL


def test_enemy_loses_chase_when_line_of_sight_is_blocked():
    grid = [[TILE_FLOOR] * 10 for _ in range(5)]
    for row in range(5):
        grid[row][5] = TILE_WALL
    tm = TileMap(grid)
    e = Enemy(3 * TILE_SIZE, 2 * TILE_SIZE, (2, 2), (4, 2))
    e.state = STATE_CHASE
    player = _player_rect_at(
        7 * TILE_SIZE + TILE_SIZE // 2,
        2 * TILE_SIZE + TILE_SIZE // 2,
    )

    e.update(player, tm)

    assert e.state == STATE_PATROL


def test_enemy_detects_player_with_clear_line_of_sight_on_wall_map():
    grid = [[TILE_FLOOR] * 10 for _ in range(5)]
    for row in range(5):
        grid[row][5] = TILE_WALL
    tm = TileMap(grid)
    e = Enemy(3 * TILE_SIZE, 2 * TILE_SIZE, (2, 2), (4, 2))
    player = _player_rect_at(
        TILE_SIZE + TILE_SIZE // 2,
        2 * TILE_SIZE + TILE_SIZE // 2,
    )

    e.update(player, tm)

    assert e.state == STATE_CHASE


def test_chase_moves_toward_player():
    tm = _open_map()
    e = Enemy(5 * TILE_SIZE, 5 * TILE_SIZE, (5, 5), (9, 5))
    e.state = STATE_CHASE
    # 200px to the right: within lose radius, outside detect radius.
    player = _player_rect_at(176 + 200, 176)
    start_dist = math.hypot(176 - player.centerx, 176 - player.centery)
    start_x = e._x

    for _ in range(10):
        e.update(player, tm)

    assert e.state == STATE_CHASE
    assert e._x > start_x
    assert e._direction == Enemy.RIGHT
    end_dist = math.hypot(e.rect.centerx - player.centerx, e.rect.centery - player.centery)
    assert end_dist < start_dist


def test_chase_stops_adjacent_and_remains_in_attack_range():
    tm = _open_map()
    player = pygame.Rect(200, 200, 28, 28)
    hitbox = pygame.Rect(0, 0, PLAYER_HITBOX_SIZE, PLAYER_HITBOX_SIZE)
    hitbox.center = player.center
    e = Enemy(100, 200, (5, 5), (9, 5))
    e.state = STATE_CHASE

    for _ in range(200):
        e.update(player, tm)

    # Enemy stops just outside the player's hitbox instead of walking underneath.
    assert not e.rect.colliderect(hitbox)
    assert e.rect.right <= hitbox.left
    assert hitbox.left - e.rect.right <= ENEMY_SPEED + 1
    # From that adjacent position its frontal attack still reaches the hitbox.
    assert e.get_attack_rect().colliderect(hitbox)
    assert e.can_attack_player(hitbox) is True


@pytest.mark.parametrize(
    "tx, ty, expected_direction",
    [
        (400, 0, Enemy.RIGHT),
        (-400, 0, Enemy.LEFT),
        (0, 400, Enemy.DOWN),
        (0, -400, Enemy.UP),
    ],
)
def test_move_toward_updates_facing(tx, ty, expected_direction):
    tm = _open_map()
    e = Enemy(5 * TILE_SIZE, 5 * TILE_SIZE, (5, 5), (9, 5))
    e._move_toward(e._x + tx, e._y + ty, tm)
    assert e._direction == expected_direction


# --------------------------------------------------------------------------- #
#  Combat: attack rect, cooldown, damage, knockback                           #
# --------------------------------------------------------------------------- #


def test_attack_rect_per_direction_uses_constant():
    e = Enemy(100.0, 100.0, (1, 1), (2, 2))
    r = e.rect
    assert r == pygame.Rect(100, 100, ENEMY_SIZE, ENEMY_SIZE)

    e._direction = Enemy.DOWN
    assert e.get_attack_rect() == pygame.Rect(
        100, 100 + ENEMY_SIZE, ENEMY_SIZE, ENEMY_ATTACK_RANGE
    )
    e._direction = Enemy.RIGHT
    assert e.get_attack_rect() == pygame.Rect(
        100 + ENEMY_SIZE, 100, ENEMY_ATTACK_RANGE, ENEMY_SIZE
    )
    e._direction = Enemy.LEFT
    assert e.get_attack_rect() == pygame.Rect(
        100 - ENEMY_ATTACK_RANGE, 100, ENEMY_ATTACK_RANGE, ENEMY_SIZE
    )
    e._direction = Enemy.UP
    assert e.get_attack_rect() == pygame.Rect(
        100, 100 - ENEMY_ATTACK_RANGE, ENEMY_SIZE, ENEMY_ATTACK_RANGE
    )


def test_can_attack_player_inside_vs_outside_range():
    e = Enemy(100.0, 100.0, (1, 1), (2, 2))
    e._direction = Enemy.RIGHT
    attack = e.get_attack_rect()  # x: 132..161

    # 1px overlap inside the range boundary.
    inside = pygame.Rect(attack.right - 1, 100, 10, 10)
    assert e.can_attack_player(inside) is True

    # Directly touching (no overlap) is outside range.
    outside = pygame.Rect(attack.right, 100, 10, 10)
    assert e.can_attack_player(outside) is False

    # Behind the enemy is never in the frontal rect.
    behind = pygame.Rect(90, 100, 10, 10)
    assert e.can_attack_player(behind) is False


def test_can_attack_player_respects_cooldown():
    e = Enemy(100.0, 100.0, (1, 1), (2, 2))
    e._direction = Enemy.RIGHT
    inside = pygame.Rect(132, 100, 10, 10)
    e.attack_cooldown_timer = 1
    assert e.can_attack_player(inside) is False
    e.attack_cooldown_timer = 0
    assert e.can_attack_player(inside) is True


def test_do_attack_sets_cooldown_and_visual():
    e = Enemy(100.0, 100.0, (1, 1), (2, 2))
    e.do_attack()
    assert e.attack_cooldown_timer == ENEMY_ATTACK_COOLDOWN
    assert e.attack_visual_timer == 10


def test_take_damage_floors_at_zero_and_triggers_flash():
    e = Enemy(0, 0, (1, 1), (2, 2), hp=20)
    e.take_damage(15)
    assert e.hp == 5
    assert e._hit_flash_timer == ENEMY_HIT_FLASH_FRAMES
    e.take_damage(50)
    assert e.hp == 0
    assert e.is_dead is True


def test_timers_tick_down_and_floor_at_zero():
    tm = _open_map()
    e = Enemy(5 * TILE_SIZE, 5 * TILE_SIZE, (5, 5), (9, 5))
    e.attack_cooldown_timer = 2
    e._hit_flash_timer = 1
    e.attack_visual_timer = 3

    e.update(FAR_PLAYER, tm)
    assert e.attack_cooldown_timer == 1
    assert e._hit_flash_timer == 0
    assert e.attack_visual_timer == 2

    e.update(FAR_PLAYER, tm)
    e.update(FAR_PLAYER, tm)
    assert e.attack_cooldown_timer == 0
    assert e._hit_flash_timer == 0
    assert e.attack_visual_timer == 0


def test_apply_knockback_pushes_away_from_source():
    e = Enemy(100.0, 100.0, (1, 1), (2, 2))
    # Enemy centre is (116, 116); push from directly left.
    e.apply_knockback(50.0, 116.0)
    assert e.knockback_vx == pytest.approx(ENEMY_KNOCKBACK_FORCE)
    assert e.knockback_vy == pytest.approx(0.0)

    # Zero distance falls back to a downward push.
    e2 = Enemy(100.0, 100.0, (1, 1), (2, 2))
    e2.apply_knockback(e2.rect.centerx, e2.rect.centery)
    assert e2.knockback_vx == pytest.approx(0.0)
    assert e2.knockback_vy == pytest.approx(ENEMY_KNOCKBACK_FORCE)


def test_knockback_moves_enemy_and_applies_friction():
    tm = _open_map()
    e = Enemy(5 * TILE_SIZE, 5 * TILE_SIZE, (5, 5), (5, 5))
    e.knockback_vx = ENEMY_KNOCKBACK_FORCE
    e.knockback_vy = 0.0
    start_x = e._x
    start_y = e._y

    e.update(FAR_PLAYER, tm)

    # Knockback moves the enemy right; patrol AI may pull it back slightly
    # toward its waypoint, but net displacement is dominated by knockback.
    assert e._x > start_x + ENEMY_KNOCKBACK_FORCE / 2
    assert e.knockback_vx == pytest.approx(ENEMY_KNOCKBACK_FORCE * ENEMY_KNOCKBACK_FRICTION)
    assert e._y == pytest.approx(start_y)


def test_knockback_below_threshold_is_ignored_and_cleared():
    tm = _open_map()
    e = Enemy(5 * TILE_SIZE, 5 * TILE_SIZE, (5, 5), (9, 5))
    e.knockback_vx = 0.4
    e.knockback_vy = 0.4

    e.update(FAR_PLAYER, tm)

    assert (e._x, e._y) == (5 * TILE_SIZE, 5 * TILE_SIZE)
    assert (e.knockback_vx, e.knockback_vy) == (0.0, 0.0)


def test_knockback_blocked_by_wall_zeroes_velocity():
    grid = [[TILE_WALL] * 5 for _ in range(5)]
    grid[2][2] = TILE_FLOOR
    tm = TileMap(grid)
    e = Enemy(2 * TILE_SIZE, 2 * TILE_SIZE, (2, 2), (2, 2))
    e.knockback_vx = 10.0
    e.knockback_vy = 0.0

    e.update(FAR_PLAYER, tm)

    assert e.rect.topleft == (2 * TILE_SIZE, 2 * TILE_SIZE)
    assert e.knockback_vx == 0.0


# --------------------------------------------------------------------------- #
#  Rendering                                                                  #
# --------------------------------------------------------------------------- #


def test_draw_body_hit_flash_hp_bar_and_strike_visual():
    cam = Camera(2000, 2000)
    e = Enemy(100.0, 100.0, (1, 1), (2, 2))
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))

    # Normal body.
    surface.fill((0, 0, 0))
    e.draw(surface, cam)
    assert surface.get_at((102, 102))[:3] == ENEMY_COLOR

    # Hit flash turns the body white.
    e.take_damage(30)
    surface.fill((0, 0, 0))
    e.draw(surface, cam)
    assert surface.get_at((102, 102))[:3] == ENEMY_HIT_COLOR

    # HP bar: 30/60 -> half fill.
    bar_y = 100 - 4 - 2
    assert surface.get_at((105, bar_y + 1))[:3] == ENEMY_COLOR
    assert surface.get_at((125, bar_y + 1))[:3] == HUD_HP_BAR_BG_COLOR

    # Attack strike visual renders red in the attack rect.
    e._direction = Enemy.RIGHT
    e.attack_visual_timer = 10
    e._hit_flash_timer = 0
    surface.fill((0, 0, 0))
    e.draw(surface, cam)
    strike = e.get_attack_rect()
    assert surface.get_at((strike.centerx, strike.centery))[:3] == (255, 0, 0)

    # Without the visual timer the strike area stays background.
    e.attack_visual_timer = 0
    surface.fill((0, 0, 0))
    e.draw(surface, cam)
    assert surface.get_at((strike.centerx, strike.centery))[:3] == (0, 0, 0)
