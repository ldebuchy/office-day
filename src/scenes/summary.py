"""
Écran de fin : bilan de la matinée et trophées obtenus.
"""

import logging

import pygame

from src.core.assets import asset_manager
from src.core.i18n import t
from src.core.scene_manager import Scene
from src.core.utils import draw_text_centered, load_json_safe
from src.settings import DATA_PATH, END_TIME, HEIGHT, UI_TEXT, WIDTH
from src.ui.widgets import Button, clicked_button, draw_panel
from src.world.trophies import earned_trophies

logger = logging.getLogger(__name__)

FADE_DURATION = 2.0
PANEL = pygame.Rect(50, 50, WIDTH - 100, HEIGHT - 100)
MAX_TROPHIES_SHOWN = 5


class SummaryScene(Scene):
    def __init__(self, scene_manager):
        super().__init__(scene_manager)
        self.stats = {}
        self.earned_trophies = []
        self.elapsed = 0.0
        self.continue_button = None

    def enter(self, **kwargs):
        super().enter(**kwargs)
        self.stats = kwargs.get("stats", {})
        self.elapsed = 0.0
        trophies = (load_json_safe(DATA_PATH / "trophies.json") or {}).get("trophies", [])
        self.earned_trophies = earned_trophies(trophies, self.stats)
        logger.info(f"Earned {len(self.earned_trophies)} trophies")
        self.continue_button = Button("continue", t("ui.summary.continue"),
                                      pygame.Rect(WIDTH // 2 - 100, HEIGHT - 80, 200, 50))

    def handle_event(self, event):
        clicked = clicked_button([self.continue_button], event) == "continue"
        pressed = event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE)
        if clicked or pressed:
            self.switch_to("menu")

    def update(self, dt):
        self.elapsed += dt

    def draw(self, screen):
        screen.fill((20, 20, 30))
        alpha = min(255, int(self.elapsed / FADE_DURATION * 255))
        draw_panel(screen, PANEL, alpha)

        title_font = asset_manager.get_font("title_font")
        subtitle_font = asset_manager.get_font("ui_font")
        body_font = asset_manager.get_font("body_font")
        y = PANEL.y + 30

        if alpha > 100:
            draw_text_centered(screen, t("ui.summary.title"), title_font, UI_TEXT, (WIDTH // 2, y), alpha)
            y += 60
        if alpha > 150:
            for line in (t("ui.summary.intro_1", time=END_TIME), t("ui.summary.intro_2"), "", t("ui.summary.thanks")):
                if line:
                    draw_text_centered(screen, line, body_font, UI_TEXT, (WIDTH // 2, y), alpha)
                y += 25
            y += 20
        if alpha <= 200:
            return

        # Deux colonnes centrées : statistiques à gauche, trophées à droite
        columns_width = int(PANEL.width * 0.6)
        column_width = (columns_width - 32) // 2
        left = PANEL.x + (PANEL.width - columns_width) // 2 + column_width // 2
        right = left + column_width + 32

        tasks = self.stats.get("tasks", {})
        stats_lines = [
            t("ui.summary.stat_completed", value=tasks.get("completed_tasks", 0)),
            t("ui.summary.stat_points", value=tasks.get("total_points", 0)),
            t("ui.summary.stat_main", value=tasks.get("main_tasks_completed", 0)),
            t("ui.summary.stat_side", value=tasks.get("side_tasks_completed", 0)),
            t("ui.summary.stat_progress", value=int(tasks.get("completion_percentage", 0) * 100)),
        ]
        self._draw_column(screen, left, y, t("ui.summary.stats_title"), stats_lines, 22, subtitle_font, body_font)

        trophy_lines = [t(f"trophies.{trophy['id']}.name") for trophy in self.earned_trophies[:MAX_TROPHIES_SHOWN]]
        self._draw_column(screen, right, y, t("ui.summary.trophies_title", count=len(self.earned_trophies)),
                          trophy_lines or [t("ui.summary.no_trophy")], 25, subtitle_font, body_font)

        self.continue_button.draw(screen, subtitle_font, alpha)

    @staticmethod
    def _draw_column(screen, center_x, y, title, column_lines, line_height, title_font, body_font) -> None:
        draw_text_centered(screen, title, title_font, UI_TEXT, (center_x, y))
        y += 35
        for line in column_lines:
            draw_text_centered(screen, line, body_font, UI_TEXT, (center_x, y))
            y += line_height
