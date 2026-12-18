# tests/test_combat.py — player/enemy combat resolution, XP and quest routing.

import pytest

from camera import Camera
from combat import resolve_combat
from enemy import Enemy
from particles import ParticleManager
from player import Player
from quest import DungeonClearQuest, STATE_COMPLETE
from settings import (
    ENEMY_ATTACK_COOLDOWN,
    ENEMY_DAMAGE,
    ENEMY_MAX_HP,
    MAP_ID_DUNGEON,
    MAP_ID_TOWN,
    PLAYER_ATTACK_DAMAGE,
    PLAYER_KNOCKBACK_FORCE,
    PLAYER_MAX_HP,
    TILE_FLOOR,
    TILE_WALL,
)
from tilemap import TileMap


def _setup(player_pos=(100.0, 100.0), enemy_pos=(140.0, 102.0), enemy_hp=None, xp_value=None):
    player = Player(*player_pos)
    player._direction = Player.RIGHT
    enemy = Enemy(enemy_pos[0], enemy_pos[1], (1, 1), (2, 2), hp=enemy_hp, xp_value=xp_value)
    cam = Camera(2000, 2000)
    pm = ParticleManager()
    return player, enemy, cam, pm


# --------------------------------------------------------------------------- #
#  Player hitting enemies                                                     #
# --------------------------------------------------------------------------- #


def test_player_attack_hits_enemy_once_with_feedback():
    player, enemy, cam, pm = _setup()
    player.try_attack()

    dead = resolve_combat(player, [enemy], cam, pm, quest=None, current_map_id=MAP_ID_TOWN)

    assert dead == []
    assert enemy.hp == ENEMY_MAX_HP - PLAYER_ATTACK_DAMAGE
    assert cam.shake_duration == 10
    assert cam.shake_intensity == 4
    assert len(pm.particles) == 5
    assert enemy.knockback_vx > 0  # pushed away from the player
    assert player.hp == PLAYER_MAX_HP  # enemy did not reach the player


def test_enemy_hit_only_once_per_swing():
    player, enemy, cam, pm = _setup()
    player.try_attack()

    resolve_combat(player, [enemy], cam, pm)
    hp_after_first = enemy.hp
    resolve_combat(player, [enemy], cam, pm)
    assert enemy.hp == hp_after_first == ENEMY_MAX_HP - PLAYER_ATTACK_DAMAGE


def test_new_swing_can_hit_same_enemy_again():
    player, enemy, cam, pm = _setup()
    player.try_attack()
    resolve_combat(player, [enemy], cam, pm)

    player.attack_cooldown_timer = 0
    player.try_attack()
    resolve_combat(player, [enemy], cam, pm)
    assert enemy.hp == ENEMY_MAX_HP - 2 * PLAYER_ATTACK_DAMAGE


def test_player_attack_out_of_range_does_nothing():
    player, enemy, cam, pm = _setup(enemy_pos=(180.0, 102.0))
    player.try_attack()
    resolve_combat(player, [enemy], cam, pm)
    assert enemy.hp == ENEMY_MAX_HP
    assert enemy.knockback_vx == 0.0
    assert cam.shake_duration == 0
    assert pm.particles == []


def test_player_not_attacking_does_not_hit():
    player, enemy, cam, pm = _setup()
    resolve_combat(player, [enemy], cam, pm)
    assert enemy.hp == ENEMY_MAX_HP


def test_player_attack_blocked_by_wall_tilemap():
    grid = [[TILE_FLOOR] * 6 for _ in range(3)]
    for row in range(3):
        grid[row][2] = TILE_WALL
    tm = TileMap(grid)

    player = Player(32.0, 32.0)
    player._direction = Player.RIGHT
    enemy = Enemy(96.0, 32.0, (3, 1), (4, 1))
    cam = Camera(2000, 2000)
    pm = ParticleManager()
    player.try_attack()

    dead = resolve_combat(player, [enemy], cam, pm, tilemap=tm)

    assert dead == []
    assert enemy.hp == ENEMY_MAX_HP
    assert cam.shake_duration == 0
    assert pm.particles == []


def test_player_attack_with_clear_line_of_sight_hits():
    tm = TileMap([[TILE_FLOOR] * 6 for _ in range(3)])

    player = Player(32.0, 32.0)
    player._direction = Player.RIGHT
    enemy = Enemy(96.0, 32.0, (3, 1), (4, 1))
    cam = Camera(2000, 2000)
    pm = ParticleManager()
    player.try_attack()

    dead = resolve_combat(player, [enemy], cam, pm, tilemap=tm)

    assert dead == []
    assert enemy.hp == ENEMY_MAX_HP - PLAYER_ATTACK_DAMAGE


