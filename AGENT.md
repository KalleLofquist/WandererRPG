# WandererRPG — Agent Context

A top-down 2D RPG built in Python with **pygame-ce** (Community Edition).
Started as a learning project, grown phase by phase.

---

## Quick Start

```bash
pip install -r requirements.txt
python main.py
```

Dev setup (tests + linter):

```bash
pip install -r requirements-dev.txt
python -m pytest -q
ruff check .
```

Controls:
- **WASD / Arrow keys** — move
- **Space / F** — attack (ignored while dialogue is open)
- **E** — interact with NPC (start / advance dialogue)
- **Q** — close dialogue (on the last page, also finishes quest dialogue)
- **P** — pause / resume (during play)
- **R** — restart (game-over screen only)
- **ESC** — quit immediately

---

## Tech Stack

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.14.3 | Language |
| pygame-ce | 2.5.8 | Game loop, rendering, input, audio |
| numpy | 2.5.3 | Procedural sound generation (graceful fallback if absent) |
| pytest | dev | Test suite (`tests/`) |
| ruff | dev | Linting (`E4`, `E7`, `E9`, `F` rules) |

> **Note:** Standard `pygame` has no Python 3.14 wheel — always use `pygame-ce`.
> Install: `pip install -r requirements.txt` (runtime) or `pip install -r requirements-dev.txt` (dev).

---

## Project Structure

```
WandererRPG/
├── main.py          # Thin entry point: mixer pre_init → pygame.init() → sounds.init() → Game.run()
├── game.py          # Game class — main loop, states, event handling, rendering, restart, fades
├── world.py         # World + MapState — builds maps once, caches them, handles map entry/music
├── settings.py      # ALL constants live here — tweak numbers here first
├── maps.py          # Map grid/spawn definitions for Town and Dungeon
├── tilemap.py       # TileMap — pre-rendered surface, wall queries, TOWN_THEME / DUNGEON_THEME
├── camera.py        # Camera — follows player, clamps to map edges, screen shake
├── collision.py     # corners_clear() + line_of_sight_clear() — shared tile collision helpers
├── player.py        # Player — movement, combat, HP, XP/leveling, knockback, rendering
├── enemy.py         # Enemy — patrol/chase AI, attack rect, combat, rendering
├── combat.py        # resolve_combat() — per-frame combat resolution
├── npc.py           # NPC — proximity interaction, dialogue, quest wiring
├── quest.py         # DungeonClearQuest state machine
├── item.py          # Item base class + HealthPotion
├── assets.py        # Asset path resolution + cached image loading (missing-file fallback)
├── assets/          # Optional PNG/audio assets (see assets/README.md), loaded with fallbacks
├── particles.py     # Particle + ParticleManager — hit/kill/pickup bursts
├── hud.py           # draw_hud() + GameOverOverlay + PauseOverlay — screen-space UI
├── sounds.py        # Procedurally generated SFX + ambient music, safe no-op playback
├── tests/           # Pytest test suite
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml   # pytest + ruff configuration
├── LICENSE          # MIT
└── AGENT.md         # This file
```

---

## Architecture Overview

### Entry point (`main.py`)

`main.py` is intentionally thin:

```
pygame.mixer.pre_init(44100, -16, 1, 512)
→ pygame.init()
→ sounds.init()                  # generate procedural audio assets
→ screen = pygame.display.set_mode(...)
→ clock  = pygame.time.Clock()
→ Game(screen, clock).run()
→ pygame.quit()
```

All game logic lives in `game.py`, `world.py`, and the entity modules — there is no `load_map()` or module-level game state in `main.py`.

### `Game` class (`game.py`)

Owns all runtime state and the main loop. Constructible headlessly after `pygame.init()` + a display surface (useful for tests).

**States** (constants in `settings.py`):
| State | Constant | Behaviour |
|-------|----------|-----------|
| Playing | `GAME_STATE_PLAYING` | Full simulation + input + transitions |
| Paused | `GAME_STATE_PAUSED` | `update()` does nothing; world drawn with `PauseOverlay` (dimmed "PAUSED") |
| Game over | `GAME_STATE_GAME_OVER` | `update()` does nothing; `GameOverOverlay` drawn on top; `R` restarts |

**Key attributes:** `screen`, `clock`, `game_state`, `current_map_id`, `player`, `quest`, `world`, `map_state` (current `MapState`), `particle_manager`, `overlay` (`GameOverOverlay`), `pause_overlay` (`PauseOverlay`), `frame_counter`, `transition_cooldown`, `running`.

