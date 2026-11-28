# Office Day

A narrative pixel-art game made in Python and Pygame by a team of four students.

![Gameplay: three office floors with colleagues, the reception desk and the open elevator](docs/screenshots/gameplay.png)

## About the game

You play an office employee starting an ordinary workday. The clock starts at 09:00. You take the elevator between floors, talk to colleagues, help them with small everyday tasks and complete the boss's requests, trying to get as much done as possible before the morning is over.

At 09:18 a chime announces the end of the morning, and a summary lists what you accomplished and the trophies you earned.

The game is short (about 5 minutes of real time for 18 in-game minutes), so players can replay it to try different choices.

## Features

- **Five office floors (20 to 24).** Human Resources, Marketing, IT, Finance and Management, connected by an elevator. Each floor has its own colleagues and objects to interact with.
- **18 tasks.** 7 main tasks form a chain of requests from the boss. 11 side tasks include watering a plant, picking up scattered papers, returning a lost badge to security and bringing coffee to a colleague.
- **Quests driven by data.** Colleagues offer quests, some tasks need an item you pick up elsewhere first (water for the plants, printed documents for the boss), and characters change what they say as the story moves forward.
- **A living office.** Colleagues walk around, chat with each other in speech bubbles, and a timeline triggers scripted remarks during the morning. The music changes for the last in-game minute.
- **15 trophies and an end-of-day summary**, for example *Explorer*, *Elevator Master* and *Last Minute*.
- **French and English.** The language can be changed from the main menu and is remembered between sessions.

## Technical highlights

The game runs on a small engine written on top of Pygame:

| Area | Implementation |
|---|---|
| Architecture | Scene stack (menu, gameplay, pause, summary, credits) with pause/resume hooks, and a publish/subscribe **event bus** between the clock, the timeline and the scenes |
| Data-driven content | Floors, characters, tasks, quest flags, trophies, the event timeline and **all text** are JSON files, so content changes need no code |
| Translations | Every string goes through `t("key")`, with a French fallback; tests check that both languages have the same keys and that the pixel font can draw every character |
| Asset pipeline | An asset manifest with **placeholder fallbacks**, so a missing sprite never crashes the game |
| Rendering | Cached scaled sprites and labels, a smooth vertical camera, bubbles anchored to characters |
| Quality | pytest suite (data integrity, quests, trophies, scene flow) and **ruff** linting |

## Controls

| Action | Keys |
|---|---|
| Move | `←` `→` or `A` `D` |
| Talk / interact | `E` |
| Enter or leave the elevator | `C` (next to the elevator) |
| Change floor | `↑` `↓` (inside the elevator) |
| Tasks panel | `T` or the icon at the top right |
| Pause | `Esc` |

## Getting started

Requires **Python 3.12** (Pygame 2.6.1 supports Python up to 3.13).

```bash
git clone https://github.com/ldebuchy/office-day.git
cd office-day
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
python main.py
```

Run the tests and the linter:

```bash
pip install -r requirements-dev.txt
python -m pytest
python -m ruff check src tests tools
```

## Project structure

```
main.py          Entry point
src/
  core/          Engine: game loop, scenes, event bus, assets, audio, camera, clock, translations
  scenes/        Menu, gameplay (with its renderer and interaction logic), pause, summary, credits
  world/         Building, player and NPCs, NPC movement, tasks, trophies
  ui/            HUD, notifications, speech bubbles, widgets
  data/          JSON content: floors, tasks, trophies, timeline, French and English text
assets/          Sprites, backgrounds, music, sound effects, font
tools/           Asset checker, menu background generator, pixel-art upscaler
tests/           pytest suite
docs/            Content guide (how to add floors, characters, tasks and text)
```

## Credits

- Created by a team of four students at ESIEE during a 72-hour game jam (2025).
- Music: *Lobby Time* by Kevin MacLeod, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Font: *Pixellari* by Zacchary Dempsey-Plante.
- AI tools were used during development.
