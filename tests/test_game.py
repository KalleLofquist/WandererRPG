# tests/test_game.py — Game loop states, dialogue freeze, transitions, restart.

import pygame
import pytest

import game as game_mod
from game import Game, do_fade
from hud import GameOverOverlay, PauseOverlay
from maps import build_dungeon_map, build_town_map
from npc import NPC
from quest import STATE_ACTIVE, STATE_INACTIVE
from settings import (
    BLACK,
    GAME_STATE_GAME_OVER,
    GAME_STATE_PAUSED,
    GAME_STATE_PLAYING,
    MAP_ID_DUNGEON,
    MAP_ID_TOWN,
    PLAYER_ATTACK_COOLDOWN,
    PLAYER_ATTACK_DURATION,
    PLAYER_MAX_HP,
    PLAYER_SIZE,
    POTION_HEAL_AMOUNT,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TILE_SIZE,
)
from tilemap import DUNGEON_THEME, TOWN_THEME


def _new_game():
    return Game(pygame.display.get_surface(), pygame.time.Clock())


def _key(key):
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def _teleport_to_tile(game, col, row):
    x = col * TILE_SIZE + TILE_SIZE // 2 - PLAYER_SIZE // 2
    y = row * TILE_SIZE + TILE_SIZE // 2 - PLAYER_SIZE // 2
    game.player.teleport(x, y)


class FakeClock:
    def __init__(self):
        self.ticks = 0

    def tick(self, fps):
        self.ticks += 1
        return 0


# --------------------------------------------------------------------------- #
#  Construction and events                                                    #
# --------------------------------------------------------------------------- #


def test_initial_state():
    game = _new_game()
    assert game.game_state == GAME_STATE_PLAYING
    assert game.current_map_id == MAP_ID_TOWN
    assert game.running is True
    assert game.frame_counter == 0
    assert game.transition_cooldown == 0
    assert game.quest.state == STATE_INACTIVE
    assert game.map_state.map_id == MAP_ID_TOWN
    assert game.map_state is game.world._maps[MAP_ID_TOWN]
    assert game.player.rect.topleft == game.map_state.player_spawn
    assert game.particle_manager.particles == []
    assert isinstance(game.overlay, GameOverOverlay)


def test_quit_and_escape_stop_running():
    game = _new_game()
    game.handle_event(pygame.event.Event(pygame.QUIT))
    assert game.running is False

    game2 = _new_game()
    game2.handle_event(_key(pygame.K_ESCAPE))
    assert game2.running is False

    game3 = _new_game()
    game3.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN))
    assert game3.running is True


def test_attack_event_starts_swing_while_playing():
    game = _new_game()
    assert game.player.is_attacking is False

    game.handle_event(_key(pygame.K_SPACE))
    assert game.player.is_attacking is True
    assert game.player.attack_timer == PLAYER_ATTACK_DURATION
    assert game.player.attack_cooldown_timer == PLAYER_ATTACK_COOLDOWN

    other = _new_game()
    other.handle_event(_key(pygame.K_f))
    assert other.player.is_attacking is True


def test_pause_toggles_and_freezes_world_updates():
    game = _new_game()
    game.player.attack_cooldown_timer = 5
    game.particle_manager.emit(100, 100, (255, 255, 255), 3)
    particle_ages = [p.age for p in game.particle_manager.particles]
    enemy_positions = [e.rect.topleft for e in game.map_state.enemies]

    game.handle_event(_key(pygame.K_p))
    assert game.game_state == GAME_STATE_PAUSED

    for _ in range(3):
        game.update()
    assert game.player.attack_cooldown_timer == 5
    assert [p.age for p in game.particle_manager.particles] == particle_ages
    assert [e.rect.topleft for e in game.map_state.enemies] == enemy_positions

    # Gameplay events (attack, restart) are ignored while paused.
    game.handle_event(_key(pygame.K_SPACE))
    assert game.player.is_attacking is False
    game.handle_event(_key(pygame.K_r))
    assert game.game_state == GAME_STATE_PAUSED

    # Toggling pause off resumes simulation.
    game.handle_event(_key(pygame.K_p))
    assert game.game_state == GAME_STATE_PLAYING
    game.update()
    assert game.player.attack_cooldown_timer == 4
    assert any(
        enemy.rect.topleft != pos
        for enemy, pos in zip(game.map_state.enemies, enemy_positions)
    )