**Methods:**
- `handle_event(event)` — `QUIT`/`ESC` set `running = False`; `R` in game over calls `_restart()`; `P` toggles playing ↔ paused; while playing, `E` interacts/advances, `Q` closes dialogue, `Space`/`F` starts a swing (only when no dialogue is open).
- `update()` — dispatches on `game_state`: only playing calls `_update_playing()`.
- `_update_playing()` — updates NPC indicators and returns if any NPC `is_talking` (see **Dialogue freeze**); otherwise `player.handle_input(keys, tilemap)` (ticks timers + moves), `camera.update`, `particle_manager.update()`, NPC indicator updates, `enemy.update()` for each enemy, `resolve_combat(...)` (removes newly dead enemies), item pickup checks, death check → `GAME_STATE_GAME_OVER`, then exit-tile check.
- `_handle_exit_transition(exit_tile)` — renders old frame + flips → `do_fade(fade_in=False, 30)` → sets `current_map_id` to `exit_tile['target']` → `world.enter(...)` → renders new frame + flips → `do_fade(fade_in=True, 30)` → sets `transition_cooldown = 90` (~1.5 s at 60 FPS).
- `_restart()` — creates fresh `Player`, `DungeonClearQuest`, `World`, `ParticleManager`; resets `game_state = PLAYING`, `current_map_id = MAP_ID_TOWN`, `transition_cooldown = 0`, `frame_counter = 0`; enters town (which primes the camera); renders the new-town frame with `_render_map_frame()` + `pygame.display.flip()` **before** `do_fade(fade_in=True, duration_frames=20)` so the fade-in reveals the new world rather than the game-over overlay.
- `_render_world(screen, tilemap, items, enemies, npcs, player, camera, frame_counter, quest=None, particles=None)` — draws tilemap → items → enemies → NPCs → particles → player → HUD. Does not flip.
- `_render_map_frame()` — renders the current `map_state` + player + HUD to the screen.
- `draw()` — world frame → dialogue box (if any) → `GameOverOverlay` (if game over) → `PauseOverlay` (if paused).
- `do_fade(fade_in=True, duration_frames=30)` — delegates to the module-level `do_fade(screen, clock, ...)`.
- `run()` — loop: pump events → (break if `running` became `False`) → `update()` → `draw()` → `pygame.display.flip()` → `clock.tick(FPS)` → `frame_counter += 1` → update window caption `WandererRPG — {map_id.title()} — FPS: {fps:.0f}`.

**`do_fade(screen, clock, fade_in=True, duration_frames=30)`** (module-level in `game.py`) — blocking black-overlay fade (`fade_in=False`: 0→255, `fade_in=True`: 255→0). `duration_frames` is clamped to at least 1. Pumps events while fading and exits the process on `QUIT` or `ESC`.

**Dialogue freeze (modal dialogue):** while any NPC on the current map has `is_talking == True`, `_update_playing()` only refreshes NPC indicators and returns. Player movement/timers (`handle_input`), enemies, combat, item pickup, exit checks and particles are all skipped; attack `KEYDOWN` events are ignored. E/Q dialogue events, pause, draw and ESC still work.

### World & MapState (`world.py`)

- `MapState` (dataclass): `map_id`, `tilemap`, `enemies`, `npcs`, `items`, `camera`, `exit_tiles`, `player_spawn`.
- `World(quest)` holds the quest reference and `_maps: dict[str, MapState]`.
- `World.enter(map_id, player, spawn=None) -> MapState`:
  - **First visit:** `_build_map(map_id)` builds the map — picks `build_town_map()`/`build_dungeon_map()`, selects `TOWN_THEME`/`DUNGEON_THEME`, passes dungeon enemy overrides (`DUNGEON_ENEMY_HP/DAMAGE/SPEED/XP_VALUE`; town uses enemy defaults), constructs `TileMap`, `Enemy`s, `NPC`s (wired to the quest via `_wire_quest()` — attaches `npc.set_quest(quest)` to the Elder), items via `_item_from_spawn()`, and `Camera` sized to `map_width/height * TILE_SIZE`. The result is cached in `_maps`.
  - **Every visit (cached or new):** repositions the player with `Player.teleport(*spawn)` when an explicit `spawn` override is passed (exit tiles use their `target_spawn`), otherwise at the map's `player_spawn` (HP/XP/timers preserved), calls `camera.snap_to(player.rect)` so the camera is immediately correct on first frames/revisits (no lerp lag during fade-in), and switches ambient music (`play_music_dungeon` / `play_music_town`).
  - **Revisits** reuse the cached `MapState` unchanged: dead enemies stay removed, enemy HP/positions persist, consumed potions stay gone, NPC state/quest wiring is kept.
  - `_build_map` only accepts known IDs (`MAP_ID_TOWN`, `MAP_ID_DUNGEON`) and raises `ValueError` for anything else.
  - A restart creates a brand-new `World` (and quest/player), so all map state resets.

