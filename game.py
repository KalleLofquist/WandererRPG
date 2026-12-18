# game.py — Game class: main loop, state handling, and rendering orchestration.

import pygame
from settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FPS,
    TILE_SIZE, BLACK,
    MAP_ID_TOWN,
    GAME_STATE_PLAYING, GAME_STATE_PAUSED, GAME_STATE_GAME_OVER,
)
from player    import Player
from quest     import DungeonClearQuest
from combat    import resolve_combat
from hud       import draw_hud, GameOverOverlay, PauseOverlay
from particles import ParticleManager
from world     import World


# ------------------------------------------------------------------ #
#  Helpers                                                           #
# ------------------------------------------------------------------ #

def do_fade(screen: pygame.Surface, clock: pygame.time.Clock,
            fade_in: bool = True, duration_frames: int = 30) -> None:
    """
    Blocking screen-transition fade.

    fade_in=False : alpha  0 → 255  (fades to black)
    fade_in=True  : alpha 255 → 0   (reveals the snapshot)
    """
    duration_frames = max(1, int(duration_frames))
    black    = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    black.fill(BLACK)
    snapshot = screen.copy()

    for i in range(duration_frames + 1):
        if fade_in:
            alpha = int(255 * (1.0 - i / duration_frames))
        else:
            alpha = int(255 * (i / duration_frames))
        alpha = max(0, min(255, alpha))

        screen.blit(snapshot, (0, 0))
        black.set_alpha(alpha)
        screen.blit(black, (0, 0))
        pygame.display.flip()
        clock.tick(FPS)

        for event in pygame.event.get():
            if event.type == pygame.QUIT or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
            ):
                pygame.quit()
                raise SystemExit


# ------------------------------------------------------------------ #
#  Game                                                              #
# ------------------------------------------------------------------ #

