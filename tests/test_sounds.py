# tests/test_sounds.py — no-op safety and init smoke under dummy audio.

import pygame
import pytest

import sounds

SFX_FUNCS = (
    sounds.play_swing,
    sounds.play_hit_enemy,
    sounds.play_hit_player,
    sounds.play_potion,
    sounds.play_dialogue,
    sounds.play_level_up,
)
MUSIC_FUNCS = (
    sounds.play_music_town,
    sounds.play_music_dungeon,
)


def test_play_functions_are_noops_before_init():
    # conftest resets cached Sound objects to None before every test.
    assert sounds._swing is None
    for func in SFX_FUNCS + MUSIC_FUNCS:
        func()
    sounds.stop_music()


def test_play_functions_are_safe_without_initialised_mixer(monkeypatch):
    monkeypatch.setattr(sounds, "_swing", object())
    monkeypatch.setattr(sounds, "_town_drone", object())
    monkeypatch.setattr(sounds, "_music_channel", object())
    monkeypatch.setattr(pygame.mixer, "get_init", lambda: None)

    for func in SFX_FUNCS + MUSIC_FUNCS:
        func()
    sounds.stop_music()


def test_init_is_noop_without_numpy(monkeypatch):
    monkeypatch.setattr(sounds, "_NUMPY_OK", False)
    sounds.init()
    assert sounds._swing is None
    assert sounds._music_channel is None


def test_init_is_noop_without_mixer(monkeypatch):
    monkeypatch.setattr(sounds, "_NUMPY_OK", True)
    monkeypatch.setattr(pygame.mixer, "get_init", lambda: None)
    sounds.init()
    assert sounds._swing is None
    assert sounds._music_channel is None


def test_init_smoke_under_dummy_audio():
    sounds.init()   # must not raise
    sounds.init()   # safe to call again

    for func in SFX_FUNCS + MUSIC_FUNCS:
        func()
    sounds.stop_music()

    if not sounds._NUMPY_OK:
        pytest.skip("numpy not available — procedural audio disabled")
    if not pygame.mixer.get_init():
        pytest.skip("mixer not initialised — procedural audio disabled")

    # With numpy and a live mixer, init() must actually build every asset.
    assert sounds._swing is not None
    assert sounds._hit_enemy is not None
    assert sounds._hit_player is not None
    assert sounds._potion is not None
    assert sounds._dialogue is not None
    assert sounds._level_up_sound is not None
    assert sounds._town_drone is not None
    assert sounds._dungeon_drone is not None
    assert sounds._music_channel is not None


def test_init_resets_stale_assets_before_regenerating(monkeypatch):
    """init() must clear old assets even if regeneration is disabled."""
    for name in (
        "_swing", "_hit_enemy", "_hit_player", "_potion", "_dialogue",
        "_level_up_sound", "_town_drone", "_dungeon_drone", "_music_channel",
    ):
        monkeypatch.setattr(sounds, name, object())

    # Force the early-return path (no numpy) and confirm everything is cleared.
    monkeypatch.setattr(sounds, "_NUMPY_OK", False)
    sounds.init()

    assert sounds._swing is None
    assert sounds._hit_enemy is None
    assert sounds._hit_player is None
    assert sounds._potion is None
    assert sounds._dialogue is None
    assert sounds._level_up_sound is None
    assert sounds._town_drone is None
    assert sounds._dungeon_drone is None
    assert sounds._music_channel is None


def test_init_partial_generation_failure_does_not_abort(monkeypatch):
    """A failure building one asset must not prevent the others (or raise)."""
    if not sounds._NUMPY_OK:
        pytest.skip("numpy not available")
    monkeypatch.setattr(pygame.mixer, "get_init", lambda: (44100, -16, 2))

    class _FakeSound:
        def set_volume(self, value):
            pass

    sentinel = _FakeSound()
    calls = {"n": 0}

    def flaky_to_sound(arr):
        calls["n"] += 1
        # Fail on the very first conversion (the swing sound) only.
        if calls["n"] == 1:
            raise RuntimeError("synthetic generation failure")
        return sentinel

    monkeypatch.setattr(sounds, "_to_sound", flaky_to_sound)
    monkeypatch.setattr(pygame.mixer, "set_reserved", lambda n: None)
    monkeypatch.setattr(pygame.mixer, "Channel", lambda idx: sentinel)

    sounds.init()  # must not raise

    # The failed first asset stays None, but later assets were still built.
    assert sounds._swing is None
    assert sounds._hit_enemy is sentinel
    assert sounds._hit_player is sentinel
    assert sounds._potion is sentinel
    assert sounds._dialogue is sentinel
    assert sounds._level_up_sound is sentinel
    assert sounds._town_drone is sentinel
    assert sounds._dungeon_drone is sentinel
    assert sounds._music_channel is sentinel


def test_sound_helper_waveforms():
    if not sounds._NUMPY_OK:
        pytest.skip("numpy not available")
    import numpy as np

    sweep = sounds._sweep_sound(440.0, 220.0, 0.05)
    assert isinstance(sweep, np.ndarray)
    assert sweep.dtype == np.int16
    assert len(sweep) == int(sounds._SAMPLE_RATE * 0.05)
    assert np.abs(sweep).max() <= 32767

    sine = sounds._sine_sound(440.0, 0.05)
    assert len(sine) == len(sweep)


