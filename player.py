# player.py — Player entity: movement, collision, combat, rendering, XP/leveling, knockback.

import math
import pygame
import assets
import sounds
from settings import (
    PLAYER_SPEED, PLAYER_SIZE, PLAYER_COLOR,
    PLAYER_MAX_HP, PLAYER_ATTACK_DAMAGE, PLAYER_ATTACK_RANGE,
    PLAYER_ATTACK_DURATION, PLAYER_ATTACK_COOLDOWN,
    PLAYER_INVINCIBILITY_FRAMES,
    PLAYER_HP_PER_LEVEL, PLAYER_ATTACK_PER_LEVEL,
    PLAYER_BASE_XP_PER_LEVEL, PLAYER_XP_SCALE,
    LEVEL_UP_FLASH_DURATION,
    PLAYER_KNOCKBACK_FORCE, PLAYER_KNOCKBACK_FRICTION,
    PLAYER_SPRITE_SIZE,
    PLAYER_IDLE_ANIM_FRAME_TICKS, PLAYER_WALK_ANIM_FRAME_TICKS,
    HUD_LEVEL_UP_COLOR,
)
from collision import corners_clear

# A slightly darker shade for the directional arrow
_ARROW_COLOR = tuple(max(0, c - 60) for c in PLAYER_COLOR)

# Semi-transparent yellow for the attack hitbox preview
_ATTACK_HITBOX_COLOR = (255, 230, 50, 120)   # RGBA — drawn on a pre-allocated surface

# Normalisation factor applied to each axis of a diagonal input vector so
# that all 8 movement directions travel at exactly PLAYER_SPEED px/frame.
_DIAGONAL_FACTOR = 1.0 / math.sqrt(2)

# Player sprite sheet (4 columns x 13 rows of 32x32 frames).
_PLAYER_SPRITESHEET_PATH = "sprites/FOXSPRITESHEET.png"
_PLAYER_SPRITE_FRAME_COUNT = 4
# Keys mirror Player direction constants: RIGHT=0, DOWN=1, LEFT=2, UP=3.
_PLAYER_IDLE_ROWS = {
    0: 1,   # RIGHT
    1: 0,   # DOWN
    2: 2,   # LEFT
    3: 3,   # UP
}
_PLAYER_WALK_ROWS = {
    0: 9,   # RIGHT
    1: 5,   # DOWN
    2: 7,   # LEFT
    3: 11,  # UP
}