---

## Tile System

Tile type constants live in `settings.py` (`maps.py` imports them from there):

| Value | Constant | Behaviour |
|-------|----------|-----------|
| `0` | `TILE_FLOOR` | Walkable |
| `1` | `TILE_WALL` | Solid — blocks movement |
| `2` | `TILE_EXIT` | Walkable — triggers map transition |

- `TileMap(grid, theme=TOWN_THEME)` — each instance owns its theme (`self.theme`). No module-level theme globals and no `set_*_theme()` functions.
- Themes: immutable `Theme` dataclass (`wall_color`, `floor_color`) in `tilemap.py`; `TOWN_THEME` and `DUNGEON_THEME` are built from `WALL_COLOR`/`FLOOR_COLOR` and `DUNGEON_WALL_COLOR`/`DUNGEON_FLOOR_COLOR`. Border shades are derived from the theme (`wall - 20`, `floor - 15`; exit tiles are brighter: `floor + 25` fill, `floor + 40` border).
- **Pre-rendering:** `TileMap.__init__` renders the entire grid once onto an internal `pygame.Surface` (using `.convert()` only when `pygame.display.get_surface()` exists, so headless tests work). `draw(surface, camera_offset)` blits only the visible clipped region of that surface at the camera offset (including screen-shake offsets).
- `TileMap.is_wall(tx, ty)` — returns `True` for walls **and** out-of-bounds coords (TILE_EXIT is walkable → `False`).
- `TileMap.get_tile(tx, ty)` — returns the raw tile int (returns `TILE_WALL` if OOB).

---

## Maps (`maps.py`)

Each builder returns a dict:
```python
{
    'grid':         list[list[int]],
    'player_spawn': (px, py),               # world-pixel coords
    'enemy_spawns': [(x, y, p_start, p_end), ...],
    'npc_spawns':   [(tile_col, tile_row, name, [lines]), ...],
    'item_spawns':  [(tile_col, tile_row, 'health_potion'), ...],
    'exit_tiles':   [{'col': c, 'row': r, 'target': map_id,
                      'target_spawn': (px, py)}, ...],  # arrival position in target map
    'map_width':    int,   # tiles
    'map_height':   int,   # tiles
}
```

`World._build_map()` selects the tile theme and enemy stats by `map_id` (dungeon vs. town defaults) — map builders themselves are theme-agnostic.

### Town layout (50×38 tiles)
```
Room A (2-14, 2-12)   ←→  Room B (18-30, 2-12)   ←→  Room C (34-47, 2-12)
      ↕                          ↕                           ↕
Room D (6-20, 18-33)  ←→  Room E (28-44, 18-33)
```
- Player spawns in Room A
- Elder NPC at tile (5, 4) — Room A
- Exit to Dungeon at tile (13, 34) — bottom of Room D
- Health potions in Rooms A (10, 4) and B (22, 5)
- 5 enemies patrolling Rooms B–E and the D↔E corridor (town stats)

### Dungeon layout (50×38 tiles)
```
Room1 (4-14, 2-10)  →  Room2 (18-28, 2-10)  →  Room3 (32-46, 2-14)
   ↓                                                      ↓
Room4 (4-20, 16-28)  →  Room5 (24-46, 18-34)
```
- Player spawns in Room 1 (entry)
- Exit back to Town at tile (8, 3) — top of Room 1
- 6 enemies across Rooms 2–5 (dungeon stats)
- Health potions in Rooms 3 (40, 8) and 5 (36, 28)

---

## Player (`player.py`)

### Key state
| Attribute | Type | Purpose |
|-----------|------|---------|
| `_x`, `_y` | float | World-pixel position (sub-pixel precision; use `teleport()` from outside) |
| `hp`, `max_hp` | int | Health |
| `is_attacking` | bool | True while swing hitbox is active |
| `attack_timer` | int | Frames remaining in swing |
| `attack_cooldown_timer` | int | Frames until next attack allowed |
| `invincibility_timer` | int | Frames of post-hit immunity |
| `_direction` | int | Facing: RIGHT=0, DOWN=1, LEFT=2, UP=3 |
| `level`, `xp`, `xp_to_next_level` | int | Leveling progression |
| `attack_damage` | int | Grows with level (`PLAYER_ATTACK_PER_LEVEL`) |
| `level_up_flash_timer` | int | Frames of level-up glow ring |
| `knockback_vx`, `knockback_vy` | float | Knockback velocity (decayed by `PLAYER_KNOCKBACK_FRICTION`, cleared at ≤ 0.5 px/frame) |
| `_hit_this_swing` | set | Enemy objects already hit during the current swing (private; use `try_mark_hit`) |
| `_spritesheet` | list[list[Surface]] or None | Sliced `FOXSPRITESHEET.png` frames (32×32); `None` uses primitive fallback |
| `_moving`, `_anim_col`, `_anim_tick` | bool / int / int | Walk/idle animation state advanced by `handle_input` |

