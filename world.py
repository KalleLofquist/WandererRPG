# world.py — World and per-map state management.
#
# A World builds each map on first entry and caches it as a MapState, so
# revisiting a map preserves world state: dead enemies stay removed,
# enemy HP/positions persist, collected items stay gone, and NPCs keep
# their quest wiring.  Restarting creates a brand-new World.

from dataclasses import dataclass

import sounds
from settings import (
    TILE_SIZE,
    MAP_ID_TOWN, MAP_ID_DUNGEON,
    DUNGEON_ENEMY_HP, DUNGEON_ENEMY_DAMAGE, DUNGEON_ENEMY_SPEED,
    DUNGEON_ENEMY_XP_VALUE,
)
from tilemap import TileMap, TOWN_THEME, DUNGEON_THEME
from camera  import Camera
from enemy   import Enemy
from npc     import NPC
from item    import HealthPotion
from maps    import build_town_map, build_dungeon_map


# ------------------------------------------------------------------ #
#  Helpers                                                           #
# ------------------------------------------------------------------ #

def _item_from_spawn(tile_col: int, tile_row: int, item_type: str):
    """Construct the correct Item subclass from a spawn-data entry."""
    if item_type == 'health_potion':
        return HealthPotion(tile_col, tile_row)
    raise ValueError(f"Unknown item type: {item_type!r}")


def _wire_quest(npcs, quest):
    """Attach the quest to the Elder NPC (if present) in the given NPC list."""
    for npc in npcs:
        if npc.name == 'Elder':
            npc.set_quest(quest)


# ------------------------------------------------------------------ #
#  Map state                                                         #
# ------------------------------------------------------------------ #

@dataclass
class MapState:
    """Everything that lives on a single map, cached across visits."""
    map_id: str
    tilemap: object
    enemies: list
    npcs: list
    items: list
    camera: Camera
    exit_tiles: list
    player_spawn: tuple


# ------------------------------------------------------------------ #
#  World                                                             #
# ------------------------------------------------------------------ #

class World:
    """Owns the quest reference and the cache of built maps."""

    def __init__(self, quest):
        """
        Args:
            quest: DungeonClearQuest instance wired to NPCs in every map.
        """
        self.quest = quest
        self._maps: dict[str, MapState] = {}

    def _build_map(self, map_id: str) -> MapState:
        """Construct a fresh MapState for *map_id*."""
        if map_id == MAP_ID_DUNGEON:
            data  = build_dungeon_map()
            theme = DUNGEON_THEME
            e_hp     = DUNGEON_ENEMY_HP
            e_speed  = DUNGEON_ENEMY_SPEED
            e_damage = DUNGEON_ENEMY_DAMAGE
            e_xp     = DUNGEON_ENEMY_XP_VALUE
        elif map_id == MAP_ID_TOWN:
            data  = build_town_map()
            theme = TOWN_THEME
            e_hp     = None   # use enemy defaults
            e_speed  = None
            e_damage = None
            e_xp     = None   # use default ENEMY_XP_VALUE
        else:
            raise ValueError(f"Unknown map id: {map_id!r}")

        tilemap = TileMap(data['grid'], theme=theme)

        enemies = []
        for (ex, ey, ps, pe) in data['enemy_spawns']:
            enemies.append(Enemy(
                ex, ey,
                patrol_start=ps,
                patrol_end=pe,
                hp=e_hp,
                speed=e_speed,
                damage=e_damage,
                xp_value=e_xp,
            ))

        npcs = []
        for (col, row, name, lines) in data['npc_spawns']:
            npcs.append(NPC(col, row, name, lines))
        _wire_quest(npcs, self.quest)

        items = []
        for (col, row, itype) in data['item_spawns']:
            items.append(_item_from_spawn(col, row, itype))

        camera = Camera(
            map_width_px  = data['map_width']  * TILE_SIZE,
            map_height_px = data['map_height'] * TILE_SIZE,
        )

        return MapState(
            map_id       = map_id,
            tilemap      = tilemap,
            enemies      = enemies,
            npcs         = npcs,
            items        = items,
            camera       = camera,
            exit_tiles   = data['exit_tiles'],
            player_spawn = tuple(data['player_spawn']),
        )

    def enter(self, map_id: str, player, spawn=None) -> MapState:
        """
        Enter *map_id*: build it on first visit, reposition the player,
        prime the camera, and switch ambient music.

        The player's HP, XP and timers are preserved; only position and
        knockback velocity are reset via Player.teleport().

        Args:
            map_id: One of MAP_ID_TOWN or MAP_ID_DUNGEON.
            player: Existing Player instance to place at the map spawn.
            spawn:  Optional (x, y) arrival position overriding the map's
                    default player_spawn (used by exit tiles' target_spawn).

        Returns:
            The (cached) MapState for *map_id*.
        """
        state = self._maps.get(map_id)
        if state is None:
            state = self._build_map(map_id)
            self._maps[map_id] = state

        sx, sy = spawn if spawn is not None else state.player_spawn
        player.teleport(sx, sy)
        # Snap (not lerp) so revisits render the player correctly immediately
        state.camera.snap_to(player.rect)

        if map_id == MAP_ID_DUNGEON:
            sounds.play_music_dungeon()
        else:
            sounds.play_music_town()

        return state
