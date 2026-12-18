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
  sprites/      # FOXSPRITESHEET.png (player, 32x32 frames), enemy.png, npc_*.png
  items/        # 16x16 PNG, centred in a tile (e.g. health_potion.png)
  audio/
    sfx/        # short WAV files (44.1 kHz, 16-bit, mono)
    music/      # OGG tracks (town.ogg, dungeon.ogg)
  ui/           # optional UI graphics (e.g. 776x130 dialogue_panel.png)
```

Images should be PNG with alpha transparency, authored at their native pixel
size. `assets.py` resolves paths relative to this folder and caches loaded
surfaces.

## Player spritesheet (`sprites/FOXSPRITESHEET.png`)

128×416 px = 4 columns × 13 rows of 32×32 frames (4-frame animations):

| Direction | Idle row | Walk row | Run row |
|---|---:|---:|---:|
| Down  | 0 | 5 | 6 |
| Right | 1 | 9 | 10 |
| Left  | 2 | 7 | 8 |
| Up    | 3 | 11 | 12 |

Row 4 contains single-frame direction poses (down, right, up, left). The game
currently uses the idle and walk rows; player facing constants are DOWN=1,
RIGHT=0, LEFT=2, UP=3.
