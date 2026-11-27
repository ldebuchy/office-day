"""
Menu pause, empilé par-dessus la partie (Échap).
"""

import pygame

from src.core.assets import asset_manager
from src.core.i18n import t
from src.core.scene_manager import Scene
from src.core.utils import draw_text_centered
from src.settings import HEIGHT, UI_TEXT, WIDTH
from src.ui.widgets import button_column, clicked_button, draw_menu_background, draw_panel

PANEL = pygame.Rect((WIDTH - 400) // 2, (HEIGHT - 300) // 2, 400, 300)
HINT_COLOR = (150, 150, 150)


class PauseScene(Scene):
    def __init__(self, scene_manager):
        super().__init__(scene_manager)
        self.buttons = []

    def enter(self, **kwargs):
        super().enter(**kwargs)
        self.buttons = button_column(
            [("resume", t("ui.pause.resume")), ("menu", t("ui.pause.menu")), ("quit", t("ui.pause.quit"))],
            width=200, height=50, spacing=10, center_y=HEIGHT // 2 + 25,
        )

    def handle_event(self, event):
        action = clicked_button(self.buttons, event)
        if event.type == pygame.KEYDOWN:
            action = {pygame.K_ESCAPE: "resume", pygame.K_p: "resume", pygame.K_RETURN: "resume",
                      pygame.K_m: "menu", pygame.K_q: "quit"}.get(event.key)

        if action == "resume":
            self.scene_manager.pop_scene()
        elif action == "menu":
            self.scene_manager.switch_scene("menu")  # quitte aussi la partie empilée dessous
        elif action == "quit":
            self.scene_manager.quit_game()

    def update(self, dt):
        pass

    def draw(self, screen):
        draw_menu_background(screen)
        veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 128))
        screen.blit(veil, (0, 0))
        draw_panel(screen, PANEL)
        # Bordure plus épaisse que les autres panneaux
        pygame.draw.rect(screen, UI_TEXT, PANEL, 3)

        draw_text_centered(screen, t("ui.pause.title"), asset_manager.get_font("title_font"), UI_TEXT,
                           (WIDTH // 2, PANEL.y + 40))
        font = asset_manager.get_font("ui_font")
        for button in self.buttons:
            button.draw(screen, font)
        for i, hint in enumerate((t("ui.pause.hint_resume"), t("ui.pause.hint_menu_quit"))):
            draw_text_centered(screen, hint, font, HINT_COLOR, (WIDTH // 2, PANEL.bottom + 20 + i * 25))
