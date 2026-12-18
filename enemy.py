# enemy.py — Enemy entity with patrol/chase AI and combat.

import math
import pygame
import sounds
from settings import (
    TILE_SIZE,
    ENEMY_MAX_HP, ENEMY_SPEED, ENEMY_DAMAGE,
    ENEMY_DETECT_RADIUS, ENEMY_LOSE_RADIUS,
    ENEMY_ATTACK_RANGE, ENEMY_ATTACK_COOLDOWN,
    ENEMY_COLOR, ENEMY_HIT_COLOR,
    HUD_HP_BAR_BG_COLOR, WHITE,
    ENEMY_XP_VALUE, ENEMY_KNOCKBACK_FORCE, ENEMY_KNOCKBACK_FRICTION,
    ENEMY_SIZE, ENEMY_HIT_FLASH_FRAMES, ENEMY_WAYPOINT_ARRIVE_DIST,
    PLAYER_HITBOX_SIZE,
)
from collision import corners_clear, line_of_sight_clear

# Arrow indicator color (darker red)
_ENEMY_ARROW_COLOR = tuple(max(0, c - 50) for c in ENEMY_COLOR)

# State constants
STATE_PATROL = 'patrol'
STATE_CHASE  = 'chase'


class Enemy:
    """
    An enemy character with two-state AI:

    PATROL — walks back and forth between two waypoints.
    CHASE  — pursues the player when they come within ENEMY_DETECT_RADIUS;
             gives up when distance exceeds ENEMY_LOSE_RADIUS.

    Collision uses the same four-corner tile-sampling as the Player.
    """

    # Direction constants (mirrors Player)
    RIGHT = 0
    DOWN  = 1
    LEFT  = 2
    UP    = 3

    def __init__(
        self,
        x: float,
        y: float,
        patrol_start: tuple,
        patrol_end: tuple,
        hp: int        = None,
        speed: float   = None,
        damage: int    = None,
        xp_value: int  = None,
    ):
        self._x: float = float(x)
        self._y: float = float(y)
        self._direction: int = self.DOWN

        # Convert tile waypoints to pixel centres
        self._waypoints = [
            (patrol_start[0] * TILE_SIZE + TILE_SIZE // 2 - ENEMY_SIZE // 2,
             patrol_start[1] * TILE_SIZE + TILE_SIZE // 2 - ENEMY_SIZE // 2),
            (patrol_end[0]   * TILE_SIZE + TILE_SIZE // 2 - ENEMY_SIZE // 2,
             patrol_end[1]   * TILE_SIZE + TILE_SIZE // 2 - ENEMY_SIZE // 2),
        ]
        self._waypoint_index: int = 0

        self.state: str = STATE_PATROL

        _hp              = hp     if hp     is not None else ENEMY_MAX_HP
        self.hp: int     = _hp
        self.max_hp: int = _hp
        self._speed: float  = speed  if speed  is not None else ENEMY_SPEED
        self.damage: int    = damage if damage is not None else ENEMY_DAMAGE
        self.xp_value: int  = xp_value if xp_value is not None else ENEMY_XP_VALUE

        self.attack_cooldown_timer: int = 0
        self._hit_flash_timer: int = 0
        self.attack_visual_timer: int = 0 # Added for visual feedback

        self.knockback_vx: float = 0.0
        self.knockback_vy: float = 0.0

    # ------------------------------------------------------------------ #
    #  Properties                                                          #
    # ------------------------------------------------------------------ #

    @property
    def rect(self) -> pygame.Rect:
        """Current bounding box in world-pixel space."""
        return pygame.Rect(int(self._x), int(self._y), ENEMY_SIZE, ENEMY_SIZE)

    @property
    def is_dead(self) -> bool:
        """True when HP reaches zero."""
        return self.hp <= 0

    # ------------------------------------------------------------------ #
    #  Private helpers                                                     #
    # ------------------------------------------------------------------ #

    def _corners_clear(self, px: float, py: float, tilemap) -> bool:
        """Return True if all four corners of the enemy bbox at (px, py) are floor."""
        return corners_clear(px, py, ENEMY_SIZE, tilemap)

    def _move_toward(
        self, target_x: float, target_y: float, tilemap, avoid_rect=None
    ) -> bool:
        """
        Move one step toward (target_x, target_y) at ENEMY_SPEED.

        If *avoid_rect* is supplied, movement that would overlap it is blocked
        (used while chasing so the enemy stops beside the player instead of
        walking underneath them).

        Returns True if any movement occurred (used by patrol to detect being
        stuck so it can switch waypoints).
        """
        dx = target_x - self._x
        dy = target_y - self._y
        dist = math.hypot(dx, dy)

        if dist == 0:
            return False

        # Normalise and scale to this enemy's movement speed
        step_x = (dx / dist) * self._speed
        step_y = (dy / dist) * self._speed

        def blocked(nx: float, ny: float) -> bool:
            if not self._corners_clear(nx, ny, tilemap):
                return True
            if avoid_rect is not None:
                candidate = pygame.Rect(int(nx), int(ny), ENEMY_SIZE, ENEMY_SIZE)
                if candidate.colliderect(avoid_rect):
                    return True
            return False

        moved = False

        # Try X axis
        new_x = self._x + step_x
        if not blocked(new_x, self._y):
            self._x = new_x
            moved = True

        # Try Y axis (independent — allows wall-sliding)
        new_y = self._y + step_y
        if not blocked(self._x, new_y):
            self._y = new_y
            moved = True

        # Update facing direction based on dominant movement axis
        if abs(step_x) >= abs(step_y):
            self._direction = self.RIGHT if step_x > 0 else self.LEFT
        else:
            self._direction = self.DOWN if step_y > 0 else self.UP

        return moved

    # ------------------------------------------------------------------ #
    #  Public API — update                                                 #
    # ------------------------------------------------------------------ #

    def update(self, player_rect: pygame.Rect, tilemap):
        """
        Run the AI state machine and tick timers.  Call once per frame.

        Args:
            player_rect: The player's current world-space bounding box.
            tilemap:     TileMap instance for wall queries.
        """
        # --- Timer ticks ---
        if self.attack_cooldown_timer > 0:
            self.attack_cooldown_timer -= 1
        if self._hit_flash_timer > 0:
            self._hit_flash_timer -= 1
        if self.attack_visual_timer > 0:
            self.attack_visual_timer -= 1

        # --- Apply knockback (before AI movement) ---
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
            self.knockback_vx *= ENEMY_KNOCKBACK_FRICTION
            self.knockback_vy *= ENEMY_KNOCKBACK_FRICTION
            if abs(self.knockback_vx) <= 0.5:
                self.knockback_vx = 0.0
            if abs(self.knockback_vy) <= 0.5:
                self.knockback_vy = 0.0
        else:
            self.knockback_vx = 0.0
            self.knockback_vy = 0.0

        # --- Distance to player ---
        px = player_rect.centerx
        py = player_rect.centery
        ex = self._x + ENEMY_SIZE / 2
        ey = self._y + ENEMY_SIZE / 2
        dist = math.hypot(px - ex, py - ey)

        # --- State transitions ---
        if self.state == STATE_PATROL:
            if dist <= ENEMY_DETECT_RADIUS and line_of_sight_clear(
                ex, ey, px, py, tilemap
            ):
                self.state = STATE_CHASE
        elif self.state == STATE_CHASE:
            if dist > ENEMY_LOSE_RADIUS or not line_of_sight_clear(
                ex, ey, px, py, tilemap
            ):
                self.state = STATE_PATROL

        # --- Behaviour ---
        if self.state == STATE_PATROL:
            self._do_patrol(tilemap)
        else:
            self._do_chase(player_rect, tilemap)

    def _do_patrol(self, tilemap):
        """Walk toward the current waypoint; switch when close enough or stuck."""
        wp_x, wp_y = self._waypoints[self._waypoint_index]
        dx = wp_x - self._x
        dy = wp_y - self._y
        dist = math.hypot(dx, dy)

        # Arrived at waypoint (within ENEMY_WAYPOINT_ARRIVE_DIST px) — switch target
        if dist < ENEMY_WAYPOINT_ARRIVE_DIST:
            self._waypoint_index = 1 - self._waypoint_index
            return

        moved = self._move_toward(wp_x, wp_y, tilemap)

        # If completely stuck (both axes blocked), switch waypoint to avoid deadlock
        if not moved:
            self._waypoint_index = 1 - self._waypoint_index
            return

        # Also switch if the move made no progress toward the waypoint (e.g.
        # sliding along a wall with the other axis blocked).
        new_dist = math.hypot(wp_x - self._x, wp_y - self._y)
        if new_dist >= dist:
            self._waypoint_index = 1 - self._waypoint_index

    def _do_chase(self, player_rect: pygame.Rect, tilemap):
        """Move toward the player, stopping at the edge of their hitbox."""
        player_hitbox = pygame.Rect(0, 0, PLAYER_HITBOX_SIZE, PLAYER_HITBOX_SIZE)
        player_hitbox.center = player_rect.center
        self._move_toward(
            float(player_rect.centerx - ENEMY_SIZE // 2),
            float(player_rect.centery - ENEMY_SIZE // 2),
            tilemap,
            avoid_rect=player_hitbox,
        )

    # ------------------------------------------------------------------ #
    #  Public API — combat                                                 #
    # ------------------------------------------------------------------ #

    def get_attack_rect(self) -> pygame.Rect:
        """
        Return the world-space Rect of the enemy's frontal attack hitbox.

        Mirrors Player.get_attack_rect(): the hitbox extends
        ENEMY_ATTACK_RANGE pixels in front of the facing direction.
        """
        r = self.rect
        if self._direction == self.RIGHT:
            return pygame.Rect(r.right, r.top, ENEMY_ATTACK_RANGE, ENEMY_SIZE)
        elif self._direction == self.LEFT:
            return pygame.Rect(r.left - ENEMY_ATTACK_RANGE, r.top, ENEMY_ATTACK_RANGE, ENEMY_SIZE)
        elif self._direction == self.UP:
            return pygame.Rect(r.left, r.top - ENEMY_ATTACK_RANGE, ENEMY_SIZE, ENEMY_ATTACK_RANGE)
        else:  # DOWN
            return pygame.Rect(r.left, r.bottom, ENEMY_SIZE, ENEMY_ATTACK_RANGE)

    def can_attack_player(self, player_rect: pygame.Rect) -> bool:
        """
        Return True if the player is within the enemy's frontal attack range
        (or overlapping the enemy's body) and the cooldown has expired.
        """
        if self.attack_cooldown_timer != 0:
            return False
        return (
            self.get_attack_rect().colliderect(player_rect)
            or self.rect.colliderect(player_rect)
        )

    def do_attack(self):
        """Register an attack — resets the cooldown timer and triggers visual."""
        self.attack_cooldown_timer = ENEMY_ATTACK_COOLDOWN
        self.attack_visual_timer = 10 # Show strike for 10 frames

    def take_damage(self, amount: int):
        """Reduce HP (floored at 0) and trigger the white-flash effect."""
        self.hp = max(0, self.hp - amount)
        self._hit_flash_timer = ENEMY_HIT_FLASH_FRAMES
        sounds.play_hit_enemy()

    def apply_knockback(self, from_x: float, from_y: float):
        """Apply knockback away from (from_x, from_y)."""
        dx = self.rect.centerx - from_x
        dy = self.rect.centery - from_y
        dist = math.hypot(dx, dy)
        if dist == 0:
            dx, dy = 0.0, 1.0
            dist = 1.0
        self.knockback_vx = (dx / dist) * ENEMY_KNOCKBACK_FORCE
        self.knockback_vy = (dy / dist) * ENEMY_KNOCKBACK_FORCE

    # ------------------------------------------------------------------ #
    #  Rendering                                                           #
    # ------------------------------------------------------------------ #

    def draw(self, surface: pygame.Surface, camera):
        """
        Draw the enemy body, optional HP bar, and facing arrow.
        Also draws a strike visual when attacking.

        Args:
            surface: The pygame surface to draw onto.
            camera:  Camera instance for world→screen transform.
        """
        screen_rect = camera.apply(self.rect)

        # Body color — flash white when recently hit
        color = ENEMY_HIT_COLOR if self._hit_flash_timer > 0 else ENEMY_COLOR
        pygame.draw.rect(surface, color, screen_rect)

        # --- Attack strike visual ---
        if self.attack_visual_timer > 0:
            # Draw a red rectangle over the attack hitbox
            strike_screen_rect = camera.apply(self.get_attack_rect())
            pygame.draw.rect(surface, (255, 0, 0), strike_screen_rect)

        # HP bar — only visible when the enemy has taken damage
        if self.hp < self.max_hp:
            self._draw_hp_bar(surface, screen_rect)

        # Facing arrow
        self._draw_arrow(surface, screen_rect)

    def _draw_hp_bar(self, surface: pygame.Surface, screen_rect: pygame.Rect):
        """Draw a small HP bar 4px above the enemy rect."""
        bar_w = screen_rect.width
        bar_h = 4
        bar_x = screen_rect.x
        bar_y = screen_rect.y - bar_h - 2   # 2px gap above the enemy

        # Background
        bg_rect = pygame.Rect(bar_x, bar_y, bar_w, bar_h)
        pygame.draw.rect(surface, HUD_HP_BAR_BG_COLOR, bg_rect)

        # HP fill
        fill_w = max(0, int(bar_w * (self.hp / self.max_hp)))
        if fill_w > 0:
            fill_rect = pygame.Rect(bar_x, bar_y, fill_w, bar_h)
            pygame.draw.rect(surface, ENEMY_COLOR, fill_rect)

        # 1px border
        pygame.draw.rect(surface, WHITE, bg_rect, 1)

    def _draw_arrow(self, surface: pygame.Surface, screen_rect: pygame.Rect):
        """Draw a small directional triangle on the enemy body."""
        cx = screen_rect.centerx
        cy = screen_rect.centery
        r  = screen_rect
        tip_inset = 4
        side_half = 4

        if self._direction == self.RIGHT:
            points = [
                (r.right - tip_inset,   cy),
                (r.centerx - side_half, cy - side_half),
                (r.centerx - side_half, cy + side_half),
            ]
        elif self._direction == self.LEFT:
            points = [
                (r.left  + tip_inset,   cy),
                (r.centerx + side_half, cy - side_half),
                (r.centerx + side_half, cy + side_half),
            ]
        elif self._direction == self.UP:
            points = [
                (cx,                    r.top    + tip_inset),
                (cx - side_half,        r.centery + side_half),
                (cx + side_half,        r.centery + side_half),
            ]
        else:  # DOWN
            points = [
                (cx,                    r.bottom - tip_inset),
                (cx - side_half,        r.centery - side_half),
                (cx + side_half,        r.centery - side_half),
            ]

        pygame.draw.polygon(surface, _ENEMY_ARROW_COLOR, points)