### Movement & collision
- `handle_input(keys, tilemap)` ticks timers (`update_timers`, including knockback), reads WASD/arrows, and advances the idle/walk sprite animation. The input vector is normalised: when both axes are active each is scaled by `1/√2`, so all 8 directions move at exactly `PLAYER_SPEED` px/frame.
- Facing updates only when there is directional input; horizontal input takes priority over vertical (`RIGHT`/`LEFT` checked before `UP`/`DOWN`). `_moving` is true only when the player actually changed position (pushing a wall keeps the idle animation).
- Four-corner sampling via `collision.corners_clear()`; each axis tested independently for wall-sliding.
- `rect` is the visual `PLAYER_SIZE` square; `hitbox` is the smaller centred `PLAYER_HITBOX_SIZE` square used for taking damage.

### Combat API
- `try_attack()` — starts a swing if `attack_cooldown_timer == 0`; sets `is_attacking`, `attack_timer`, `attack_cooldown_timer`, resets the per-swing hit set, and plays the swing sound.
- `get_attack_rect()` — `pygame.Rect` projected from the facing edge, `PLAYER_ATTACK_RANGE` deep and `PLAYER_SIZE` thick.
- `try_mark_hit(enemy) -> bool` — returns `True` and records the enemy object if not yet hit during this swing; `False` if already hit. `try_attack()` resets tracking for a new swing.
- `take_damage(amount) -> bool` — returns `False` with no side effects when `hp <= 0`, `amount <= 0`, or `invincibility_timer > 0`; otherwise reduces HP (floored at 0), grants `PLAYER_INVINCIBILITY_FRAMES`, plays the hurt sound, and returns `True`.
- `apply_knockback(from_x, from_y)` — pushes away from the source point at `PLAYER_KNOCKBACK_FORCE`.
- `teleport(x, y)` — sets float position, clears knockback velocity, and resets the moving animation state; HP/XP/timers/facing untouched (used by `World.enter`).
- `add_xp(amount)` / `_level_up()` — chain-levels while `xp >= xp_to_next_level`; each level adds `PLAYER_HP_PER_LEVEL` max HP (and heals the same amount, capped), `PLAYER_ATTACK_PER_LEVEL` damage, grows the next threshold by `PLAYER_XP_SCALE ** (level - 1)`, triggers the glow flash, and plays the level-up sound.

### Rendering
- `draw()` skips frames for the invincibility flash (`invincibility_timer % 6 < 3`), then draws the attack preview, body sprite or fallback rectangle/arrow, and optional level-up glow ring.
- Sprite sheet: `assets/sprites/FOXSPRITESHEET.png` (4 columns × 13 rows of 32×32 frames), sliced via `assets.load_spritesheet()`. Idle rows: DOWN=0, RIGHT=1, LEFT=2, UP=3. Walk rows: DOWN=5, RIGHT=9, LEFT=7, UP=11. Frame column advances every `PLAYER_IDLE_ANIM_FRAME_TICKS` (12) when still or `PLAYER_WALK_ANIM_FRAME_TICKS` (6) when moving, wrapping through 4 frames. When the sheet is missing/malformed, `draw()` falls back to the `PLAYER_SIZE` rectangle plus directional arrow.
- The 32×32 sprite frame is blitted centred on the player's 28×28 `rect`; hitbox/collision geometry is unchanged.
- Attack preview reuses pre-allocated surfaces (no per-frame `Surface` allocation): `_attack_surface` (`PLAYER_ATTACK_RANGE × PLAYER_SIZE`) for horizontal swings and `_attack_surface_vertical` (`PLAYER_SIZE × PLAYER_ATTACK_RANGE`) for up/down swings.

---

## Enemy (`enemy.py`)

### Constructor
```python
Enemy(x, y, patrol_start, patrol_end, hp=None, speed=None, damage=None, xp_value=None)
```
- `patrol_start` / `patrol_end` — `(tile_col, tile_row)` tuples
- Override `hp`/`speed`/`damage`/`xp_value` per instance (`World` passes `DUNGEON_ENEMY_*` for dungeon enemies; town enemies use the `ENEMY_*` defaults)

