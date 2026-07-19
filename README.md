# Lost Realm

A 2D action-platformer built with **Python** and **Pygame**. Fight through hand-crafted levels, battle enemies and a boss, and race the clock to set your best time.

## Features

- **Tight platforming core** — separated-axis AABB collision (move X, resolve X; move Y, resolve Y) for jitter-free movement on tiles
- **Combat** — melee attacks, a dash attack with i-frames, knockback, screen shake, and floating damage numbers
- **Enemies & Boss** — enemies with detection range and attack cooldowns, plus a boss fight (**Shadow Lord**) with its own health bar and attack patterns
- **Level system** — multiple levels loaded from JSON tilemaps, with a level select screen and level-complete flow
- **Speedrun timer** — per-level timer with best-time tracking saved to `best_times.json`
- **Full menu flow** — main menu, settings, pause menu, game over and win screens
- **Custom level editor** (`level_editor.py`) for building and editing tilemaps
- Sound effects and background music

## Controls

| Action          | Key(s)                    |
|-----------------|----------------------------|
| Move            | `A` / `D` or `←` / `→`     |
| Run             | Hold `Shift`               |
| Jump            | `Space` or `↑`             |
| Attack          | `J` or `X`                 |
| Dash            | `C`                        |
| Pause           | `Esc`                      |
| Toggle Fullscreen | `F11`                    |
| Retry (Game Over)| `R`                       |
| Main Menu (Game Over) | `M`                  |

## Requirements

- Python 3.13+
- [Pygame](https://www.pygame.org/) 2.6+

## Setup

```bash
pip install pygame
python main.py
```

## Project Structure

```
main.py            # Game loop, player, enemies, boss, combat, rendering
ui.py               # Menus, settings, HUD/menu rendering
level_manager.py    # Level loading and progression
level_data.py       # Tile/level data definitions
level_editor.py      # Standalone tool for building levels
timer.py            # Level timer and best-time persistence
assets/             # Sprites, tilesets, and sound effects
levels/             # JSON level data (chapter1, ...)
best_times.json     # Saved best completion times
```

## Level Editor

Run the level editor separately to create or modify levels:

```bash
python level_editor.py
```

## License

Game assets are sourced from third-party asset packs (see `assets/Objects/license.txt` for details). Code is © the project author.