def test_dialogue_freezes_player_and_enemy_updates():
    game = _new_game()
    elder = next(npc for npc in game.map_state.npcs if npc.name == 'Elder')
    game.player.teleport(elder.rect.x, elder.rect.y)

    game.handle_event(_key(pygame.K_e))
    assert elder.is_talking is True

    game.player.attack_cooldown_timer = 5
    enemy_positions = [e.rect.topleft for e in game.map_state.enemies]
    game.particle_manager.emit(0, 0, (1, 2, 3), 2)
    particle_ages = [p.age for p in game.particle_manager.particles]

    game.update()
    game.update()
    assert game.player.attack_cooldown_timer == 5
    assert [e.rect.topleft for e in game.map_state.enemies] == enemy_positions
    assert [p.age for p in game.particle_manager.particles] == particle_ages

    # Attacks are ignored while talking (modal dialogue).
    game.handle_event(_key(pygame.K_SPACE))
    assert game.player.is_attacking is False
    game.handle_event(_key(pygame.K_f))
    assert game.player.is_attacking is False

    # E advances the dialogue; still frozen.
    game.handle_event(_key(pygame.K_e))
    assert elder.is_talking is True
    assert elder._line_index == 1
    game.update()
    assert game.player.attack_cooldown_timer == 5

    # Q closes the dialogue (early page) -> gameplay resumes.
    game.handle_event(_key(pygame.K_q))
    assert elder.is_talking is False
    assert game.quest.state == STATE_INACTIVE
    # Cooldown was frozen at 5 during dialogue; clear it so the attack can start.
    assert game.player.attack_cooldown_timer == 5
    game.player.attack_cooldown_timer = 0
    game.handle_event(_key(pygame.K_SPACE))
    assert game.player.is_attacking is True
    game.update()
    assert game.player.attack_cooldown_timer == PLAYER_ATTACK_COOLDOWN - 1


def test_dialogue_q_close_on_last_page_accepts_quest_via_game():
    game = _new_game()
    elder = game.map_state.npcs[0]
    game.player.teleport(elder.rect.x, elder.rect.y)

    # Early Q -> no quest state change.
    game.handle_event(_key(pygame.K_e))
    assert elder.is_talking is True
    game.handle_event(_key(pygame.K_q))
    assert elder.is_talking is False
    assert game.quest.state == STATE_INACTIVE

    # E through to the last page, then Q -> quest accepted.
    game.handle_event(_key(pygame.K_e))
    game.handle_event(_key(pygame.K_e))
    game.handle_event(_key(pygame.K_e))
    assert elder.is_talking is True
    game.handle_event(_key(pygame.K_q))
    assert elder.is_talking is False
    assert game.quest.state == STATE_ACTIVE


# --------------------------------------------------------------------------- #
#  Multiple NPCs (M1)                                                         #
# --------------------------------------------------------------------------- #


def test_interact_advances_talking_npc_before_opening_another():
    """M1: E must advance the NPC already talking, not open a second one."""
    game = _new_game()
    elder = game.map_state.npcs[0]
    game.player.teleport(elder.rect.x, elder.rect.y)

    # Open the Elder first.
    game.handle_event(_key(pygame.K_e))
    assert elder.is_talking is True
    assert elder._line_index == 0

    # Now insert an in-range Guard *before* the Elder in the list. A single-pass,
    # list-order implementation would reach the in-range Guard first and open it
    # instead of advancing the currently talking Elder.
    guard = NPC(
        elder.rect.centerx // TILE_SIZE,
        elder.rect.centery // TILE_SIZE,
        "Guard",
        ["Halt!", "Move along."],
    )
    game.map_state.npcs.insert(0, guard)
    assert game.map_state.npcs[0] is guard

    # Guard is in range and earlier in the list, but E must keep advancing the
    # *talking* Elder.
    game.handle_event(_key(pygame.K_e))
    assert elder.is_talking is True
    assert elder._line_index == 1
    assert guard.is_talking is False


def test_interact_opens_a_different_npc_after_closing_first():
    game = _new_game()
    elder = game.map_state.npcs[0]
    # Put the Guard far away so only it is in range after we move there.
    guard = NPC(20, 20, "Guard", ["Halt!", "Move along."])
    game.map_state.npcs.append(guard)

    game.player.teleport(elder.rect.x, elder.rect.y)
    game.handle_event(_key(pygame.K_e))
    assert elder.is_talking is True
    game.handle_event(_key(pygame.K_q))
    assert elder.is_talking is False

    # Walk to the Guard (Elder now out of range) and open its dialogue.
    game.player.teleport(guard.rect.x, guard.rect.y)
    game.handle_event(_key(pygame.K_e))
    assert guard.is_talking is True
    assert elder.is_talking is False
    assert guard._line_index == 0


