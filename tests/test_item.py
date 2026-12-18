# tests/test_item.py — Item base class and HealthPotion behavior.

import pygame
import pytest

import item as item_mod
import sounds
from camera import Camera
from item import HealthPotion, Item
from settings import (
    ITEM_SIZE,
    POTION_HEAL_AMOUNT,
    POTION_COLOR,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TILE_SIZE,
)


class FakePlayer:
    def __init__(self, hp=50, max_hp=100):
        self.hp = hp
        self.max_hp = max_hp


def test_item_base_methods_raise_not_implemented():
    item = Item(1, 1)
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    cam = Camera(2000, 2000)
    with pytest.raises(NotImplementedError):
        item.draw(surface, cam, 0)
    with pytest.raises(NotImplementedError):
        item.on_pickup(FakePlayer())


def test_potion_is_centered_in_its_tile():
    potion = HealthPotion(4, 5)
    expected_x = 4 * TILE_SIZE + (TILE_SIZE - ITEM_SIZE) // 2
    expected_y = 5 * TILE_SIZE + (TILE_SIZE - ITEM_SIZE) // 2
    assert potion.rect == pygame.Rect(expected_x, expected_y, ITEM_SIZE, ITEM_SIZE)


def test_potion_heals_and_is_consumed():
    calls = []
    original = sounds.play_potion

    def fake_play():
        calls.append(True)

    sounds.play_potion = fake_play
    try:
        potion = HealthPotion(0, 0)
        p = FakePlayer(hp=50, max_hp=100)
        assert potion.on_pickup(p) is True
        assert p.hp == 50 + POTION_HEAL_AMOUNT
        assert calls == [True]
    finally:
        sounds.play_potion = original


def test_potion_heal_is_capped_at_max_hp():
    potion = HealthPotion(0, 0)
    p = FakePlayer(hp=90, max_hp=100)
    assert potion.on_pickup(p) is True
    assert p.hp == 100


def test_potion_at_full_hp_stays_on_ground():
    calls = []
    original = sounds.play_potion

    def fake_play():
        calls.append(True)

    sounds.play_potion = fake_play
    try:
        potion = HealthPotion(0, 0)
        p = FakePlayer(hp=100, max_hp=100)
        assert potion.on_pickup(p) is False
        assert p.hp == 100
        assert calls == []
    finally:
        sounds.play_potion = original


def test_potion_does_not_revive_a_dead_player():
    calls = []
    original = sounds.play_potion

    def fake_play():
        calls.append(True)

    sounds.play_potion = fake_play
    try:
        potion = HealthPotion(0, 0)
        p = FakePlayer(hp=0, max_hp=100)
        assert potion.on_pickup(p) is False
        assert p.hp == 0
        assert calls == []
    finally:
        sounds.play_potion = original


def test_potion_draw_uses_sprite_asset():
    potion = HealthPotion(2, 3)
    cam = Camera(2000, 2000)
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    surface.fill((0, 0, 0))

    potion.draw(surface, cam, 0)

    screen_rect = cam.apply(potion.rect)
    assert potion._sprite is not None
    assert potion._sprite.get_size() == (ITEM_SIZE, ITEM_SIZE)
    # The frame must match a direct blit of the sprite (not the fallback square).
    expected = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    expected.fill((0, 0, 0))
    expected.blit(potion._sprite, screen_rect.topleft)
    assert pygame.image.tobytes(surface, "RGB") == pygame.image.tobytes(expected, "RGB")


def test_potion_draw_fallback_pulses_without_asset(monkeypatch):
    monkeypatch.setattr(item_mod.assets, "load_image", lambda relative_path: None)
    potion = HealthPotion(2, 3)
    assert potion._sprite is None
    cam = Camera(2000, 2000)
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    for frame in range(0, 90, 7):
        surface.fill((0, 0, 0))
        potion.draw(surface, cam, frame)
        # The centre pixel is the pulsing potion colour (16x16 item).
        center = cam.apply(potion.rect).center
        r, g, b, _ = surface.get_at(center)
        # Colour stays within ±30 of the base colour on every channel.
        assert abs(r - POTION_COLOR[0]) <= 30
        assert abs(g - POTION_COLOR[1]) <= 30
        assert abs(b - POTION_COLOR[2]) <= 30