def test_to_sound_matches_mono_mixer_shape(monkeypatch):
    if not sounds._NUMPY_OK:
        pytest.skip("numpy not available")
    import numpy as np

    captured = []
    sentinel = object()
    monkeypatch.setattr(pygame.mixer, "get_init", lambda: (44100, -16, 1))
    monkeypatch.setattr(
        pygame.sndarray, "make_sound", lambda arr: captured.append(arr) or sentinel
    )

    result = sounds._to_sound(np.array([1, 2, 3], dtype=np.int16))

    assert result is sentinel
    assert captured[0].ndim == 1
    assert captured[0].tolist() == [1, 2, 3]


def test_to_sound_matches_stereo_mixer_shape(monkeypatch):
    if not sounds._NUMPY_OK:
        pytest.skip("numpy not available")
    import numpy as np

    captured = []
    sentinel = object()
    monkeypatch.setattr(pygame.mixer, "get_init", lambda: (44100, -16, 2))
    monkeypatch.setattr(
        pygame.sndarray, "make_sound", lambda arr: captured.append(arr) or sentinel
    )

    result = sounds._to_sound(np.array([1, 2, 3], dtype=np.int16))

    assert result is sentinel
    assert captured[0].shape == (3, 2)
    assert (captured[0][:, 0] == np.array([1, 2, 3], dtype=np.int16)).all()
    assert (captured[0][:, 1] == np.array([1, 2, 3], dtype=np.int16)).all()


def test_init_builds_all_assets_with_mono_mixer(monkeypatch):
    if not sounds._NUMPY_OK:
        pytest.skip("numpy not available")

    class FakeSound:
        def set_volume(self, value):
            pass

    created = []
    monkeypatch.setattr(pygame.mixer, "get_init", lambda: (44100, -16, 1))
    monkeypatch.setattr(
        pygame.sndarray,
        "make_sound",
        lambda arr: created.append(arr) or FakeSound(),
    )
    monkeypatch.setattr(pygame.mixer, "set_reserved", lambda n: None)
    monkeypatch.setattr(pygame.mixer, "Channel", lambda idx: object())

    sounds.init()

    assert sounds._swing is not None
    assert sounds._hit_enemy is not None
    assert sounds._hit_player is not None
    assert sounds._potion is not None
    assert sounds._dialogue is not None
    assert sounds._level_up_sound is not None
    assert sounds._town_drone is not None
    assert sounds._dungeon_drone is not None
    assert len(created) == 8
    assert all(arr.ndim == 1 for arr in created)


def test_hit_player_waveform_is_not_double_attenuated():
    if not sounds._NUMPY_OK:
        pytest.skip("numpy not available")
    if not pygame.mixer.get_init():
        pytest.skip("mixer not initialised")
    import numpy as np

    sounds.init()
    if sounds._hit_player is None:
        pytest.skip("hit_player asset could not be generated")

    samples = pygame.sndarray.samples(sounds._hit_player)
    # Full-scale generation + one set_volume(_SFX_VOL); double scaling would
    # leave the raw waveform at roughly 0.4x this amplitude.
    assert np.abs(samples).max() > 20000


def test_play_invokes_sound_play_when_mixer_ready(monkeypatch):
    played = []

    class FakeSound:
        def play(self):
            played.append("played")

    monkeypatch.setattr(pygame.mixer, "get_init", lambda: (44100, -16, 2))
    sounds._play(FakeSound())
    assert played == ["played"]


def test_play_swallows_pygame_errors(monkeypatch):
    class BrokenSound:
        def play(self):
            raise pygame.error("audio device lost")

    monkeypatch.setattr(pygame.mixer, "get_init", lambda: (44100, -16, 2))
    sounds._play(BrokenSound())  # must not raise
    sounds._play(None)


def test_play_music_starts_looping_and_stops(monkeypatch):
    events = []

    class FakeChannel:
        def stop(self):
            events.append("stop")

        def play(self, sound, loops=0):
            events.append(("play", sound, loops))

    drone = object()
    monkeypatch.setattr(pygame.mixer, "get_init", lambda: (44100, -16, 2))
    monkeypatch.setattr(sounds, "_music_channel", FakeChannel())
    monkeypatch.setattr(sounds, "_town_drone", drone)

    sounds.play_music_town()
    assert events == ["stop", ("play", drone, -1)]

    events.clear()
    sounds.stop_music()
    assert events == ["stop"]


def test_play_music_stops_previous_track_when_sound_missing(monkeypatch):
    events = []

    class FakeChannel:
        def stop(self):
            events.append("stop")

        def play(self, sound, loops=0):
            events.append(("play", sound, loops))

    monkeypatch.setattr(pygame.mixer, "get_init", lambda: (44100, -16, 2))
    monkeypatch.setattr(sounds, "_music_channel", FakeChannel())
    # Fixture resets _dungeon_drone to None, simulating a missing asset.
    assert sounds._dungeon_drone is None

    sounds.play_music_dungeon()

    assert events == ["stop"]


def test_play_music_swallows_pygame_errors(monkeypatch):
    class BrokenChannel:
        def stop(self):
            raise pygame.error("stop failed")

        def play(self, sound, loops=0):
            raise pygame.error("play failed")

    monkeypatch.setattr(pygame.mixer, "get_init", lambda: (44100, -16, 2))
    monkeypatch.setattr(sounds, "_music_channel", BrokenChannel())
    monkeypatch.setattr(sounds, "_dungeon_drone", object())

    sounds.play_music_dungeon()
    sounds.stop_music()
