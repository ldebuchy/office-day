"""
Écran des crédits, empilé par-dessus le menu (Échap ou « Retour » pour revenir).
Le texte vient de la clé "credits" de strings_<langue>.json : une liste de [texte, style].
"""

import pygame

from src.core.assets import asset_manager
from src.core.i18n import lines, t
from src.core.scene_manager import Scene
from src.core.utils import draw_text_centered
from src.settings import HEIGHT, UI_TEXT, WIDTH
from src.ui.widgets import Button, clicked_button, draw_menu_background, draw_panel

PANEL = pygame.Rect(120, 40, WIDTH - 240, HEIGHT - 180)
# style -> (police, espace après la ligne)
STYLES = {"title": ("title_font", 35), "h2": ("heading_font", 28), "body": ("ui_font", 26)}
SPACER = 4


class CreditsScene(Scene):
    def __init__(self, scene_manager):
        super().__init__(scene_manager)
        self.back_button = None

    def enter(self, **kwargs):
        super().enter(**kwargs)
        self.back_button = Button("back", t("ui.credits.back"),
                                  pygame.Rect((WIDTH - 220) // 2, HEIGHT - 104, 220, 64), border=False)

    def handle_event(self, event):
        back_clicked = clicked_button([self.back_button], event) == "back"
        if back_clicked or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
            self.scene_manager.pop_scene()

    def update(self, dt):
        pass

    def draw(self, screen):
        draw_menu_background(screen)
        draw_panel(screen, PANEL, border=False)

        y = PANEL.y + 40
        for text, style in lines("credits") or []:
            if style not in STYLES:
                y += SPACER
                continue
            font_key, gap = STYLES[style]
            draw_text_centered(screen, text, asset_manager.get_font(font_key), UI_TEXT, (WIDTH // 2, y))
            y += gap

        self.back_button.draw(screen, asset_manager.get_font("heading_font"))
