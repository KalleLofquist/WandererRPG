# tests/test_assets.py — asset path resolution and cached image loading.

import assets


def test_load_image_loads_potion_png_with_expected_size():
    assets.clear_cache()
    image = assets.load_image("items/health_potion.png")
    assert image is not None
    assert image.get_size() == (16, 16)


def test_load_image_missing_returns_none():
    assets.clear_cache()
    assert assets.load_image("missing/nope.png") is None


def test_load_image_caches_loaded_surfaces():
    assets.clear_cache()
    first = assets.load_image("items/health_potion.png")
    second = assets.load_image("items/health_potion.png")
    assert first is not None
    assert first is second


def test_load_spritesheet_slices_grid():
    assets.clear_cache()
    rows = assets.load_spritesheet("sprites/FOXSPRITESHEET.png", 32, 32)
    assert rows is not None
    assert len(rows) == 13
    assert all(len(row) == 4 for row in rows)
    assert rows[0][0].get_size() == (32, 32)


def test_load_spritesheet_missing_returns_none():
    assets.clear_cache()
    assert assets.load_spritesheet("missing/nope.png", 32, 32) is None