def test_only_one_npc_talks_at_a_time():
    game = _new_game()
    elder = game.map_state.npcs[0]
    guard = NPC(20, 20, "Guard", ["Halt!", "Move along."])
    game.map_state.npcs.append(guard)

    game.player.teleport(elder.rect.x, elder.rect.y)
    game.handle_event(_key(pygame.K_e))
    assert sum(npc.is_talking for npc in game.map_state.npcs) == 1


def test_pause_ignores_dialogue_keys_while_talking():
    game = _new_game()
    elder = game.map_state.npcs[0]
    game.player.teleport(elder.rect.x, elder.rect.y)

    game.handle_event(_key(pygame.K_e))
    assert elder.is_talking is True
    assert elder._line_index == 0

    game.handle_event(_key(pygame.K_p))
    assert game.game_state == GAME_STATE_PAUSED

    # E/Q are gameplay keys: ignored while paused, dialogue does not advance.
    game.handle_event(_key(pygame.K_e))
    assert elder.is_talking is True
    assert elder._line_index == 0
    game.handle_event(_key(pygame.K_q))
    assert elder.is_talking is True

    # Unpause resumes dialogue interaction.
    game.handle_event(_key(pygame.K_p))
    game.handle_event(_key(pygame.K_e))
    assert elder._line_index == 1


def test_player_death_enters_game_over_and_freezes():
    game = _new_game()
    game.player.hp = 0
    game.update()
    assert game.game_state == GAME_STATE_GAME_OVER

    game.player.attack_cooldown_timer = 5
    game.update()
    assert game.player.attack_cooldown_timer == 5

    game.handle_event(_key(pygame.K_p))
    assert game.game_state == GAME_STATE_GAME_OVER
    game.handle_event(_key(pygame.K_SPACE))
    assert game.player.is_attacking is False


def test_item_pickup_in_update_and_potion_stays_at_full_hp():
    game = _new_game()
    potion = game.map_state.items[0]
    game.player.teleport(potion.rect.x, potion.rect.y)
    game.player.hp = 50
    game.player.max_hp = 100

    game.update()
    assert game.player.hp == 50 + POTION_HEAL_AMOUNT
    assert potion not in game.map_state.items
    assert len(game.particle_manager.particles) == 15

    # A potion is left on the ground when the player is already at full HP.
    second = game.map_state.items[0]
    game.player.teleport(second.rect.x, second.rect.y)
    game.player.hp = game.player.max_hp
    game.update()
    assert second in game.map_state.items


def test_dead_player_cannot_revive_with_potion_in_same_update():
    game = _new_game()
    potion = game.map_state.items[0]
    game.player.teleport(potion.rect.x, potion.rect.y)
    game.player.hp = 0

    game.update()

    assert game.game_state == GAME_STATE_GAME_OVER
    assert game.player.hp == 0
    assert potion in game.map_state.items
    assert game.particle_manager.particles == []


# --------------------------------------------------------------------------- #
#  Draw smoke tests                                                           #
# --------------------------------------------------------------------------- #


def test_draw_smoke_all_states():
    game = _new_game()
    game.draw()  # playing

    elder = game.map_state.npcs[0]
    game.player.teleport(elder.rect.x, elder.rect.y)
    game.handle_event(_key(pygame.K_e))
    assert elder.is_talking is True
    game.draw()  # dialogue panel
    game.handle_event(_key(pygame.K_q))

    game.handle_event(_key(pygame.K_p))
    assert game.game_state == GAME_STATE_PAUSED
    game.draw()  # pause overlay
    game.handle_event(_key(pygame.K_p))

    game.player.hp = 0
    game.update()
    assert game.game_state == GAME_STATE_GAME_OVER
    game.draw()  # game-over overlay


def test_game_over_overlay_draws_headlessly():
    overlay = GameOverOverlay()
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    surface.fill((0, 255, 0))
    overlay.draw(surface)
    assert surface.get_at((0, 0))[:3] != (0, 255, 0)


# --------------------------------------------------------------------------- #
#  Restart                                                                    #
# --------------------------------------------------------------------------- #