### State machine
```
PATROL ──(dist ≤ ENEMY_DETECT_RADIUS and clear line of sight)──→ CHASE
CHASE  ──(dist > ENEMY_LOSE_RADIUS or line of sight blocked)───→ PATROL
```
Hysteresis prevents flickering. Patrol switches waypoint on arrival (< `ENEMY_WAYPOINT_ARRIVE_DIST`), when fully stuck, or when a move makes no progress toward the waypoint (e.g. wall-sliding). Line-of-sight uses `collision.line_of_sight_clear()`. While chasing, movement is blocked by the player's hitbox (`_do_chase` passes it as `avoid_rect` to `_move_toward`), so enemies stop beside the player instead of walking underneath them and remain in melee range. Movement can still be blocked by walls per axis, allowing wall-sliding.

### Combat API
- `get_attack_rect() -> pygame.Rect` — directional frontal hitbox using `ENEMY_ATTACK_RANGE` (20 px) and `ENEMY_SIZE` (mirrors `Player.get_attack_rect()`).
- `can_attack_player(player_rect)` — `False` while `attack_cooldown_timer != 0`; otherwise `True` when the frontal attack rect overlaps `player_rect` **or** the enemy body overlaps `player_rect` (so an overlapping enemy can still hit).
- `do_attack()` — sets `attack_cooldown_timer = ENEMY_ATTACK_COOLDOWN` and `attack_visual_timer = 10`.
- `draw()` — body (white flash while hit), red strike rectangle using `get_attack_rect()` while `attack_visual_timer > 0`, HP bar when damaged, facing arrow.
- `take_damage(amount)` / `apply_knockback(from_x, from_y)` — damage + hit flash + hit sound / knockback with `ENEMY_KNOCKBACK_*` (velocity cleared at ≤ 0.5 px/frame).

---

## Combat (`combat.py`)

`resolve_combat(player, enemies, camera, particle_manager, quest=None, current_map_id=None, tilemap=None) -> list[Enemy]`

Each frame:
1. **Player attacking enemies:** if `player.is_attacking`, check `player.get_attack_rect()` against each `enemy.rect` (enemies already dead are skipped, so rewards are never granted twice). When `tilemap` is provided, the hit is skipped if a wall blocks line of sight between the player and enemy centres. On overlap, `player.try_mark_hit(enemy)` ensures each enemy is hit at most once per swing. On a new hit: `enemy.take_damage(player.attack_damage)`, camera shake `(4, 10)`, white particle burst, `enemy.apply_knockback(player_centre)`. Newly dead enemies are collected.
2. **Death rewards:** for each newly dead enemy, grant `enemy.xp_value` via `player.add_xp()`, emit a red death burst, and — only when `current_map_id == MAP_ID_DUNGEON` — call `quest.on_enemy_killed()` (if quest provided).
3. **Enemies attacking the player:** for each living enemy where `enemy.can_attack_player(player.hitbox)` is `True` — the frontal attack rect overlaps the hitbox, or the enemy body overlaps the hitbox — (and, when `tilemap` is provided, line of sight to the player is clear), call `player.take_damage(enemy.damage)`. Only if that returns `True` (damage landed) does the enemy call `enemy.do_attack()` (spending its cooldown), shake the camera `(8, 15)`, and apply knockback to the player. Hits absorbed by i-frames do **not** consume the enemy's cooldown or trigger shake/knockback.
4. Returns the list of newly-dead enemies; the caller removes them from the active enemy list (and thus from the cached `MapState`).

Enemy damage uses `enemy.damage` (per-instance), not the global constant — so dungeon enemies hit harder.

---

## NPC (`npc.py`)

```python
NPC(tile_col, tile_row, name, dialogue_lines)
```

- `npc.update(player_rect, tilemap=None)` — call each frame to update the "!" indicator (hidden while `is_talking`); with a tilemap, a wall blocks visibility
- `npc.set_quest(quest)` — wire a `DungeonClearQuest` so dialogue adapts to quest state
- `npc.interact(player=None)` — opens dialogue at page 0 (rebuilding lines via `_get_dynamic_lines()`), advances pages, and when advancing past the last line closes and calls `_finish_conversation(player)`. Plays the dialogue bleep.
- `npc._finish_conversation(player=None)` — end-of-dialogue quest effects: `INACTIVE → quest.accept()`; `COMPLETE` with a player → `quest.collect_reward(player)`.
- `npc.close_dialogue(player=None)` — closes immediately; if closed while on the **last** dialogue page (`_line_index >= len(lines) - 1`) it calls `_finish_conversation(player)`, otherwise it just closes without changing quest state. No-op if not talking.
- `npc.is_in_range(player_rect, tilemap=None)` — centre distance ≤ `NPC_INTERACT_RADIUS` (and, with a tilemap, clear line of sight)
- `npc.draw(surface, camera)` — draws body + indicator
- `npc.draw_dialogue(surface)` — draws the bottom-screen dialogue panel (screen space) with `[ E ] Next/Close | [ Q ] Close` hint

