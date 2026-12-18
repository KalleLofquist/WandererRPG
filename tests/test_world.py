# tests/test_world.py — World persistence, reset, spawn, wiring and stats.

import pytest

import world as world_mod
from item import HealthPotion
from maps import build_dungeon_map, build_town_map
from npc import NPC
from player import Player
from quest import DungeonClearQuest
from settings import (
    DUNGEON_ENEMY_DAMAGE,
    DUNGEON_ENEMY_HP,
    DUNGEON_ENEMY_SPEED,
    DUNGEON_ENEMY_XP_VALUE,
    ENEMY_DAMAGE,
    ENEMY_MAX_HP,
    ENEMY_SPEED,
    ENEMY_XP_VALUE,
    ITEM_SIZE,
    MAP_ID_DUNGEON,
    MAP_ID_TOWN,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TILE_SIZE,
)
from tilemap import DUNGEON_THEME, TOWN_THEME
from world import MapState, World, _item_from_spawn, _wire_quest


def _make_world():
    quest = DungeonClearQuest()
    return World(quest), quest, Player(0, 0)


# --------------------------------------------------------------------------- #
#  Building maps on enter                                                     #
# --------------------------------------------------------------------------- #


def test_enter_town_builds_state_and_repositions_player():
    world, quest, player = _make_world()
    player.hp = 42
    player.xp = 13
    player.teleport(999, 999)
    player.knockback_vx = 5.0
    player.knockback_vy = -3.0

    state = world.enter(MAP_ID_TOWN, player)

    town_data = build_town_map()
    assert isinstance(state, MapState)
    assert state.map_id == MAP_ID_TOWN
    assert state.tilemap.theme is TOWN_THEME
    assert state.player_spawn == tuple(town_data['player_spawn'])
    assert state.exit_tiles == town_data['exit_tiles']
    assert len(state.enemies) == len(town_data['enemy_spawns'])
    assert len(state.items) == len(town_data['item_spawns'])
    assert all(isinstance(item, HealthPotion) for item in state.items)
    assert [npc.name for npc in state.npcs] == ['Elder']
    assert state.camera.map_width_px == town_data['map_width'] * TILE_SIZE
    assert state.camera.map_height_px == town_data['map_height'] * TILE_SIZE

    # Player is teleported to spawn; HP/XP carry over; knockback cleared.
    assert player.rect.topleft == state.player_spawn
    assert player.hp == 42
    assert player.xp == 13
    assert player.knockback_vx == 0.0
    assert player.knockback_vy == 0.0


def test_enter_uses_explicit_spawn_override():
    world, quest, player = _make_world()
    spawn = (13 * TILE_SIZE, 33 * TILE_SIZE)

    state = world.enter(MAP_ID_TOWN, player, spawn=spawn)

    assert player.rect.topleft == spawn
    # The map's default spawn is unchanged for normal entries.
    town_data = build_town_map()
    assert state.player_spawn == tuple(town_data['player_spawn'])
    assert state.camera.offset_x == pytest.approx(
        max(
            0.0,
            min(
                player.rect.centerx - SCREEN_WIDTH / 2,
                state.camera.map_width_px - SCREEN_WIDTH,
            ),
        )
    )


def test_town_enemies_use_default_stats():
    world, quest, player = _make_world()
    state = world.enter(MAP_ID_TOWN, player)
    assert state.enemies
    for enemy in state.enemies:
        assert enemy.hp == ENEMY_MAX_HP
        assert enemy.max_hp == ENEMY_MAX_HP
        assert enemy.damage == ENEMY_DAMAGE
        assert enemy._speed == ENEMY_SPEED
        assert enemy.xp_value == ENEMY_XP_VALUE


