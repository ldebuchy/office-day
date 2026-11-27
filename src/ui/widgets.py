"""
Composants UI partagés par les scènes : boutons, fond de menu, panneaux.
"""

import logging
from typing import List, Optional, Callable, Sequence, Tuple

import pygame

from src.settings import HEIGHT, UI_HOVER, UI_PANEL, UI_TEXT, WIDTH
from src.core.assets import asset_manager
from src.core.utils import draw_text_centered

logger = logging.getLogger(__name__)


class Button:
    """Bouton rectangulaire semi-transparent, rouge au survol. Identifié par `id`, pas par son libellé."""

    def __init__(self, button_id: str, label: str, rect: pygame.Rect, border: bool = True):
        self.id = button_id
        self.label = label
        self.rect = rect
        self.border = border

    def contains(self, pos: Tuple[int, int]) -> bool:
        return self.rect.collidepoint(pos)

    def draw(self, surface: pygame.Surface, font: pygame.font.Font, alpha: int = 255) -> None:
        hovered = self.contains(pygame.mouse.get_pos())
        color = UI_HOVER if hovered else UI_PANEL
        background = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        background.fill((*color[:3], min(color[3], alpha)))
        surface.blit(background, self.rect.topleft)
        if self.border and alpha > 100:
            pygame.draw.rect(surface, UI_TEXT, self.rect, 3 if hovered else 2)
        draw_text_centered(surface, self.label, font, UI_TEXT, self.rect.center, alpha)


def button_column(items: Sequence[Tuple[str, str]], width: int, height: int, spacing: int,
                  center_y: int = HEIGHT // 2, border: bool = True) -> List[Button]:
    """Boutons (id, libellé) empilés verticalement et centrés à l'écran."""
    total = len(items) * height + (len(items) - 1) * spacing
    top = center_y - total // 2
    return [
        Button(button_id, label, pygame.Rect((WIDTH - width) // 2, top + i * (height + spacing), width, height), border)
        for i, (button_id, label) in enumerate(items)
    ]


def clicked_button(buttons: Sequence[Button], event: pygame.event.Event) -> Optional[str]:
    """Id du bouton cliqué (clic gauche), ou None."""
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        return next((b.id for b in buttons if b.contains(event.pos)), None)
    return None


def draw_menu_background(surface: pygame.Surface) -> None:
    """Fond pixel art des menus (image du manifest, chargée une seule fois par l'AssetManager)."""
    surface.blit(asset_manager.get_background("menu_background"), (0, 0))


def draw_panel(surface: pygame.Surface, rect: pygame.Rect, alpha: int = 255, border: bool = True) -> None:
    """Panneau noir semi-transparent, avec bordure blanche."""
    panel = pygame.Surface(rect.size, pygame.SRCALPHA)
    panel.fill((*UI_PANEL[:3], min(UI_PANEL[3], alpha)))
    surface.blit(panel, rect.topleft)
    if border and alpha > 50:
        pygame.draw.rect(surface, UI_TEXT, rect, 2)



class IconButton:
    """Bouton carré avec une icône (ex : ouvrir le panneau des tâches)."""

    def __init__(self, x: int, y: int, size: int, icon_key: str, callback: Optional[Callable[[], None]] = None):
        self.rect = pygame.Rect(x, y, size, size)
        self.icon_key = icon_key
        self.callback = callback
        self.enabled = True
        self.visible = True
        icon = asset_manager.get_image(icon_key)
        icon_size = size - 8
        self.icon_surface = pygame.transform.scale(icon, (icon_size, icon_size))

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Retourne True si le clic a été consommé."""
        if not (self.visible and self.enabled):
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            if self.callback:
                self.callback()
            return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        if not self.visible:
            return
        hovered = self.rect.collidepoint(pygame.mouse.get_pos())
        background = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        background.fill(UI_HOVER if hovered else UI_PANEL)
        surface.blit(background, self.rect.topleft)
        surface.blit(self.icon_surface, self.icon_surface.get_rect(center=self.rect.center))
        pygame.draw.rect(surface, UI_TEXT, self.rect, 2 if hovered else 1)


class Panel:
    """
    Panneau flottant avec fond semi-transparent.
    Utilisé pour le panneau des tâches et autres overlays.
    """

    def __init__(self, x: int, y: int, width: int, height: int, title: str = ""):
        self.rect = pygame.Rect(x, y, width, height)
        self.title = title
        self.visible = False

        # Style
        self.background_color = UI_PANEL
        self.border_color = UI_TEXT
        self.title_color = UI_TEXT
        self.border_width = 2

        # Contenu
        self.content_rect = pygame.Rect(
            x + 10, y + (30 if title else 10),
            width - 20, height - (40 if title else 20)
        )

        self.font = None
        self._load_font()

        logger.debug(f"Panel created: '{title}' at ({x}, {y}) size {width}x{height}")

    def _load_font(self) -> None:
        """Charge la police pour le titre."""
        try:
            self.font = asset_manager.get_font("ui_font")
        except Exception as e:
            logger.error(f"Failed to load panel font: {e}")
            self.font = pygame.font.SysFont(None, 18)

    def show(self) -> None:
        """Affiche le panneau."""
        self.visible = True
        logger.debug(f"Panel shown: '{self.title}'")

    def hide(self) -> None:
        """Cache le panneau."""
        self.visible = False
        logger.debug(f"Panel hidden: '{self.title}'")

    def toggle(self) -> None:
        """Alterne la visibilité du panneau."""
        if self.visible:
            self.hide()
        else:
            self.show()

    def is_visible(self) -> bool:
        """Retourne True si le panneau est visible."""
        return self.visible

    def contains_point(self, point: Tuple[int, int]) -> bool:
        """Vérifie si un point est dans le panneau."""
        return self.rect.collidepoint(point) if self.visible else False

    def handle_event(self, event: pygame.event.Event) -> bool:
        """
        Gère les événements pour ce panneau.

        Args:
            event: Événement pygame

        Returns:
            True si l'événement a été consommé (bloque les interactions en dessous)
        """
        if not self.visible:
            return False

        # Bloquer les clics qui tombent sur le panneau
        if event.type in [pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP]:
            mouse_pos = pygame.mouse.get_pos()
            if self.contains_point(mouse_pos):
                return True

        return False

    def draw(self, surface: pygame.Surface) -> None:
        """
        Dessine le panneau de base.

        Args:
            surface: Surface sur laquelle dessiner
        """
        if not self.visible:
            return

        # Fond semi-transparent
        panel_surface = pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
        panel_surface.fill(self.background_color)
        surface.blit(panel_surface, self.rect.topleft)

        # Bordure
        pygame.draw.rect(surface, self.border_color, self.rect, self.border_width)

        # Titre
        if self.title and self.font:
            title_surface = self.font.render(self.title, True, self.title_color)
            title_x = self.rect.x + (self.rect.width - title_surface.get_width()) // 2
            title_y = self.rect.y + 5
            surface.blit(title_surface, (title_x, title_y))

    def get_content_rect(self) -> pygame.Rect:
        """Retourne le rectangle de contenu (intérieur du panneau)."""
        return self.content_rect.copy()