# --------------------------------------------------------------------------- #
#  Kills, XP and quest routing                                                #
# --------------------------------------------------------------------------- #


def test_kill_returns_enemy_grants_xp_and_bursts_particles():
    player, enemy, cam, pm = _setup(enemy_hp=10, xp_value=35)
    player.try_attack()

    dead = resolve_combat(player, [enemy], cam, pm, quest=None, current_map_id=MAP_ID_TOWN)

    assert dead == [enemy]
    assert enemy.is_dead is True
    assert player.xp == 35
    # 5 hit particles + 20 death burst particles.
    assert len(pm.particles) == 25


def test_dungeon_kill_routes_to_active_quest():
    quest = DungeonClearQuest()
    quest.accept()
    player, enemy, cam, pm = _setup(enemy_hp=10)

    player.try_attack()
    dead = resolve_combat(
        player, [enemy], cam, pm, quest=quest, current_map_id=MAP_ID_DUNGEON
    )
    assert dead == [enemy]
    assert quest.kills_current == 1


def test_town_kill_does_not_advance_quest():
    quest = DungeonClearQuest()
    quest.accept()
    player, enemy, cam, pm = _setup(enemy_hp=10)

    player.try_attack()
    resolve_combat(player, [enemy], cam, pm, quest=quest, current_map_id=MAP_ID_TOWN)
    assert quest.kills_current == 0


def test_dungeon_kills_complete_quest_after_target():
    quest = DungeonClearQuest()
    quest.accept()
    for _ in range(quest.kills_needed):
        player, enemy, cam, pm = _setup(enemy_hp=10)
        player.try_attack()
        resolve_combat(
            player, [enemy], cam, pm, quest=quest, current_map_id=MAP_ID_DUNGEON
        )
    assert quest.state == STATE_COMPLETE


def test_dungeon_kill_without_quest_is_safe():
    player, enemy, cam, pm = _setup(enemy_hp=10)
    player.try_attack()
    dead = resolve_combat(
        player, [enemy], cam, pm, quest=None, current_map_id=MAP_ID_DUNGEON
    )
    assert dead == [enemy]


def test_already_dead_enemy_is_not_hit_or_rewarded():
    quest = DungeonClearQuest()
    quest.accept()
    player, enemy, cam, pm = _setup(enemy_hp=10, xp_value=35)
    enemy.hp = 0
    player.try_attack()

    dead = resolve_combat(
        player, [enemy], cam, pm, quest=quest, current_map_id=MAP_ID_DUNGEON
    )

    assert dead == []
    assert player.xp == 0
    assert quest.kills_current == 0
    assert enemy.knockback_vx == 0.0
    assert cam.shake_duration == 0
    assert pm.particles == []


def test_dead_enemy_not_rewarded_twice_if_list_not_pruned():
    quest = DungeonClearQuest()
    quest.accept()
    player, enemy, cam, pm = _setup(enemy_hp=10, xp_value=35)
    player.try_attack()

    first_dead = resolve_combat(
        player, [enemy], cam, pm, quest=quest, current_map_id=MAP_ID_DUNGEON
    )
    assert first_dead == [enemy]
    assert player.xp == 35
    assert quest.kills_current == 1

    # New swing while the caller still passes the dead enemy in the list.
    player.attack_cooldown_timer = 0
    player.try_attack()
    second_dead = resolve_combat(
        player, [enemy], cam, pm, quest=quest, current_map_id=MAP_ID_DUNGEON
    )
    assert second_dead == []
    assert player.xp == 35
    assert quest.kills_current == 1


# --------------------------------------------------------------------------- #
#  Enemy attacking the player (i-frame gating & cooldown)                     #
# --------------------------------------------------------------------------- #


def _enemy_attacking_player():
    # Enemy at (100,100) facing DOWN: attack rect = (100, 132, 32, 30).
    # Player at (100,135): hitbox (margin 6) = (106,141,16,16) -> overlaps.
    player = Player(100.0, 135.0)
    enemy = Enemy(100.0, 100.0, (1, 1), (2, 2))
    enemy._direction = Enemy.DOWN
    cam = Camera(2000, 2000)
    pm = ParticleManager()
    return player, enemy, cam, pm


