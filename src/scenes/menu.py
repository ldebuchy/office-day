"""
Menu principal : Jouer, Langue, Crédits, Quitter.
"""

import logging

import pygame

from src.core import user_settings
from src.core.assets import asset_manager
from src.core.i18n import get_language, next_language, set_language, t
from src.core.scene_manager import Scene
from src.ui.widgets import button_column, clicked_button, draw_menu_background

logger = logging.getLogger(__name__)

BUTTON_IDS = ("play", "language", "credits", "quit")
ZOOM_DURATION = 0.9   # secondes de zoom sur le fond avant de lancer la partie
ZOOM_END_SCALE = 2.5


class MenuScene(Scene):
    def __init__(self, scene_manager):
        super().__init__(scene_manager)
        self.buttons = []
        self._zoom_elapsed = None  # None tant que la partie n'est pas lancée

    def enter(self, **kwargs):
        super().enter(**kwargs)
        self._zoom_elapsed = None
        self._build_buttons()

    def resume(self):
        # Retour du générique
        self._build_buttons()

    def _build_buttons(self) -> None:
        labels = {button_id: t(f"ui.menu.{button_id}") for button_id in BUTTON_IDS}
        labels["language"] = t("ui.menu.language", name=t("ui.language_name"))
        self.buttons = button_column([(b, labels[b]) for b in BUTTON_IDS],
                                     width=300, height=80, spacing=20, border=False)

    def handle_event(self, event):
        if self._zoom_elapsed is not None:
            return
        button_id = clicked_button(self.buttons, event)
        if button_id:
            self.activate(button_id)
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self.activate("play")
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.activate("quit")

    def activate(self, button_id: str) -> None:
        if button_id == "play":
            self._zoom_elapsed = 0.0
        elif button_id == "language":
            set_language(next_language())
            user_settings.save({**user_settings.load(), "language": get_language()})
            self._build_buttons()
        elif button_id == "credits":
            self.scene_manager.push_scene("credits")
        elif button_id == "quit":
            self.scene_manager.quit_game()

    def update(self, dt):
        if self._zoom_elapsed is None:
            return
        self._zoom_elapsed += dt
        if self._zoom_elapsed >= ZOOM_DURATION:
            self.switch_to("gameplay")

    def draw(self, screen):
        if self._zoom_elapsed is not None:
            self._draw_zoom(screen)
            return
        draw_menu_background(screen)
        font = asset_manager.get_font("title_font")
        for button in self.buttons:
            button.draw(screen, font)

    def _draw_zoom(self, screen) -> None:
        progress = min(1.0, self._zoom_elapsed / ZOOM_DURATION)
        scale = 1.0 + (ZOOM_END_SCALE - 1.0) * progress
        width, height = screen.get_size()
        background = asset_manager.get_background("menu_background")
        zoomed = pygame.transform.smoothscale(background, (int(width * scale), int(height * scale)))
        screen.blit(zoomed, zoomed.get_rect(center=(width // 2, height // 2)))