def test_dungeon_enemy_stats_theme_and_spawn():
    world, quest, player = _make_world()
    state = world.enter(MAP_ID_DUNGEON, player)

    dungeon_data = build_dungeon_map()
    assert state.map_id == MAP_ID_DUNGEON
    assert state.tilemap.theme is DUNGEON_THEME
    assert len(state.enemies) == len(dungeon_data['enemy_spawns']) == 6
    for enemy in state.enemies:
        assert enemy.hp == DUNGEON_ENEMY_HP
        assert enemy.max_hp == DUNGEON_ENEMY_HP
        assert enemy.damage == DUNGEON_ENEMY_DAMAGE
        assert enemy._speed == DUNGEON_ENEMY_SPEED
        assert enemy.xp_value == DUNGEON_ENEMY_XP_VALUE

    assert state.player_spawn == tuple(dungeon_data['player_spawn'])
    assert player.rect.topleft == state.player_spawn
    assert state.npcs == []
    assert len(state.items) == 2
    assert state.exit_tiles[0]['target'] == MAP_ID_TOWN


def test_elder_is_wired_to_the_world_quest():
    world, quest, player = _make_world()
    state = world.enter(MAP_ID_TOWN, player)
    elder = next(npc for npc in state.npcs if npc.name == 'Elder')
    assert getattr(elder, '_quest', None) is quest


# --------------------------------------------------------------------------- #
#  Persistence and reset                                                      #
# --------------------------------------------------------------------------- #


def test_map_state_persists_across_transitions():
    world, quest, player = _make_world()
    town = world.enter(MAP_ID_TOWN, player)

    removed_enemy = town.enemies.pop(0)
    survivor = town.enemies[0]
    survivor.hp = 17
    survivor._x += 6.0
    survivor_pos = (survivor._x, survivor._y)
    collected_item = town.items.pop(0)
    elder = town.npcs[0]
    elder._line_index = 1

    dungeon = world.enter(MAP_ID_DUNGEON, player)
    assert dungeon.map_id == MAP_ID_DUNGEON

    town_again = world.enter(MAP_ID_TOWN, player)
    assert town_again is town
    assert removed_enemy not in town_again.enemies
    assert survivor in town_again.enemies
    assert survivor.hp == 17
    assert (survivor._x, survivor._y) == survivor_pos
    assert collected_item not in town_again.items
    assert len(town_again.items) == 1
    assert town_again.npcs[0] is elder
    assert elder._line_index == 1

    # Dungeon state persists too.
    dungeon.enemies.pop(0)
    dungeon_again = world.enter(MAP_ID_DUNGEON, player)
    assert dungeon_again is dungeon
    assert len(dungeon_again.enemies) == 5


def test_new_world_fully_resets_state():
    world, quest, player = _make_world()
    town = world.enter(MAP_ID_TOWN, player)
    town.enemies.pop(0)
    town.items.pop(0)

    world2, quest2, player2 = _make_world()
    town2 = world2.enter(MAP_ID_TOWN, player2)

    assert quest2 is not quest
    assert town2 is not town
    assert len(town2.enemies) == 5
    assert len(town2.items) == 2
    assert town2.npcs[0]._quest is quest2


def test_reenter_carries_hp_and_primes_camera():
    world, quest, player = _make_world()
    player.max_hp = 120
    player.hp = 37
    player.xp = 55
    player.level = 3

    town = world.enter(MAP_ID_TOWN, player)

    # Corrupt player position/knockback, then re-enter.
    player.teleport(900, 900)
    player.knockback_vx = 4.0
    player.knockback_vy = -2.0

    # Dirty the camera so we can tell snap_to() ran on re-entry.
    town.camera.offset_x = 1234.5
    town.camera.offset_y = 987.5
    town.camera.trigger_shake(10, 30)

    world.enter(MAP_ID_TOWN, player)

    assert player.rect.topleft == town.player_spawn
    assert player.hp == 37
    assert player.max_hp == 120
    assert player.xp == 55
    assert player.level == 3
    assert player.knockback_vx == 0.0
    assert player.knockback_vy == 0.0

    # Camera snapped (not lerped) to the spawn and shake was cleared.
    expected_x = max(
        0.0,
        min(
            player.rect.centerx - SCREEN_WIDTH / 2,
            town.camera.map_width_px - SCREEN_WIDTH,
        ),
    )
    expected_y = max(
        0.0,
        min(
            player.rect.centery - SCREEN_HEIGHT / 2,
            town.camera.map_height_px - SCREEN_HEIGHT,
        ),
    )
    assert town.camera.offset_x == pytest.approx(expected_x)
    assert town.camera.offset_y == pytest.approx(expected_y)
    assert town.camera.shake_duration == 0
    assert town.camera.shake_offset_x == 0.0
    assert town.camera.shake_offset_y == 0.0


