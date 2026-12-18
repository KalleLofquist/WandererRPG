# item.py — Collectible items: base class and HealthPotion.

import math
import pygame
import assets
import sounds
from settings import (
    TILE_SIZE, ITEM_SIZE,
    POTION_COLOR, POTION_HEAL_AMOUNT, POTION_PULSE_FRAMES,
)

# Items are rendered as ITEM_SIZE × ITEM_SIZE squares (smaller than the player)


class Item:
    """
    Abstract base class for all collectible items.

    Subclasses must implement:
        draw(surface, camera, frame_counter)  — rendering
        on_pickup(player)                     — called on collection;
                                                return True to remove the item
    """

    def __init__(self, tile_col: int, tile_row: int):
        """
        Args:
            tile_col: Tile column of the item (centred within the tile).
            tile_row: Tile row of the item.
        """
        # Centre the item within its tile
        self._x = tile_col * TILE_SIZE + (TILE_SIZE - ITEM_SIZE) // 2
        self._y = tile_row * TILE_SIZE + (TILE_SIZE - ITEM_SIZE) // 2

    @property
    def rect(self) -> pygame.Rect:
        """World-space bounding box for pickup collision detection."""
        return pygame.Rect(int(self._x), int(self._y), ITEM_SIZE, ITEM_SIZE)

    def draw(self, surface: pygame.Surface, camera, frame_counter: int) -> None:
        """Override in subclasses."""
        raise NotImplementedError

    def on_pickup(self, player) -> bool:
        """
        Called when the player collides with this item.

        Returns:
            True  — remove this item from the world.
            False — keep it (e.g. can't pick up right now).
        """
        raise NotImplementedError


class HealthPotion(Item):
    """
    A green flask that restores POTION_HEAL_AMOUNT HP to the player.

    Uses assets/items/health_potion.png when present; otherwise falls back to
    a pulsing green square so the game still runs without assets.
    """

    def __init__(self, tile_col: int, tile_row: int):
        super().__init__(tile_col, tile_row)
        self._sprite = assets.load_image("items/health_potion.png")

    def draw(self, surface: pygame.Surface, camera, frame_counter: int) -> None:
        """
        Draw the potion sprite at its world position, or a pulsing green
        square if the sprite asset is unavailable.

        Args:
            surface:       Display surface.
            camera:        Camera instance for world→screen transform.
            frame_counter: Global frame counter used to drive the pulse fallback.
        """
        screen_rect = camera.apply(self.rect)
        if self._sprite is not None:
            surface.blit(self._sprite, screen_rect.topleft)
            return

        # Sinusoidal brightness oscillation ±30 around the base color
        pulse = math.sin(frame_counter / POTION_PULSE_FRAMES * 2.0 * math.pi)
        mod   = int(pulse * 30)
        color = tuple(max(0, min(255, c + mod)) for c in POTION_COLOR)

        pygame.draw.rect(surface, color, screen_rect)

        # Thin white border so it reads clearly against dark floors
        border = tuple(min(255, c + 60) for c in color)
        pygame.draw.rect(surface, border, screen_rect, 1)

    def on_pickup(self, player) -> bool:
        """
        Heal the player by up to POTION_HEAL_AMOUNT (capped at max HP).

        Returns True only if healing occurs (Option A: potion stays on ground if at full HP).
        """
        if player.hp <= 0:
            return False
        heal = min(POTION_HEAL_AMOUNT, player.max_hp - player.hp)
        if heal > 0:
            player.hp += heal
            sounds.play_potion()
            return True   # consumed on successful heal
        
        return False  # no heal, potion stays on ground
