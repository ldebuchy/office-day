"""
Classe principale de l'application Office Day.
Initialise pygame et les systèmes partagés, puis délègue tout à la scène courante.
"""

import logging
from typing import Optional

import pygame

from src.core import user_settings
from src.core.assets import asset_manager
from src.core.audio_manager import AudioManager
from src.core.i18n import set_language
from src.core.scene_manager import SceneManager
from src.core.timeline import TimelineController
from src.core.timer import GameClock
from src.settings import (
    DEV_MODE, END_TIME, FPS, GAME_SECONDS_PER_REAL_SECOND, GAME_TITLE, START_TIME, WINDOW_SIZE,
)

logger = logging.getLogger(__name__)


class Game:
    """
    Boucle principale du jeu.

    Les systèmes partagés (horloge, timeline, audio) sont exposés aux scènes
    via scene_manager.context. C'est la scène de gameplay qui fait avancer l'horloge,
    donc le temps s'arrête de lui-même dans le menu et dans la pause.
    """

    def __init__(self):
        self.running = False
        self.clock = pygame.time.Clock()
        self.screen: Optional[pygame.Surface] = None
        self.scene_manager = SceneManager(on_quit=self.quit)
        self.game_clock = GameClock(START_TIME, END_TIME, GAME_SECONDS_PER_REAL_SECOND)
        self.timeline = TimelineController()

    def initialize(self) -> bool:
        """Initialise pygame, les assets et les scènes. Retourne False en cas d'échec."""
        try:
            pygame.init()
            self.screen = pygame.display.set_mode(WINDOW_SIZE)
            pygame.display.set_caption(GAME_TITLE)

            set_language(user_settings.load().get("language", "fr"))
            if not asset_manager.load_manifest():
                logger.warning("Could not load asset manifest, using placeholders")
            self.timeline.load()

            self.scene_manager.context.update({
                "game_clock": self.game_clock,
                "timeline": self.timeline,
                "audio_manager": AudioManager(asset_manager),
            })
            self._register_scenes()

            if not self.scene_manager.switch_scene("menu"):
                logger.error("Could not start with menu scene")
                return False

            logger.info("Game initialized successfully")
            return True
        except Exception:
            logger.exception("Failed to initialize game")
            return False

    def _register_scenes(self) -> None:
        # Import tardif : les scènes importent pygame.font, qui exige pygame.init()
        from src.scenes.credits import CreditsScene
        from src.scenes.gameplay import GameplayScene
        from src.scenes.menu import MenuScene
        from src.scenes.pause import PauseScene
        from src.scenes.summary import SummaryScene

        self.scene_manager.register_scene("menu", MenuScene)
        self.scene_manager.register_scene("gameplay", GameplayScene)
        self.scene_manager.register_scene("pause", PauseScene)
        self.scene_manager.register_scene("summary", SummaryScene)
        self.scene_manager.register_scene("credits", CreditsScene)

    def run(self) -> None:
        """Lance la boucle principale du jeu."""
        if not self.initialize():
            logger.error("Failed to initialize, exiting")
            return

        self.running = True
        try:
            while self.running:
                dt = self.clock.tick(FPS) / 1000.0
                self._handle_events()
                self.scene_manager.update(dt)
                if self.screen:
                    self.screen.fill((0, 0, 0))
                    self.scene_manager.draw(self.screen)
                    pygame.display.flip()
        except Exception:
            logger.exception("Error in main loop")
        finally:
            self._cleanup()

    def _handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.quit()
                return
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F5 and DEV_MODE:
                asset_manager.reload_manifest()
                logger.info("Assets reloaded")
                continue
            self.scene_manager.handle_event(event)

    def _cleanup(self) -> None:
        pygame.mixer.stop()
        pygame.quit()
        logger.info("Cleanup complete")

    def quit(self) -> None:
        """Déclenche la fermeture du jeu à la fin de la frame courante."""
        self.running = False
        logger.info("Game quit requested")