def test_restart_resets_state_and_renders_before_fade(monkeypatch):
    game = _new_game()
    old_player = game.player
    old_quest = game.quest
    old_world = game.world
    old_map_state = game.map_state
    old_particles = game.particle_manager

    # Dirty the run state and die.
    game.quest.accept()
    game.quest.on_enemy_killed()
    game.particle_manager.emit(10, 10, (255, 255, 255), 4)
    game.frame_counter = 123
    game.transition_cooldown = 50
    game.player.hp = 0
    game.update()
    assert game.game_state == GAME_STATE_GAME_OVER
    game.draw()  # show the game-over overlay

    fades = []

    def fake_fade(screen, clock, fade_in=True, duration_frames=30):
        fades.append((fade_in, duration_frames, screen.get_at((0, 0))[:3]))

    monkeypatch.setattr(game_mod, "do_fade", fake_fade)

    game.handle_event(_key(pygame.K_r))

    assert game.game_state == GAME_STATE_PLAYING
    assert game.player is not old_player
    assert game.quest is not old_quest
    assert game.world is not old_world
    assert game.map_state is not old_map_state
    assert game.current_map_id == MAP_ID_TOWN
    assert game.quest.state == STATE_INACTIVE
    assert game.player.hp == PLAYER_MAX_HP
    assert game.player.rect.topleft == game.map_state.player_spawn
    assert game.particle_manager is not old_particles
    assert game.particle_manager.particles == []
    assert game.transition_cooldown == 0
    assert game.frame_counter == 0

    # Fade-in is called once with duration 20 and the freshly rendered town
    # (tile (0,0) wall border), not the red game-over overlay.
    assert len(fades) == 1
    fade_in, duration, pixel = fades[0]
    assert fade_in is True
    assert duration == 20
    expected_wall_border = tuple(max(0, c - 20) for c in TOWN_THEME.wall_color)
    assert pixel == expected_wall_border


def test_restart_key_ignored_while_playing_or_paused():
    game = _new_game()
    original_player = game.player
    game.handle_event(_key(pygame.K_r))
    assert game.player is original_player

    game.handle_event(_key(pygame.K_p))
    game.handle_event(_key(pygame.K_r))
    assert game.player is original_player
    assert game.game_state == GAME_STATE_PAUSED


# --------------------------------------------------------------------------- #
#  Map transitions                                                            #
# --------------------------------------------------------------------------- #


def test_transition_triggers_on_exit_tile_only(monkeypatch):
    game = _new_game()
    fades = []

    def fake_fade(screen, clock, fade_in=True, duration_frames=30):
        fades.append((fade_in, duration_frames, screen.get_at((0, 0))[:3]))

    monkeypatch.setattr(game_mod, "do_fade", fake_fade)

    # Ordinary floor tile -> no transition.
    _teleport_to_tile(game, 8, 7)
    game.update()
    assert game.current_map_id == MAP_ID_TOWN
    assert fades == []

    # Town exit tile -> fade out, enter dungeon, fade in.
    _teleport_to_tile(game, 13, 34)
    game.update()
    assert game.current_map_id == MAP_ID_DUNGEON
    assert game.map_state.map_id == MAP_ID_DUNGEON
    town_exit_spawn = build_town_map()['exit_tiles'][0]['target_spawn']
    assert game.player.rect.topleft == tuple(town_exit_spawn)
    assert game.transition_cooldown == 90
    assert [f[0] for f in fades] == [False, True]
    assert all(f[1] == 30 for f in fades)
    expected_dungeon_border = tuple(max(0, c - 20) for c in DUNGEON_THEME.wall_color)
    assert fades[1][2] == expected_dungeon_border


def test_dungeon_exit_arrives_at_town_exit_spawn(monkeypatch):
    game = _new_game()
    fades = []

    def fake_fade(screen, clock, fade_in=True, duration_frames=30):
        fades.append((fade_in, duration_frames))

    monkeypatch.setattr(game_mod, "do_fade", fake_fade)

    # Travel town -> dungeon first.
    _teleport_to_tile(game, 13, 34)
    game.update()
    assert game.current_map_id == MAP_ID_DUNGEON

    # Then use the dungeon exit back to town.
    game.transition_cooldown = 0
    _teleport_to_tile(game, 8, 3)
    game.update()

    dungeon_exit_spawn = build_dungeon_map()['exit_tiles'][0]['target_spawn']
    assert game.current_map_id == MAP_ID_TOWN
    assert game.map_state.map_id == MAP_ID_TOWN
    assert game.player.rect.topleft == tuple(dungeon_exit_spawn)
    assert game.transition_cooldown == 90
    # Arrival tile is not the town's exit tile, so the transition is not retriggered.
    arrival_col = game.player.rect.centerx // TILE_SIZE
    arrival_row = game.player.rect.centery // TILE_SIZE
    town_exit = build_town_map()['exit_tiles'][0]
    assert (arrival_col, arrival_row) != (town_exit['col'], town_exit['row'])
    assert len(fades) == 4


