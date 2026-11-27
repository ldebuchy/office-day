"""
Géométrie de la vue en coupe du bâtiment (en pixels écran).

Chaque étage occupe un tiers de la hauteur de la fenêtre ; l'étage le plus haut
est en haut du monde (y = 0). La caméra fait défiler le monde verticalement.
"""

from src.core.utils import clamp
from src.settings import HEIGHT

FLOOR_HEIGHT = HEIGHT // 3

ELEVATOR_X = 90          # centre horizontal de la cabine d'ascenseur
ELEVATOR_REACH = 32      # distance max pour entrer dans l'ascenseur
INTERACT_REACH = 50      # distance max pour parler à un PNJ ou utiliser un objet

# Zone du décor où l'on pose objets et personnages : du mur de l'ascenseur jusqu'avant l'extincteur
OFFICE_MIN_X = 200
OFFICE_MAX_X = 1140


def floor_world_y(floor: int, top_floor: int) -> int:
    """Ordonnée (monde) du haut de l'étage."""
    return (top_floor - floor) * FLOOR_HEIGHT


def camera_max_y(bottom_floor: int, top_floor: int) -> int:
    """Position de caméra la plus basse : l'étage du bas collé au bas de l'écran."""
    return max(0, floor_world_y(bottom_floor, top_floor) - (HEIGHT - FLOOR_HEIGHT))


def camera_target_for_floor(floor: int, bottom_floor: int, top_floor: int) -> float:
    """Position de caméra qui centre l'étage, sans montrer de vide au-dessus ou en dessous."""
    centered = floor_world_y(floor, top_floor) - (HEIGHT - FLOOR_HEIGHT) // 2
    return clamp(centered, 0, camera_max_y(bottom_floor, top_floor))


def is_near_elevator(x: float) -> bool:
    return abs(x - ELEVATOR_X) < ELEVATOR_REACH
