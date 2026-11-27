"""
Utilitaires généraux pour Office Day.
Fonctions helper communes utilisées dans tout le projet.
"""

import logging
from typing import Tuple, Optional, Any, Dict
import pygame
from pathlib import Path
import re


logger = logging.getLogger(__name__)


def clamp(value: float, min_value: float, max_value: float) -> float:
    """
    Limite une valeur entre min et max.
    
    Args:
        value: Valeur à limiter
        min_value: Valeur minimum
        max_value: Valeur maximum
        
    Returns:
        Valeur limitée
    """
    return max(min_value, min(value, max_value))



def load_json_safe(file_path: Path) -> Optional[Dict[str, Any]]:
    """
    Charge un fichier JSON avec gestion d'erreurs.
    
    Args:
        file_path: Chemin vers le fichier JSON
        
    Returns:
        Dictionnaire parsé ou None en cas d'erreur
    """
    try:
        import json
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, PermissionError) as e:
        logger.error(f"Error loading JSON {file_path}: {e}")
        return None


def parse_hhmm(time_str: str) -> Optional[tuple[int, int]]:
    """
    Parse une chaîne HH:MM en tuple (hour, minute).
    Retourne None si invalide.
    """
    try:
        if not isinstance(time_str, str):
            return None
        if not re.match(r"^\d{2}:\d{2}$", time_str):
            return None
        hour, minute = map(int, time_str.split(":"))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return (hour, minute)
        return None
    except Exception:
        return None



def draw_text_centered(surface: pygame.Surface, text: str, font: pygame.font.Font,
                       color: Tuple[int, int, int], center_pos: Tuple[int, int], alpha: int = 255) -> None:
    """Dessine du texte centré sur center_pos, avec une opacité optionnelle (0-255)."""
    text_surface = font.render(text, True, color[:3])
    if alpha < 255:
        text_surface.set_alpha(alpha)
    surface.blit(text_surface, text_surface.get_rect(center=center_pos))


