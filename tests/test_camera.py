# tests/test_camera.py — camera clamping, lerp, shake and apply().

import pygame
import pytest

import camera as camera_mod
from camera import Camera
from settings import SCREEN_WIDTH, SCREEN_HEIGHT


def _player_rect(center_x, center_y, size=28):
    return pygame.Rect(center_x - size // 2, center_y - size // 2, size, size)


def test_initial_state():
    cam = Camera(2000, 1500)
    assert cam.map_width_px == 2000
    assert cam.map_height_px == 1500
    assert cam.offset_x == 0.0
    assert cam.offset_y == 0.0
    assert cam.shake_duration == 0
    assert cam.shake_intensity == 0
    assert cam.shake_offset_x == 0.0
    assert cam.shake_offset_y == 0.0
    assert cam.lerp_factor == pytest.approx(0.1)


def test_lerp_moves_fraction_toward_target():
    cam = Camera(2000, 2000)
    rect = _player_rect(1000, 1000)
    cam.update(rect)
    # target_x = 1000 - 400 = 600, target_y = 1000 - 300 = 700
    assert cam.offset_x == pytest.approx(600 * 0.1)
    assert cam.offset_y == pytest.approx(700 * 0.1)

    # Repeated updates converge toward the target.
    for _ in range(400):
        cam.update(rect)
    assert cam.offset_x == pytest.approx(600, abs=1e-3)
    assert cam.offset_y == pytest.approx(700, abs=1e-3)


def test_clamps_to_map_bounds():
    cam = Camera(2000, 1500)
    # Player at top-left -> target negative -> offset clamped to 0.
    cam.update(_player_rect(10, 10))
    assert cam.offset_x == 0.0
    assert cam.offset_y == 0.0

    # Player far past bottom-right -> offset clamped to map - screen.
    far = _player_rect(5000, 5000)
    for _ in range(400):
        cam.update(far)
    assert cam.offset_x == pytest.approx(2000 - SCREEN_WIDTH)
    assert cam.offset_y == pytest.approx(1500 - SCREEN_HEIGHT)


def test_map_smaller_than_screen_stays_at_zero():
    cam = Camera(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
    rect = _player_rect(100, 100)
    for _ in range(50):
        cam.update(rect)
    assert cam.offset_x == 0.0
    assert cam.offset_y == 0.0


def test_snap_to_centers_immediately_without_lerp():
    cam = Camera(2000, 2000)
    rect = _player_rect(1000, 1000)
    cam.snap_to(rect)
    # No interpolation: offset lands exactly on the target.
    assert cam.offset_x == pytest.approx(1000 - SCREEN_WIDTH / 2)
    assert cam.offset_y == pytest.approx(1000 - SCREEN_HEIGHT / 2)


def test_snap_to_clamps_to_map_bounds():
    cam = Camera(2000, 1500)
    # Top-left -> clamped to 0.
    cam.snap_to(_player_rect(10, 10))
    assert cam.offset_x == 0.0
    assert cam.offset_y == 0.0

    # Bottom-right -> clamped to map - screen.
    cam.snap_to(_player_rect(5000, 5000))
    assert cam.offset_x == pytest.approx(2000 - SCREEN_WIDTH)
    assert cam.offset_y == pytest.approx(1500 - SCREEN_HEIGHT)


def test_snap_to_map_smaller_than_screen_stays_at_zero():
    cam = Camera(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
    cam.snap_to(_player_rect(100, 100))
    assert cam.offset_x == 0.0
    assert cam.offset_y == 0.0


def test_snap_to_clears_active_shake():
    cam = Camera(2000, 2000)
    cam.trigger_shake(9, 30)
    cam.shake_offset_x = 4.0
    cam.shake_offset_y = -4.0

    cam.snap_to(_player_rect(1000, 1000))

    assert cam.shake_duration == 0
    assert cam.shake_intensity == 0
    assert cam.shake_offset_x == 0.0
    assert cam.shake_offset_y == 0.0


def test_snap_to_places_player_on_screen():
    cam = Camera(2000, 2000)
    rect = _player_rect(1000, 1000)
    cam.snap_to(rect)
    on_screen = cam.apply(rect)
    assert 0 <= on_screen.centerx <= SCREEN_WIDTH
    assert 0 <= on_screen.centery <= SCREEN_HEIGHT


def test_trigger_shake_and_decay(monkeypatch):
    cam = Camera(2000, 2000)
    rect = _player_rect(1000, 1000)

    monkeypatch.setattr(camera_mod.random, "uniform", lambda a, b: b)
    cam.trigger_shake(5, 2)
    assert cam.shake_intensity == 5
    assert cam.shake_duration == 2

    cam.update(rect)
    assert cam.shake_duration == 1
    assert cam.shake_offset_x == 5
    assert cam.shake_offset_y == 5

    cam.update(rect)
    assert cam.shake_duration == 0
    # Offsets are still set on the frame the duration reaches zero.
    assert cam.shake_offset_x == 5

    cam.update(rect)
    assert cam.shake_duration == 0
    assert cam.shake_offset_x == 0.0
    assert cam.shake_offset_y == 0.0


def test_shake_offsets_within_intensity():
    cam = Camera(2000, 2000)
    rect = _player_rect(1000, 1000)
    cam.trigger_shake(7, 20)
    for _ in range(20):
        cam.update(rect)
        assert -7 <= cam.shake_offset_x <= 7
        assert -7 <= cam.shake_offset_y <= 7


def test_apply_and_offset_include_shake():
    cam = Camera(2000, 2000)
    cam.offset_x = 100.6
    cam.offset_y = 50.2
    cam.shake_offset_x = 3.0
    cam.shake_offset_y = -2.0

    src = pygame.Rect(200, 300, 28, 32)
    result = cam.apply(src)
    assert result == pygame.Rect(200 - 103, 300 - 48, 28, 32)
    # Original rect is not mutated.
    assert src == pygame.Rect(200, 300, 28, 32)
    # offset property includes shake for tilemap drawing.
    assert cam.offset == (pytest.approx(103.6), pytest.approx(48.2))