def test_transition_cooldown_blocks_immediate_retrigger(monkeypatch):
    game = _new_game()
    fades = []

    def fake_fade(screen, clock, fade_in=True, duration_frames=30):
        fades.append((fade_in, duration_frames))

    monkeypatch.setattr(game_mod, "do_fade", fake_fade)

    _teleport_to_tile(game, 13, 34)
    game.update()
    assert game.current_map_id == MAP_ID_DUNGEON
    assert game.transition_cooldown == 90
    assert len(fades) == 2

    # Standing on the dungeon exit immediately after arriving is blocked.
    _teleport_to_tile(game, 8, 3)
    game.update()
    assert game.current_map_id == MAP_ID_DUNGEON
    assert game.transition_cooldown == 89
    assert len(fades) == 2

    # Cooldown ticks down; transition only fires once it reaches zero.
    game.transition_cooldown = 2
    game.update()
    assert game.transition_cooldown == 1
    assert game.current_map_id == MAP_ID_DUNGEON
    game.update()
    assert game.transition_cooldown == 0
    assert game.current_map_id == MAP_ID_DUNGEON
    assert len(fades) == 2

    game.update()
    assert game.current_map_id == MAP_ID_TOWN
    assert game.map_state.map_id == MAP_ID_TOWN
    assert len(fades) == 4


# --------------------------------------------------------------------------- #
#  Fade helper                                                                #
# --------------------------------------------------------------------------- #


def test_do_fade_directions():
    screen = pygame.display.get_surface()
    clock = FakeClock()
    color = (12, 34, 56)

    screen.fill(color)
    do_fade(screen, clock, fade_in=True, duration_frames=2)
    assert clock.ticks == 3  # duration_frames + 1
    assert screen.get_at((0, 0))[:3] == color

    screen.fill(color)
    do_fade(screen, clock, fade_in=False, duration_frames=2)
    assert screen.get_at((0, 0))[:3] == BLACK


def test_do_fade_clamps_zero_and_negative_duration():
    """M4: duration_frames must be clamped to at least one frame."""
    screen = pygame.display.get_surface()
    clock = FakeClock()

    screen.fill((5, 6, 7))
    do_fade(screen, clock, fade_in=True, duration_frames=0)
    # One clamped iteration -> 2 ticks, and the snapshot is fully revealed.
    assert clock.ticks == 2
    assert screen.get_at((0, 0))[:3] == (5, 6, 7)

    do_fade(screen, clock, fade_in=False, duration_frames=-10)
    assert clock.ticks == 4
    assert screen.get_at((0, 0))[:3] == BLACK


@pytest.mark.parametrize(
    "event",
    [
        pygame.event.Event(pygame.QUIT),
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE),
    ],
)
def test_do_fade_exits_on_quit_or_escape(monkeypatch, event):
    """M4: QUIT/ESC during a fade must quit and raise SystemExit."""
    screen = pygame.display.get_surface()
    clock = FakeClock()
    quit_calls = []

    monkeypatch.setattr(pygame, "quit", lambda: quit_calls.append(True))
    monkeypatch.setattr(pygame.event, "get", lambda: [event])

    with pytest.raises(SystemExit):
        do_fade(screen, clock, fade_in=False, duration_frames=5)

    assert quit_calls == [True]


def test_run_breaks_on_quit_before_updating_or_drawing(monkeypatch):
    game = _new_game()
    game.clock = FakeClock()
    updates, draws, flips, captions = [], [], [], []

    monkeypatch.setattr(
        pygame.event, "get", lambda: [pygame.event.Event(pygame.QUIT)]
    )
    monkeypatch.setattr(game, "update", lambda: updates.append(True))
    monkeypatch.setattr(game, "draw", lambda: draws.append(True))
    monkeypatch.setattr(pygame.display, "flip", lambda: flips.append(True))
    monkeypatch.setattr(
        pygame.display, "set_caption", lambda text: captions.append(text)
    )

    game.run()

    assert game.running is False
    assert updates == []
    assert draws == []
    assert flips == []
    assert captions == []
    assert game.clock.ticks == 0


def test_pause_overlay_draws_headlessly():
    overlay = PauseOverlay()
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    surface.fill((0, 255, 0))
    overlay.draw(surface)

    assert surface.get_at((0, 0))[:3] != (0, 255, 0)
    # The centred 'PAUSED' label also covers the middle of the screen.
    assert surface.get_at((SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2))[:3] != (0, 255, 0)
