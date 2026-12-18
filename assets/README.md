# Assets

All game art and audio live under this folder. Every asset is optional: when a
file is missing, the renderer/audio system falls back to its procedural shapes
and sounds.

## Layout

```text
assets/
  tiles/
    town/       # 32x32 PNG: floor.png, wall.png, exit.png
    dungeon/    # 32x32 PNG: floor.png, wall.png, exit.png
  sprites/      # player.png (28x28), enemy.png (32x32), npc_*.png (28x28)
  items/        # 16x16 PNG, centred in a tile (e.g. health_potion.png)
  audio/
    sfx/        # short WAV files (44.1 kHz, 16-bit, mono)
    music/      # OGG tracks (town.ogg, dungeon.ogg)
  ui/           # optional UI graphics (e.g. 776x130 dialogue_panel.png)
```

Images should be PNG with alpha transparency, authored at their native pixel
size. `assets.py` resolves paths relative to this folder and caches loaded
surfaces.