class Player:
    """
    The player character.

    Movement is pixel-based (sub-tile) with tile-based collision:
    we project the player's bounding box one step forward, sample the
    four corners, and only move if every corner lands on a floor tile.

    Phase 2 additions: HP, attack system, invincibility frames.
    Phase 4 additions: XP/leveling, knockback, level-up flash.
    """

    # Direction constants — used for arrow rendering and attack hitbox placement
    RIGHT = 0
    DOWN  = 1
    LEFT  = 2
    UP    = 3

    def __init__(self, x: float, y: float):
        """
        Args:
            x, y: Top-left world-pixel coordinates (floats for sub-pixel precision).
        """
        self._x: float = float(x)
        self._y: float = float(y)
        self._direction: int = self.DOWN   # facing direction for the arrow

        # --- Combat state ---
        self.hp: int              = PLAYER_MAX_HP
        self.max_hp: int          = PLAYER_MAX_HP
        self.is_attacking: bool   = False
        self.attack_timer: int    = 0        # frames remaining in the active swing
        self.attack_cooldown_timer: int = 0  # frames until next attack is allowed
        self.invincibility_timer: int   = 0  # frames of post-hit invincibility
        self._hit_this_swing: set = set()    # enemies hit during the current swing

        # --- XP & leveling ---
        self.level: int               = 1
        self.xp: int                  = 0
        self.xp_to_next_level: int    = PLAYER_BASE_XP_PER_LEVEL
        self.attack_damage: int       = PLAYER_ATTACK_DAMAGE   # grows with level
        self.level_up_flash_timer: int = 0

        # --- Knockback ---
        self.knockback_vx: float = 0.0
        self.knockback_vy: float = 0.0

        # --- Pre-allocated surfaces for rendering ---
        self._attack_surface = pygame.Surface(
            (PLAYER_ATTACK_RANGE, PLAYER_SIZE),
            pygame.SRCALPHA,
        )
        self._attack_surface.fill(_ATTACK_HITBOX_COLOR)
        # Vertical attacks swap the hitbox dimensions, so keep a matching surface.
        self._attack_surface_vertical = pygame.Surface(
            (PLAYER_SIZE, PLAYER_ATTACK_RANGE),
            pygame.SRCALPHA,
        )
        self._attack_surface_vertical.fill(_ATTACK_HITBOX_COLOR)
        self._glow_surface = pygame.Surface(
            (PLAYER_SIZE + 8, PLAYER_SIZE + 8),
            pygame.SRCALPHA,
        )

        # --- Sprite animation ---
        self._spritesheet = assets.load_spritesheet(
            _PLAYER_SPRITESHEET_PATH, PLAYER_SPRITE_SIZE, PLAYER_SPRITE_SIZE
        )
        if self._spritesheet is not None:
            max_row = max(
                max(_PLAYER_IDLE_ROWS.values()), max(_PLAYER_WALK_ROWS.values())
            )
            if (
                len(self._spritesheet) <= max_row
                or any(len(row) < _PLAYER_SPRITE_FRAME_COUNT for row in self._spritesheet)
            ):
                self._spritesheet = None
        self._moving = False
        self._anim_col = 0
        self._anim_tick = 0

    # ------------------------------------------------------------------ #
    #  Properties                                                          #
    # ------------------------------------------------------------------ #

    @property
    def rect(self) -> pygame.Rect:
        """Current visual bounding box in world-pixel space (integer)."""
        return pygame.Rect(int(self._x), int(self._y), PLAYER_SIZE, PLAYER_SIZE)

    @property
    def hitbox(self) -> pygame.Rect:
        """The smaller area where the player can actually take damage."""
        from settings import PLAYER_HITBOX_SIZE
        # Center the hitbox within the visual rect
        margin = (PLAYER_SIZE - PLAYER_HITBOX_SIZE) // 2
        return pygame.Rect(
            int(self._x) + margin, 
            int(self._y) + margin, 
            PLAYER_HITBOX_SIZE, 
            PLAYER_HITBOX_SIZE
        )

    @property
    def facing(self) -> int:
        """Public alias for _direction — used by external systems."""
        return self._direction

    @property
    def is_dead(self) -> bool:
        """True when the player's HP has reached zero."""
        return self.hp <= 0

    # ------------------------------------------------------------------ #
    #  Private helpers                                                     #
    # ------------------------------------------------------------------ #

    def _corners_clear(self, px: float, py: float, tilemap) -> bool:
        """Return True if all four corners of a PLAYER_SIZE square placed at (px, py) are on floor tiles."""
        return corners_clear(px, py, PLAYER_SIZE, tilemap)

    # ------------------------------------------------------------------ #
    #  Combat API                                                          #
    # ------------------------------------------------------------------ #

    def update_timers(self, tilemap):
        """
        Decrement all frame-countdown timers and apply knockback movement.
        Must be called once per frame (via handle_input).

        Args:
            tilemap: TileMap instance for knockback wall collision.
        """
        if self.attack_timer > 0:
            self.attack_timer -= 1
            if self.attack_timer == 0:
                self.is_attacking = False

        if self.attack_cooldown_timer > 0:
            self.attack_cooldown_timer -= 1

        if self.invincibility_timer > 0:
            self.invincibility_timer -= 1

        if self.level_up_flash_timer > 0:
            self.level_up_flash_timer -= 1

        # --- Apply knockback ---
        if abs(self.knockback_vx) > 0.5 or abs(self.knockback_vy) > 0.5:
            new_x = self._x + self.knockback_vx
            if self._corners_clear(new_x, self._y, tilemap):
                self._x = new_x
            else:
                self.knockback_vx = 0.0
            new_y = self._y + self.knockback_vy
            if self._corners_clear(self._x, new_y, tilemap):
                self._y = new_y
            else:
                self.knockback_vy = 0.0
            self.knockback_vx *= PLAYER_KNOCKBACK_FRICTION
            self.knockback_vy *= PLAYER_KNOCKBACK_FRICTION
            if abs(self.knockback_vx) <= 0.5:
                self.knockback_vx = 0.0
            if abs(self.knockback_vy) <= 0.5:
                self.knockback_vy = 0.0
        else:
            self.knockback_vx = 0.0
            self.knockback_vy = 0.0

    def teleport(self, x: float, y: float) -> None:
        """
        Move the player instantly to (x, y) and clear any knockback velocity.

        HP, XP, facing and all timers are intentionally left untouched.
        """
        self._x = float(x)
        self._y = float(y)
        self.knockback_vx = 0.0
        self.knockback_vy = 0.0
        self._moving = False

    def try_attack(self):
        """
        Begin an attack swing if the cooldown has expired.
        Sets is_attacking = True for PLAYER_ATTACK_DURATION frames.
        Initializes a fresh hit tracking set for this swing.
        """
        if self.attack_cooldown_timer == 0:
            self.is_attacking          = True
            self.attack_timer          = PLAYER_ATTACK_DURATION
            self.attack_cooldown_timer = PLAYER_ATTACK_COOLDOWN
            self._hit_this_swing       = set()  # reset for new swing
            sounds.play_swing()

    def try_mark_hit(self, enemy) -> bool:
        """
        Record *enemy* as hit during the current swing.

        Returns True if this is the first hit on the enemy this swing,
        False if it was already hit (so damage is applied only once).
        """
        if enemy in self._hit_this_swing:
            return False
        self._hit_this_swing.add(enemy)
        return True

    def get_attack_rect(self) -> pygame.Rect:
        """
        Return the world-space Rect of the current attack hitbox.

        The hitbox extends PLAYER_ATTACK_RANGE from the facing edge with
        PLAYER_SIZE thickness, so its width/height swap for vertical attacks.
        """
        r = self.rect
        if self._direction == self.RIGHT:
            return pygame.Rect(r.right, r.top, PLAYER_ATTACK_RANGE, PLAYER_SIZE)
        elif self._direction == self.LEFT:
            return pygame.Rect(r.left - PLAYER_ATTACK_RANGE, r.top, PLAYER_ATTACK_RANGE, PLAYER_SIZE)
        elif self._direction == self.UP:
            return pygame.Rect(r.left, r.top - PLAYER_ATTACK_RANGE, PLAYER_SIZE, PLAYER_ATTACK_RANGE)
        else:  # DOWN
            return pygame.Rect(r.left, r.bottom, PLAYER_SIZE, PLAYER_ATTACK_RANGE)

    def take_damage(self, amount: int) -> bool:
        """
        Reduce HP by amount (floored at 0) unless currently invincible.

        Grants PLAYER_INVINCIBILITY_FRAMES of invincibility and plays the
        hurt sound only when real damage is applied. No side effects occur
        while dead, for non-positive amounts, or during i-frames.

        Returns:
            True if HP was reduced, False otherwise.
        """
        if self.hp <= 0 or amount <= 0 or self.invincibility_timer > 0:
            return False
        self.hp = max(0, self.hp - amount)
        self.invincibility_timer = PLAYER_INVINCIBILITY_FRAMES
        sounds.play_hit_player()
        return True

    def apply_knockback(self, from_x: float, from_y: float):
        """Apply knockback away from (from_x, from_y)."""
        dx = self.rect.centerx - from_x
        dy = self.rect.centery - from_y
        dist = math.hypot(dx, dy)
        if dist == 0:
            dx, dy = 0.0, 1.0
            dist = 1.0
        self.knockback_vx = (dx / dist) * PLAYER_KNOCKBACK_FORCE
        self.knockback_vy = (dy / dist) * PLAYER_KNOCKBACK_FORCE

    def add_xp(self, amount: int):
        """Add XP and level up if threshold crossed (may chain-level)."""
        self.xp += amount
        while self.xp >= self.xp_to_next_level:
            self.xp -= self.xp_to_next_level
            self._level_up()

    def _level_up(self):
        """Apply stat increases for reaching the next level."""
        self.level += 1
        bonus_hp = PLAYER_HP_PER_LEVEL
        self.max_hp += bonus_hp
        self.hp = min(self.hp + bonus_hp, self.max_hp)
        self.attack_damage += PLAYER_ATTACK_PER_LEVEL
        self.xp_to_next_level = int(
            PLAYER_BASE_XP_PER_LEVEL * (PLAYER_XP_SCALE ** (self.level - 1))
        )
        self.level_up_flash_timer = LEVEL_UP_FLASH_DURATION
        sounds.play_level_up()

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def _update_animation(self) -> None:
        """Advance the idle/walk animation frame on each gameplay tick."""
        ticks_per_frame = (
            PLAYER_WALK_ANIM_FRAME_TICKS
            if self._moving
            else PLAYER_IDLE_ANIM_FRAME_TICKS
        )
        self._anim_tick += 1
        if self._anim_tick >= ticks_per_frame:
            self._anim_tick = 0
            self._anim_col = (
                (self._anim_col + 1) % _PLAYER_SPRITE_FRAME_COUNT
            )

    def _current_sprite_frame(self):
        """Return the current sprite sheet frame, or None for fallback drawing."""
        if self._spritesheet is None:
            return None
        rows = _PLAYER_WALK_ROWS if self._moving else _PLAYER_IDLE_ROWS
        row = self._spritesheet[rows[self._direction]]
        if self._anim_col >= len(row):
            return None
        return row[self._anim_col]

    def handle_input(self, keys, tilemap):
        """
        Read WASD / arrow keys and move the player if the destination is clear.

        Also ticks timers, applies knockback, and advances the idle/walk
        animation — call once per frame.
        Attacks are triggered separately by Game (Space / F via try_attack()).
        """
        self.update_timers(tilemap)

        dx = 0
        dy = 0

        if keys[pygame.K_LEFT]  or keys[pygame.K_a]:
            dx = -1
        elif keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            dx =  1

        if keys[pygame.K_UP]   or keys[pygame.K_w]:
            dy = -1
        elif keys[pygame.K_DOWN]  or keys[pygame.K_s]:
            dy =  1

        # Normalise diagonal input so all 8 directions move at PLAYER_SPEED
        if dx != 0 and dy != 0:
            dx *= _DIAGONAL_FACTOR
            dy *= _DIAGONAL_FACTOR
        dx *= PLAYER_SPEED
        dy *= PLAYER_SPEED

        # Update facing direction (horizontal beats vertical; unchanged on no input)
        if dx > 0:
            self._direction = self.RIGHT
        elif dx < 0:
            self._direction = self.LEFT
        elif dy < 0:
            self._direction = self.UP
        elif dy > 0:
            self._direction = self.DOWN

        moved = False

        # Try horizontal movement independently
        if dx != 0:
            new_x = self._x + dx
            if self._corners_clear(new_x, self._y, tilemap):
                self._x = new_x
                moved = True

        # Try vertical movement independently (allows wall-sliding)
        if dy != 0:
            new_y = self._y + dy
            if self._corners_clear(self._x, new_y, tilemap):
                self._y = new_y
                moved = True

        self._moving = moved
        self._update_animation()

    def draw(self, surface: pygame.Surface, camera):
        """
        Draw the player sprite (or fallback rectangle/arrow), attack hitbox,
        and level-up glow ring.

        Args:
            surface: The pygame surface to draw onto.
            camera:  Camera instance — used to convert world → screen coords.
        """
        # --- Invincibility flash ---
        if self.invincibility_timer > 0 and self.invincibility_timer % 6 < 3:
            return  # skip drawing this frame (flash effect)

        screen_rect = camera.apply(self.rect)

        # --- Attack hitbox preview ---
        if self.is_attacking:
            atk_world_rect  = self.get_attack_rect()
            atk_screen_rect = camera.apply(atk_world_rect)
            # Reuse the pre-allocated surface matching this orientation
            if self._direction in (self.UP, self.DOWN):
                preview_surf = self._attack_surface_vertical
            else:
                preview_surf = self._attack_surface
            surface.blit(preview_surf, atk_screen_rect.topleft)

        # Main body — sprite sheet when available, primitive fallback otherwise
        sprite_frame = self._current_sprite_frame()
        if sprite_frame is not None:
            sprite_rect = sprite_frame.get_rect(center=screen_rect.center)
            surface.blit(sprite_frame, sprite_rect.topleft)
        else:
            pygame.draw.rect(surface, PLAYER_COLOR, screen_rect)
            self._draw_arrow(surface, screen_rect)

        # --- Level-up glow ring ---
        if self.level_up_flash_timer > 0:
            glow_rect = screen_rect.inflate(8, 8)
            alpha = min(255, self.level_up_flash_timer * 4)
            # Clear and re-draw the glow surface with current alpha
            self._glow_surface.fill((0, 0, 0, 0))  # clear
            pygame.draw.rect(self._glow_surface, (*HUD_LEVEL_UP_COLOR, alpha), self._glow_surface.get_rect(), 3)
            surface.blit(self._glow_surface, (glow_rect.x, glow_rect.y))

    def _draw_arrow(self, surface: pygame.Surface, screen_rect: pygame.Rect):
        """Draw a small solid triangle indicating the player's facing direction."""
        cx = screen_rect.centerx
        cy = screen_rect.centery
        r  = screen_rect        # shorthand
        tip_inset = 5           # how far the tip pokes toward the edge
        side_half = 5           # half-width of the arrow base

        if self._direction == self.RIGHT:
            points = [
                (r.right - tip_inset,     cy),
                (r.centerx - side_half,   cy - side_half),
                (r.centerx - side_half,   cy + side_half),
            ]
        elif self._direction == self.LEFT:
            points = [
                (r.left  + tip_inset,     cy),
                (r.centerx + side_half,   cy - side_half),
                (r.centerx + side_half,   cy + side_half),
            ]
        elif self._direction == self.UP:
            points = [
                (cx,                      r.top    + tip_inset),
                (cx - side_half,          r.centery + side_half),
                (cx + side_half,          r.centery + side_half),
            ]
        else:  # DOWN
            points = [
                (cx,                      r.bottom - tip_inset),
                (cx - side_half,          r.centery - side_half),
                (cx + side_half,          r.centery - side_half),
            ]

        pygame.draw.polygon(surface, _ARROW_COLOR, points)