def test_revisit_snaps_camera_to_spawn_from_far_away():
    """H1: revisiting a cached map must re-centre the camera on the player."""
    world, quest, player = _make_world()
    town = world.enter(MAP_ID_TOWN, player)

    # Move the player to a spot whose snapped camera offset is non-zero, then
    # leave the map so the camera retains that far-away offset.
    player.teleport(1000, 800)
    town.camera.snap_to(player.rect)
    far_offset = (town.camera.offset_x, town.camera.offset_y)
    assert far_offset != (0.0, 0.0)

    world.enter(MAP_ID_DUNGEON, player)
    town_again = world.enter(MAP_ID_TOWN, player)

    assert town_again is town
    # Player is back at spawn and the camera is showing that spawn, not the
    # old far-away offset.
    assert player.rect.topleft == town.player_spawn
    assert (town.camera.offset_x, town.camera.offset_y) != far_offset
    on_screen = town.camera.apply(player.rect)
    assert 0 <= on_screen.centerx <= SCREEN_WIDTH
    assert 0 <= on_screen.centery <= SCREEN_HEIGHT


def test_enter_unknown_map_raises_value_error():
    """M2: an unknown map id must fail loudly, not silently build the town."""
    world, quest, player = _make_world()
    with pytest.raises(ValueError, match="Unknown map id"):
        world.enter("nowhere", player)
    # The bad id must not have been cached.
    assert "nowhere" not in world._maps


def test_build_map_unknown_id_does_not_mutate_cache():
    world, quest, player = _make_world()
    with pytest.raises(ValueError):
        world._build_map("bogus")
    assert world._maps == {}


def test_enter_switches_ambient_music(monkeypatch):
    calls = []
    monkeypatch.setattr(
        world_mod.sounds, "play_music_town", lambda: calls.append("town")
    )
    monkeypatch.setattr(
        world_mod.sounds, "play_music_dungeon", lambda: calls.append("dungeon")
    )

    world, quest, player = _make_world()
    world.enter(MAP_ID_TOWN, player)
    world.enter(MAP_ID_DUNGEON, player)
    world.enter(MAP_ID_TOWN, player)
    assert calls == ["town", "dungeon", "town"]


# --------------------------------------------------------------------------- #
#  Helpers                                                                    #
# --------------------------------------------------------------------------- #


def test_item_from_spawn_builds_health_potion():
    item = _item_from_spawn(3, 4, 'health_potion')
    assert isinstance(item, HealthPotion)
    assert item.rect.topleft == (
        3 * TILE_SIZE + (TILE_SIZE - ITEM_SIZE) // 2,
        4 * TILE_SIZE + (TILE_SIZE - ITEM_SIZE) // 2,
    )


def test_item_from_spawn_rejects_unknown_type():
    with pytest.raises(ValueError):
        _item_from_spawn(0, 0, 'not_an_item')


def test_wire_quest_only_targets_elder():
    quest = DungeonClearQuest()
    elder = NPC(0, 0, 'Elder', [])
    guard = NPC(1, 1, 'Guard', [])

    _wire_quest([guard, elder], quest)

    assert elder._quest is quest
    assert getattr(guard, '_quest', None) is None

    # No Elder present is fine.
    _wire_quest([guard], quest)
