"""
Entités mobiles : le joueur et les PNJ.

`bubble_anchor` est la position écran (x, y) du haut de la tête, mise à jour par le
rendu à chaque frame ; les bulles de dialogue s'y accrochent.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

from src.core.utils import clamp
from src.settings import PLAYER_WIDTH, WALK_SPEED_MPS, WIDTH, WORLD_PX_PER_METER

Anchor = Optional[Tuple[int, int]]


class Player:
    def __init__(self, x: float, floor: int):
        self.x = x
        self.current_floor = floor
        self.in_elevator = False
        self.speed = WALK_SPEED_MPS * WORLD_PX_PER_METER  # pixels par seconde
        self.bubble_anchor: Anchor = None

    def update(self, dt: float, direction_x: float) -> None:
        """Déplacement horizontal (direction_x entre -1 et 1). Immobile dans l'ascenseur."""
        if self.in_elevator:
            return
        margin = PLAYER_WIDTH // 4
        self.x = clamp(self.x + direction_x * self.speed * dt, margin, WIDTH - margin)

    def get_position(self) -> Tuple[float, float]:
        return (self.x, 0.0)


@dataclass
class NPC:
    id: str
    name: str
    x: float
    current_floor: int
    sprite_key: str = "npc_generic"
    props: Dict[str, Any] = field(default_factory=dict)  # props de floors.json (dialogues, quêtes)
    bubble_anchor: Anchor = None

    @property
    def is_static(self) -> bool:
        """Les PNJ « static » restent à leur poste (ex : le boss à son bureau)."""
        return bool(self.props.get("static"))
