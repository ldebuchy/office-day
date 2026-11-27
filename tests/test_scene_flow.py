"""
Tests du cycle de vie des scènes : pause/reprise, nouvelle partie, quitter.
Pygame tourne avec les pilotes SDL "dummy" (pas de fenêtre ni de son).
"""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402
import pytest  # noqa: E402

from src.core.assets import asset_manager  # noqa: E402
from src.core.audio_manager import AudioManager  # noqa: E402
from src.core.scene_manager import Scene, SceneManager  # noqa: E402
from src.core.timeline import TimelineController  # noqa: E402
from src.core.timer import GameClock  # noqa: E402
from src.settings import END_TIME, START_TIME  # noqa: E402


class RecordingScene(Scene):
    def __init__(self, scene_manager):
        super().__init__(scene_manager)
        self.calls = []

    def handle_event(self, event):
        pass

    def update(self, dt):
        pass

    def draw(self, screen):
        pass

    def enter(self, **kwargs):
        super().enter(**kwargs)
        self.calls.append("enter")

    def exit(self):
        super().exit()
        self.calls.append("exit")

    def pause(self):
        self.calls.append("pause")

    def resume(self):
        self.calls.append("resume")


def test_push_and_pop_pause_and_resume_instead_of_reentering():
    manager = SceneManager()
    manager.register_scene("game", RecordingScene)
    manager.register_scene("overlay", RecordingScene)
    game, overlay = manager.scenes["game"], manager.scenes["overlay"]

    manager.switch_scene("game")
    manager.push_scene("overlay")
    manager.pop_scene()

    assert game.calls == ["enter", "pause", "resume"]
    assert overlay.calls == ["enter", "exit"]


def test_switch_scene_exits_stacked_scenes():
    manager = SceneManager()
    for name in ("game", "overlay", "menu"):
        manager.register_scene(name, RecordingScene)

    manager.switch_scene("game")
    manager.push_scene("overlay")
    manager.switch_scene("menu")

    assert manager.scenes["game"].calls[-1] == "exit"
    assert manager.scene_stack == []


def test_quit_game_calls_callback():
    calls = []
    SceneManager(on_quit=lambda: calls.append("quit")).quit_game()
    assert calls == ["quit"]


@pytest.fixture
def game_scenes():
    pygame.init()
    pygame.display.set_mode((1200, 600))
    asset_manager.load_manifest()

    quit_calls = []
    manager = SceneManager(on_quit=lambda: quit_calls.append(True))
    timeline = TimelineController()
    timeline.load()
    manager.context.update({
        "game_clock": GameClock(START_TIME, END_TIME, 3.6),
        "timeline": timeline,
        "audio_manager": AudioManager(asset_manager),
    })

    from src.scenes.gameplay import GameplayScene
    from src.scenes.menu import MenuScene
    from src.scenes.pause import PauseScene

    manager.register_scene("menu", MenuScene)
    manager.register_scene("gameplay", GameplayScene)
    manager.register_scene("pause", PauseScene)
    manager.quit_calls = quit_calls
    yield manager
    pygame.quit()


def _press(manager, key):
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))


def test_pause_then_resume_keeps_the_game(game_scenes):
    game_scenes.switch_scene("gameplay")
    gameplay = game_scenes.scenes["gameplay"]
    player = gameplay.player
    player.x = 640.0
    gameplay.task_manager.complete_task("M1")

    _press(game_scenes, pygame.K_ESCAPE)
    assert game_scenes.get_current_scene_name() == "pause"
    _press(game_scenes, pygame.K_ESCAPE)
    assert game_scenes.get_current_scene_name() == "gameplay"

    assert gameplay.player is player
    assert player.x == 640.0
    assert gameplay.task_manager.is_task_completed("M1")


def test_clock_is_frozen_during_pause(game_scenes):
    game_scenes.switch_scene("gameplay")
    clock = game_scenes.context["game_clock"]
    _press(game_scenes, pygame.K_ESCAPE)
    before = clock.get_time()
    game_scenes.update(10.0)
    assert clock.get_time() == before


def test_new_game_restarts_the_clock(game_scenes):
    clock = game_scenes.context["game_clock"]
    game_scenes.switch_scene("gameplay")
    clock.current_time = clock.end_time
    clock.stop()

    game_scenes.switch_scene("menu")
    game_scenes.switch_scene("gameplay")

    assert clock.get_time_str() == START_TIME
    assert clock.is_running
    assert not clock.is_deadline()


def test_menu_quit_button_quits(game_scenes):
    game_scenes.switch_scene("menu")
    game_scenes.scenes["menu"].activate("quit")
    assert game_scenes.quit_calls == [True]


def test_interaction_targets_the_closest_thing(game_scenes):
    """Un PNJ à portée ne doit pas masquer un objet plus proche (Creed qui passe devant l'imprimante)."""
    game_scenes.switch_scene("gameplay")
    gameplay = game_scenes.scenes["gameplay"]
    player = gameplay.player
    player.current_floor = 23
    printer = next(obj for obj in gameplay.building.get_floor(23).items if obj["id"] == "printer_97")
    creed = gameplay.npcs["creed_bratton"]

    player.x = printer["x"]
    creed.x = printer["x"] + 30
    assert gameplay._nearby_target() == (None, printer)

    player.x = printer["x"] + 20
    assert gameplay._nearby_target() == (creed, None)
