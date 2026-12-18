# tests/test_assets.py — asset path resolution and cached image loading.

import assets


def test_load_image_loads_potion_png_with_expected_size():
    assets.clear_cache()
    image = assets.load_image("items/health_potion.png")
    assert image is not None
    assert image.get_size() == (16, 16)
    assert image.get_at((0, 0))[3] == 0


def test_load_image_missing_returns_none():
    assets.clear_cache()
    assert assets.load_image("missing/nope.png") is None


def test_load_image_caches_loaded_surfaces():
    assets.clear_cache()
    first = assets.load_image("items/health_potion.png")
    second = assets.load_image("items/health_potion.png")
    assert first is not None
    assert first is second