def test_iframes_gate_damage_shake_knockback_and_enemy_cooldown():
    player, enemy, cam, pm = _enemy_attacking_player()
    player.invincibility_timer = 10

    resolve_combat(player, [enemy], cam, pm)

    assert player.hp == PLAYER_MAX_HP
    assert enemy.attack_cooldown_timer == 0       # cooldown stays unspent
    assert cam.shake_duration == 0
    assert player.knockback_vx == 0.0
    assert player.knockback_vy == 0.0


def test_enemy_hit_applies_damage_shake_knockback_and_cooldown():
    player, enemy, cam, pm = _enemy_attacking_player()
    player.invincibility_timer = 0

    resolve_combat(player, [enemy], cam, pm)

    assert player.hp == PLAYER_MAX_HP - ENEMY_DAMAGE
    assert player.invincibility_timer > 0
    assert enemy.attack_cooldown_timer == ENEMY_ATTACK_COOLDOWN
    assert enemy.attack_visual_timer > 0
    assert cam.shake_duration == 15
    assert cam.shake_intensity == 8
    # Pushed away from the enemy (enemy is above -> pushed down).
    assert player.knockback_vy > 0
    assert ((player.knockback_vx ** 2 + player.knockback_vy ** 2) ** 0.5) == pytest.approx(
        PLAYER_KNOCKBACK_FORCE
    )


def test_enemy_on_cooldown_does_not_attack():
    player, enemy, cam, pm = _enemy_attacking_player()
    enemy.attack_cooldown_timer = 5

    resolve_combat(player, [enemy], cam, pm)

    assert player.hp == PLAYER_MAX_HP
    assert cam.shake_duration == 0
    assert enemy.attack_cooldown_timer == 5  # untouched until enemy.update ticks


def test_dead_enemy_does_not_attack():
    player, enemy, cam, pm = _enemy_attacking_player()
    enemy.hp = 0

    resolve_combat(player, [enemy], cam, pm)

    assert player.hp == PLAYER_MAX_HP
    assert cam.shake_duration == 0
    assert enemy.attack_cooldown_timer == 0


def test_enemy_attack_uses_player_hitbox_not_visual_rect():
    # Enemy at (100,100) facing RIGHT: attack rect = (132,100,20,32).
    # Player visual rect (150,127,28,28) overlaps that rect, but the centred
    # 16x16 hitbox (156,133,16,16) does not (and the enemy body does not overlap).
    player = Player(150.0, 127.0)
    enemy = Enemy(100.0, 100.0, (1, 1), (2, 2))
    enemy._direction = Enemy.RIGHT
    cam = Camera(2000, 2000)
    pm = ParticleManager()

    assert enemy.get_attack_rect().colliderect(player.rect) is True
    assert enemy.get_attack_rect().colliderect(player.hitbox) is False
    assert enemy.rect.colliderect(player.hitbox) is False

    resolve_combat(player, [enemy], cam, pm)
    assert player.hp == PLAYER_MAX_HP
    assert cam.shake_duration == 0


def test_overlapping_enemy_can_still_attack_player():
    # If the player walks into an enemy, sharing the same spot must not make
    # the enemy harmless.
    player = Player(100.0, 100.0)
    enemy = Enemy(100.0, 100.0, (1, 1), (2, 2))
    enemy._direction = Enemy.DOWN
    cam = Camera(2000, 2000)
    pm = ParticleManager()

    assert enemy.rect.colliderect(player.hitbox) is True

    resolve_combat(player, [enemy], cam, pm)
    assert player.hp == PLAYER_MAX_HP - ENEMY_DAMAGE


def test_stationary_player_takes_repeated_hits_until_dead():
    tm = TileMap([[TILE_FLOOR] * 40 for _ in range(20)])
    player = Player(400.0, 200.0)
    enemy = Enemy(250.0, 200.0, (5, 5), (9, 5))
    cam = Camera(2000, 2000)
    pm = ParticleManager()

    class NoKeys:
        def __getitem__(self, key):
            return False

    hits = 0
    previous_hp = player.hp
    for _ in range(1500):
        player.handle_input(NoKeys(), tm)
        enemy.update(player.rect, tm)
        resolve_combat(player, [enemy], cam, pm, tilemap=tm)
        if player.hp < previous_hp:
            hits += 1
            previous_hp = player.hp
        if player.is_dead:
            break

    assert player.is_dead is True
    assert hits == PLAYER_MAX_HP // ENEMY_DAMAGE