Dynamic dialogue (`_get_dynamic_lines`) branches on quest state: inactive/welcome, active progress (`kills_current`/`kills_needed`), complete, rewarded. The inactive line's target count uses an f-string with `quest.kills_needed` (falls back to `DUNGEON_KILL_QUEST_TARGET` if no quest is wired).

UI assets (fonts, "!" indicator surface, `_panel_surf`) are created lazily on first use inside `_get_fonts()` after `pygame.init()` — importing `npc.py` creates no surfaces. Dialogue panel: `NPC_PANEL_WIDTH = SCREEN_WIDTH - 24`, `NPC_PANEL_HEIGHT = 130`, `NPC_PANEL_PADDING = 12`.

---

## Quest (`quest.py`)

`DungeonClearQuest` — kill-quest state machine with states `inactive`, `active`, `complete`, `rewarded` (`STATE_*` constants).

- `accept()` — `inactive → active`; if `kills_current >= kills_needed` at accept time it transitions straight to `complete`, so kills earned before accepting are never wasted and the reward stays reachable
- `on_enemy_killed()` — counts kills while `inactive` **or** `active` (pre-accept dungeon kills count toward progress, capped at `kills_needed`); only transitions to `complete` when the state is `active` and the target is reached; ignored while `complete`/`rewarded`
- `collect_reward(player)` — only while `complete`: grants **150 XP** and a **full heal**, then transitions to `rewarded`
- Properties: `is_active`, `is_complete`, `is_rewarded`, `description` (HUD quest text; `''` while inactive, progress text while active, COMPLETE message when done)
- `kills_needed = DUNGEON_KILL_QUEST_TARGET` (4)

---

## Assets (`assets.py`)

- `ASSETS_DIR` — absolute path to the project's `assets/` folder.
- `asset_path(relative_path)` — resolves a path relative to `ASSETS_DIR`.
- `load_image(relative_path)` — loads a PNG via pygame, calls `.convert_alpha()` when a display exists, and caches the surface (including misses). Returns `None` if missing/unreadable so callers fall back to procedural drawing.
- `clear_cache()` — clears the image cache (tests/hot reload).
- Asset conventions and folder layout are documented in `assets/README.md`.

---

## Items (`item.py`)

```python
HealthPotion(tile_col, tile_row)
```

- 16×16px sprite from `assets/items/health_potion.png` (loaded/cached via `assets.load_image`). When the asset is missing, falls back to a pulsing green square.
- `item.draw(surface, camera, frame_counter)` — pass the frame counter for pulse animation (fallback rendering only when no sprite asset is present)
- `item.on_pickup(player)` — heals `min(POTION_HEAL_AMOUNT, max_hp - hp)`, plays the potion sound, returns `True` (remove from list). Returns `False` and stays on the ground at full HP or when the player is dead (`hp <= 0`).
- Player death is resolved before item pickup in `Game._update_playing()`, so a lethal hit cannot be undone by a potion picked up in the same frame.
- Pickup: check `player.rect.colliderect(item.rect)` each frame, iterate a copy of the list; on pickup emit a green particle burst and remove the item from `map_state.items`
- Item types are constructed in `world._item_from_spawn()`

---

## Particles (`particles.py`)

- `Particle(x, y, color)` — random velocity, 20–40 frame lifetime, shrinks as it ages.
- `ParticleManager` — `emit(x, y, color, count=10)`, `update()` (advances and drops expired particles), `draw(screen, camera)`.
- Emitted for enemy hits (white), enemy deaths (red), and potion pickups (green). Not updated during pause, game over, or modal dialogue.

---

## Camera (`camera.py`)

- `Camera(map_width_px, map_height_px)` — tracks `offset_x`, `offset_y`, lerps toward player centre (`lerp_factor = 0.1`), clamps to map bounds.
- `update(player_rect)` — moves toward the player, clamps, and updates shake offsets (`shake_duration` decrements; random offsets ±`shake_intensity`). Used during normal play.
- `snap_to(player_rect)` — jumps straight to the clamped target offset and clears shake state; used by `World.enter()` on first visits and cached revisits.
- `trigger_shake(intensity, duration)` — start a screen shake.
- `apply(rect)` — world → screen rect including shake; `offset` property returns `(offset_x + shake_x, offset_y + shake_y)` for tilemap/particles.

---

## Sounds (`sounds.py`)

