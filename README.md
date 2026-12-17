# WandererRPG

A top-down 2D action RPG built from scratch in Python with pygame-ce. Started as a small learning project — grown one phase at a time.

---

## Features

- 🗺️ **Two explorable areas** — a Town and an underground Dungeon, connected by a map transition with a fade effect
- ⚔️ **Action melee combat** — swing your sword with `Space` / `F`; directional hitboxes, knockback and brief invincibility frames after taking a hit
- 🧠 **Enemy AI** — enemies patrol their rooms and chase you when you get close
- ⭐ **XP & leveling** — defeat enemies to earn XP; level up to raise your max HP and attack damage
- 📜 **Elder quest** — talk to the Elder in Town, slay 4 dungeon enemies, then return for a reward (150 XP + full heal) with an on-screen quest tracker
- 🗣️ **NPC dialogue** — multi-page dialogue with the Elder that adapts to your quest progress
- 🧪 **Health potions** — pick them up off the ground to restore 30 HP each
- ❤️ **HUD** — health bar, XP bar, level label and quest tracker always visible in the top-left corner
- 💥 **Juice** — hit flashes, screen shake, knockback and particle bursts on hits, kills and pickups
- ⏸️ **Pause & game over** — pause with `P`, and restart from the game-over screen with `R`
- 🔊 **Procedural audio** — all sound effects and ambient music generated at runtime, no audio files needed
- 🎨 **Pre-rendered tilemaps** — each map is rendered once to a cached surface with its own Town or Dungeon theme

---

## Getting Started

### Requirements

- Python 3.14
- pygame-ce 2.5.8
- numpy

### Installation

```bash
pip install -r requirements.txt
```

For development (tests + linting):

```bash
pip install -r requirements-dev.txt
```

> **Note:** This project uses **pygame-ce** (Community Edition), not standard pygame.
> Standard pygame does not have a Python 3.14 wheel — pygame-ce is a drop-in replacement with the same API.

### Run the game

```bash
python main.py
```

### Run the tests and linter

```bash
python -m pytest -q
ruff check .
```

---

## Controls

| Key | Action |
|-----|--------|
| `WASD` / Arrow keys | Move |
| `Space` / `F` | Attack |
| `E` | Talk to NPC / advance dialogue |
| `Q` | Close dialogue (concludes quest dialogue if on the last page) |
| `P` | Pause / resume |
| `R` | Restart from the game-over screen |
| `ESC` | Quit |

---

## The Elder's Quest

1. Talk to the **Elder** in Room A of the Town (walk up and press `E` to open the dialogue).
2. Advance to the **last page** and close the dialogue — with `E` or with `Q` — to **accept the quest**.
3. Head through the **southern exit** in Room D into the Dungeon and **slay 4 dungeon enemies**.
4. Return to the Elder. Once the quest shows **COMPLETE**, talk to him again and close the final page to claim your reward: **150 XP and a full heal**.

Closing the dialogue early with `Q` just dismisses it without accepting the quest or claiming the reward. Dungeon kills count toward the quest even before you accept it, so clearing the dungeon first and then accepting the quest completes it immediately. The quest description in the top-left HUD tracks your kill progress.

---

## Gameplay Tips

- Walk through the **southern exit** in Room D (bottom of the Town map) to enter the Dungeon, and use the exit tile in the Dungeon's entry room to return to Town
- Dead enemies and collected potions **stay gone** when you revisit a map — your progress persists for the whole run
- Pick up **green potions** to heal — they restore 30 HP each, and stay on the ground if you are already at full HP
- Dungeon enemies have more HP, hit harder, and move faster than Town enemies — and grant more XP
- You have **invincibility frames** after taking a hit — use them!
- Leveling up increases both your max HP and attack damage
- Press `P` to pause during play; press `R` on the game-over screen to start a fresh run
- While a dialogue box is open, gameplay is frozen — talk to the Elder to catch your breath

---

## Project Structure

```
WandererRPG/
├── main.py              # Entry point: pygame setup + Game.run()
├── game.py              # Game class — main loop, states, events, rendering
├── world.py             # World + MapState — builds and caches per-map state
├── settings.py          # All constants and configuration
├── maps.py              # Map definitions (Town + Dungeon)
├── tilemap.py           # Tile rendering, themes, and collision queries
├── camera.py            # Camera follow, clamping, and screen shake
├── collision.py         # Shared four-corner tile collision helper
├── player.py            # Player movement, combat, XP/leveling, rendering
├── enemy.py             # Enemy AI, attacks, and rendering
├── combat.py            # Per-frame combat resolution
├── npc.py               # NPC interaction and dialogue
├── quest.py             # DungeonClearQuest state machine
├── item.py              # Collectible items (health potions)
├── particles.py         # Particle effects
├── hud.py               # HUD drawing + game-over overlay
├── sounds.py            # Procedurally generated audio
├── tests/               # Pytest test suite
├── requirements.txt     # Runtime dependencies
├── requirements-dev.txt # Dev dependencies (pytest, ruff)
├── pyproject.toml       # Ruff / pytest configuration
├── LICENSE              # MIT license
├── README.md            # This file
└── AGENT.md             # Notes for AI agents / contributors
```

---

## Roadmap

- [x] Phase 1 — Player, tilemap, camera, movement, collision
- [x] Phase 2 — Action combat, enemy AI, health system, HUD
- [x] Phase 3 — NPC dialogue, items, second map, procedural audio
- [x] Phase 4 — XP/leveling, DungeonClearQuest + Elder reward, knockback, particles, screen shake, game over/restart, pause, tests & tooling

---

## Built With

- [Python](https://www.python.org/) 3.14
- [pygame-ce](https://pyga.me/) 2.5.8
- [numpy](https://numpy.org/)

---

## License

This project is open source and available under the [MIT License](LICENSE).