class Game:
    """
    Owns all game state and runs the main loop.

    States: GAME_STATE_PLAYING, GAME_STATE_PAUSED, GAME_STATE_GAME_OVER.
    While any NPC is talking the gameplay simulation is frozen (dialogue is
    modal): player movement/timers, enemies, combat, and particles are
    skipped, but NPC indicators, drawing, and E/Q dialogue events still run.
    """

    def __init__(self, screen: pygame.Surface, clock: pygame.time.Clock):
        self.screen = screen
        self.clock  = clock

        self.game_state     = GAME_STATE_PLAYING
        self.current_map_id = MAP_ID_TOWN
        self.player         = Player(0, 0)
        self.quest          = DungeonClearQuest()
        self.world          = World(self.quest)
        self.map_state      = self.world.enter(self.current_map_id, self.player)
        self.particle_manager = ParticleManager()
        self.overlay          = GameOverOverlay()
        self.pause_overlay    = PauseOverlay()

        self.frame_counter       = 0
        self.transition_cooldown = 0   # prevents re-triggering an exit tile on arrival
        self.running             = True

    # ------------------------------------------------------------------ #
    #  Event handling                                                     #
    # ------------------------------------------------------------------ #

    def _dialogue_open(self) -> bool:
        """True while any NPC on the current map is talking."""
        return any(npc.is_talking for npc in self.map_state.npcs)

    def _handle_interact(self) -> None:
        """E key: advance/close an open dialogue, else start one when in range."""
        # Only one dialogue may be open at a time — always resolve the
        # already-talking NPC first, then look for a new conversation.
        for npc in self.map_state.npcs:
            if npc.is_talking:
                npc.interact(player=self.player)   # advance or close
                return
        for npc in self.map_state.npcs:
            if npc.is_in_range(self.player.rect, self.map_state.tilemap):
                npc.interact(player=self.player)   # start dialogue
                return

    def _handle_close_dialogue(self) -> None:
        """Q key: close the open dialogue (finishing quest flow on last page)."""
        for npc in self.map_state.npcs:
            if npc.is_talking:
                npc.close_dialogue(player=self.player)
                break

    def handle_event(self, event: pygame.event.Event) -> None:
        """Process a single pygame event."""
        if event.type == pygame.QUIT:
            self.running = False
            return

        if event.type != pygame.KEYDOWN:
            return

        if event.key == pygame.K_ESCAPE:
            self.running = False
            return

        # --- Restart from game-over screen ---
        if event.key == pygame.K_r and self.game_state == GAME_STATE_GAME_OVER:
            self._restart()
            return

        # --- Pause toggle ---
        if event.key == pygame.K_p and self.game_state in (
            GAME_STATE_PLAYING, GAME_STATE_PAUSED,
        ):
            if self.game_state == GAME_STATE_PLAYING:
                self.game_state = GAME_STATE_PAUSED
            else:
                self.game_state = GAME_STATE_PLAYING
            return

        # Only process gameplay keys when playing
        if self.game_state != GAME_STATE_PLAYING:
            return

        if event.key == pygame.K_e:
            self._handle_interact()

        elif event.key == pygame.K_q:
            self._handle_close_dialogue()

        elif event.key in (pygame.K_SPACE, pygame.K_f):
            # Dialogue is modal — attacks are ignored while talking.
            if not self._dialogue_open():
                self.player.try_attack()

    # ------------------------------------------------------------------ #
    #  Update                                                             #
    # ------------------------------------------------------------------ #

    def update(self) -> None:
        """Advance the simulation for one frame according to game state."""
        if self.game_state == GAME_STATE_PLAYING:
            self._update_playing()

    def _update_playing(self) -> None:
        """Update the world while playing (skipped while paused or game over)."""
        map_state = self.map_state
        player    = self.player

        # Dialogue is modal: freeze gameplay simulation while an NPC is
        # talking (player movement/timers, enemies, combat, particles).
        # NPC indicators are still refreshed so the "!" stays correct.
        if self._dialogue_open():
            for npc in map_state.npcs:
                npc.update(player.rect, map_state.tilemap)
            return

        keys = pygame.key.get_pressed()
        player.handle_input(keys, map_state.tilemap)
        map_state.camera.update(player.rect)

        self.particle_manager.update()

        # NPC proximity check (drives "!" indicator)
        for npc in map_state.npcs:
            npc.update(player.rect, map_state.tilemap)

        # Enemies
        for enemy in map_state.enemies:
            enemy.update(player.rect, map_state.tilemap)

        # Combat — pass quest and map ID for XP/quest routing
        dead_enemies = resolve_combat(
            player, map_state.enemies, map_state.camera, self.particle_manager,
            quest=self.quest, current_map_id=self.current_map_id,
            tilemap=map_state.tilemap,
        )
        for dead in dead_enemies:
            if dead in map_state.enemies:
                map_state.enemies.remove(dead)

        # Player death → game over. Checked before item pickup so a lethal
        # hit cannot be undone by grabbing a potion in the same frame.
        if player.is_dead:
            self.game_state = GAME_STATE_GAME_OVER
            return

        # Item pickup
        for item in list(map_state.items):
            if player.rect.colliderect(item.rect):
                if item.on_pickup(player):
                    # Juice: Particle burst on pickup
                    self.particle_manager.emit(
                        item.rect.centerx, item.rect.centery, (60, 200, 100), 15
                    )
                    map_state.items.remove(item)

        # ---- Map transition check ------------------------------------
        if self.transition_cooldown > 0:
            self.transition_cooldown -= 1
            return

        centre_col = player.rect.centerx // TILE_SIZE
        centre_row = player.rect.centery // TILE_SIZE
        for ex in map_state.exit_tiles:
            if ex['col'] == centre_col and ex['row'] == centre_row:
                self._handle_exit_transition(ex)
                break

    def _handle_exit_transition(self, exit_tile: dict) -> None:
        """Fade out, enter the exit's target map, render, and fade back in."""
        # 1. Render last frame of old map and fade to black
        self._render_map_frame()
        pygame.display.flip()
        self.do_fade(fade_in=False, duration_frames=30)

        # 2. Enter the new map (repositions player, switches music)
        self.current_map_id = exit_tile['target']
        self.map_state = self.world.enter(
            self.current_map_id,
            self.player,
            spawn=exit_tile.get('target_spawn'),
        )

        # 3. Render first frame of new map so fade_in has something to reveal
        self._render_map_frame()
        pygame.display.flip()
        self.do_fade(fade_in=True, duration_frames=30)

        self.transition_cooldown = 90   # ~1.5 s at 60 FPS

    def _restart(self) -> None:
        """Reset to a fresh town run after game over."""
        self.game_state     = GAME_STATE_PLAYING
        self.quest          = DungeonClearQuest()
        self.player         = Player(0, 0)
        self.world          = World(self.quest)
        self.current_map_id = MAP_ID_TOWN
        self.map_state      = self.world.enter(self.current_map_id, self.player)
        self.particle_manager = ParticleManager()
        self.transition_cooldown = 0
        self.frame_counter = 0

        # Render the fresh town frame before fading in so the fade reveals
        # the new world rather than the game-over overlay.
        self._render_map_frame()
        pygame.display.flip()
        self.do_fade(fade_in=True, duration_frames=20)

    # ------------------------------------------------------------------ #
    #  Rendering                                                          #
    # ------------------------------------------------------------------ #

    def do_fade(self, fade_in: bool = True, duration_frames: int = 30) -> None:
        """Blocking fade on the game's own screen/clock."""
        do_fade(self.screen, self.clock, fade_in=fade_in,
                duration_frames=duration_frames)

    def _render_world(self, screen, tilemap, items, enemies, npcs, player, camera,
                      frame_counter, quest=None, particles=None):
        """
        Draw a single complete frame: tilemap → items → enemies → NPCs →
        particles → player → HUD.  Does NOT call pygame.display.flip().
        """
        screen.fill(BLACK)
        tilemap.draw(screen, camera.offset)

        for item in items:
            item.draw(screen, camera, frame_counter)

        for enemy in enemies:
            enemy.draw(screen, camera)

        for npc in npcs:
            npc.draw(screen, camera)

        if particles:
            particles.draw(screen, camera)

        player.draw(screen, camera)
        draw_hud(screen, player, quest=quest)

    def _render_map_frame(self) -> None:
        """Render the current map state to the screen (no flip)."""
        map_state = self.map_state
        self._render_world(
            self.screen, map_state.tilemap, map_state.items, map_state.enemies,
            map_state.npcs, self.player, map_state.camera, self.frame_counter,
            quest=self.quest, particles=self.particle_manager,
        )

    def draw(self) -> None:
        """Render the complete frame for the current game state."""
        self._render_map_frame()

        # Dialogue boxes rendered on top of everything else (screen space)
        for npc in self.map_state.npcs:
            if npc.is_talking:
                npc.draw_dialogue(self.screen)
                break   # only one dialogue box at a time

        # Game-over overlay (drawn over everything)
        if self.game_state == GAME_STATE_GAME_OVER:
            self.overlay.draw(self.screen)

        # Pause overlay
        if self.game_state == GAME_STATE_PAUSED:
            self.pause_overlay.draw(self.screen)

    # ------------------------------------------------------------------ #
    #  Main loop                                                          #
    # ------------------------------------------------------------------ #

    def run(self) -> None:
        """Run the main loop until the player quits."""
        while self.running:
            # ---- Events ---------------------------------------------
            for event in pygame.event.get():
                self.handle_event(event)
            if not self.running:
                break

            # ---- Update ---------------------------------------------
            self.update()

            # ---- Draw -----------------------------------------------
            self.draw()
            pygame.display.flip()

            # ---- Timing ---------------------------------------------
            self.clock.tick(FPS)
            self.frame_counter += 1

            fps = self.clock.get_fps()
            pygame.display.set_caption(
                f"WandererRPG — {self.current_map_id.title()} — FPS: {fps:.0f}"
            )