All sounds are generated procedurally from numpy sine waves at runtime. No audio files needed.

### API
```python
sounds.init()               # call once after pygame.init(); early-returns if numpy or mixer unavailable
sounds.play_swing()         # player attack
sounds.play_hit_enemy()     # enemy takes damage
sounds.play_hit_player()    # player takes damage
sounds.play_potion()        # potion picked up
sounds.play_dialogue()      # NPC dialogue
sounds.play_level_up()      # player level-up
sounds.play_music_town()    # start looping town ambient drone
sounds.play_music_dungeon() # start looping dungeon ambient drone
sounds.stop_music()         # stop ambient
```

### Playback semantics
- `_play(sound)` — internal helper used by all SFX wrappers: no-op if `sound is None` or `not pygame.mixer.get_init()`; otherwise calls `sound.play()` and catches `pygame.error`, logging at debug level (`logging.getLogger(__name__)`).
- `_play_music(sound)` — same safety for the reserved looping music channel (stops previous track, plays with `loops=-1`).
- `init()` returns early (with a debug log) when numpy is unavailable **or** the mixer is not initialised; individual asset generation failures are logged at warning level instead of silent `pass` blocks.
- `_to_sound()` adapts the array shape to the mixer's actual channel count from `pygame.mixer.get_init()` (1-D for mono, `(n_samples, channels)` for stereo/multi-channel), so audio works with both `main.py`'s mono `pre_init` and default stereo init.
- All gameplay modules (`player.py`, `enemy.py`, `npc.py`, `item.py`, `world.py`) import `sounds` at top level (no circular import — `sounds` depends only on `pygame`, `numpy`, `logging`) and call `sounds.play_*()` directly. Everything degrades to a silent no-op when audio is unavailable.

### Adding a new sound
1. Add the waveform generation in `init()`, assign a `pygame.Sound` (via `_to_sound`) to a module global, set its volume
2. Add a `play_*()` wrapper calling `_play(_your_sound)`
3. Call `sounds.play_your_sound()` from the relevant module (top-level `import sounds`)

---

## HUD (`hud.py`)

- `draw_hud(surface, player, quest=None)` — call last in the world draw step (screen space). Renders the `Lv.X` label, health bar with `hp / max_hp` text, XP bar, and (when `quest` is provided with a non-empty `description`) the quest tracker. Fonts are cached lazily on first call.
- `GameOverOverlay` — built once in `Game.__init__` after `pygame.init()`: semi-transparent red full-screen surface, `YOU DIED` title, and `[ R ] Restart   |   [ ESC ] Quit` hint. `overlay.draw(surface)` blits everything; no module-level game-over globals.
- `PauseOverlay` — built once in `Game.__init__`: dim surface (`PAUSE_DIM_COLOR`), cached font (`PAUSE_FONT_SIZE`), and centred `PAUSED` text (`PAUSE_TEXT_COLOR`). `pause_overlay.draw(surface)` blits the pause state.

---

## Settings Reference (`settings.py`)

All magic numbers live here. Key groups:

| Group | Constants |
|-------|-----------|
| Screen | `SCREEN_WIDTH`, `SCREEN_HEIGHT`, `FPS` |
| Tiles | `TILE_SIZE`, `MAP_WIDTH`, `MAP_HEIGHT`, `TILE_FLOOR`, `TILE_WALL`, `TILE_EXIT` |
| Player | `PLAYER_SPEED`, `PLAYER_SIZE`, `PLAYER_HITBOX_SIZE`, `PLAYER_SPRITE_SIZE`, `PLAYER_IDLE_ANIM_FRAME_TICKS`, `PLAYER_WALK_ANIM_FRAME_TICKS`, `PLAYER_MAX_HP`, `PLAYER_ATTACK_DAMAGE`, `PLAYER_ATTACK_RANGE`, `PLAYER_ATTACK_DURATION`, `PLAYER_ATTACK_COOLDOWN`, `PLAYER_INVINCIBILITY_FRAMES` |
| Enemy (town) | `ENEMY_SIZE`, `ENEMY_MAX_HP`, `ENEMY_DAMAGE`, `ENEMY_SPEED`, `ENEMY_DETECT_RADIUS`, `ENEMY_LOSE_RADIUS`, `ENEMY_ATTACK_RANGE`, `ENEMY_ATTACK_COOLDOWN`, `ENEMY_HIT_FLASH_FRAMES`, `ENEMY_WAYPOINT_ARRIVE_DIST`, `ENEMY_XP_VALUE` |
| Enemy (dungeon) | `DUNGEON_ENEMY_HP`, `DUNGEON_ENEMY_DAMAGE`, `DUNGEON_ENEMY_SPEED`, `DUNGEON_ENEMY_XP_VALUE` |
| NPC | `NPC_INTERACT_RADIUS`, `NPC_COLOR`, `NPC_INDICATOR_COLOR`, `NPC_PANEL_WIDTH`, `NPC_PANEL_HEIGHT`, `NPC_PANEL_PADDING` |
| Items | `ITEM_SIZE`, `POTION_HEAL_AMOUNT`, `POTION_COLOR`, `POTION_PULSE_FRAMES` |
| Maps | `MAP_ID_TOWN`, `MAP_ID_DUNGEON` |
| Colors | `WHITE`, `BLACK`, `WALL_COLOR`, `FLOOR_COLOR`, `PLAYER_COLOR`, `ENEMY_COLOR`, `ENEMY_HIT_COLOR`, `DUNGEON_WALL_COLOR`, `DUNGEON_FLOOR_COLOR`, `DIALOGUE_*`, `HUD_*` |
| Knockback | `PLAYER_KNOCKBACK_FORCE`, `PLAYER_KNOCKBACK_FRICTION`, `ENEMY_KNOCKBACK_FORCE`, `ENEMY_KNOCKBACK_FRICTION` |
| XP & leveling | `PLAYER_BASE_XP_PER_LEVEL`, `PLAYER_XP_SCALE`, `PLAYER_HP_PER_LEVEL`, `PLAYER_ATTACK_PER_LEVEL`, `LEVEL_UP_FLASH_DURATION` |
| Quest | `DUNGEON_KILL_QUEST_TARGET` |
| HUD layout | `HUD_X`, `HUD_Y`, `HUD_BAR_WIDTH`, `HUD_BAR_HEIGHT`, `HUD_LABEL_GAP`, `HUD_XP_HEIGHT`, `HUD_XP_GAP`, `HUD_QUEST_GAP`, `HUD_HP_BAR_COLOR`, `HUD_HP_BAR_BG_COLOR`, `HUD_HP_TEXT_COLOR`, `HUD_XP_BAR_COLOR`, `HUD_XP_BAR_BG_COLOR`, `HUD_LEVEL_UP_COLOR` |
| Pause overlay | `PAUSE_FONT_SIZE`, `PAUSE_TEXT_COLOR`, `PAUSE_DIM_COLOR` |
| Game states | `GAME_STATE_PLAYING`, `GAME_STATE_PAUSED`, `GAME_STATE_GAME_OVER` |

---

## Extending the Game

### Add a new map
1. Add a `MAP_ID_*` constant in `settings.py`
2. Add a `build_*_map()` function in `maps.py` returning the standard dict, and add exit entries pointing to/from it
3. Handle the new ID in `World._build_map()` in `world.py` (choose data builder, `TileMap` theme, and any enemy stat overrides)

### Add a new enemy type
Pass overriding `hp`, `speed`, `damage`, `xp_value` kwargs to `Enemy(...)`.

### Add a new item type
Subclass `Item` in `item.py`, implement `draw()` and `on_pickup()`, and register the spawn string in `world._item_from_spawn()`.

### Add a new NPC
Add an entry to `npc_spawns` in the relevant map builder in `maps.py`. `World` wires any NPC named `'Elder'` to the current quest via `_wire_quest()`; extend that helper for new quest NPCs.

### Add a new theme
Define a frozen `Theme` in `tilemap.py` and select it in `World._build_map()`.

### Add a new sound
See the Sounds section above.

---

## Phase Roadmap

| Phase | Status | Contents |
|-------|--------|---------|
| 1 | ✅ Done | Player, tilemap, camera, movement, collision |
| 2 | ✅ Done | Action melee combat, patrol/chase enemies, health + HUD, hitboxes/i-frames |
| 3 | ✅ Done | NPC + dialogue, health potions, second map (Dungeon), map transitions, procedural sounds |
| 4 | ✅ Done | XP/leveling, DungeonClearQuest + Elder reward flow, knockback, particles, screen shake, game over/restart, pause, dialogue freeze, tests + ruff/CI tooling |

---

## Git / GitHub

- Repo: https://github.com/KalleLofquist/WandererRPG
- Branch: `main`
- Commit after each completed phase or significant feature
- CI: `.github/workflows/ci.yml` runs on pushes/PRs — installs dev requirements, then runs `ruff check .` and `python -m pytest -q` with `SDL_VIDEODRIVER=dummy` and `SDL_AUDIODRIVER=dummy`
- Local checks:
  ```bash
  pip install -r requirements-dev.txt
  python -m pytest -q
  ruff check .
  ```
- License: MIT (`LICENSE`)
