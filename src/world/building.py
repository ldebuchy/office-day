"""
Le bâtiment : ses étages et les objets posés dessus (src/data/floors.json).

Un objet d'étage est un dict {"id", "kind", "x", "props"}. Les objets de kind "npc"
servent à créer les PNJ ; les autres sont des objets avec lesquels le joueur interagit.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class Floor:
    number: int
    objects: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def items(self) -> List[Dict[str, Any]]:
        """Objets présents à l'étage (tout sauf les PNJ et ce que le joueur a ramassé)."""
        return [obj for obj in self.objects
                if obj.get("kind") != "npc" and not obj.get("props", {}).get("picked_up")]


class Building:
    def __init__(self, floors: Dict[int, Floor]):
        self.floors = floors

    @classmethod
    def from_data(cls, data: Dict[str, Any]) -> "Building":
        floors = {}
        for number_str, floor_data in data.get("floors", {}).items():
            number = int(number_str)
            floors[number] = Floor(
                number=number,
                objects=[obj for obj in floor_data.get("objects", []) if isinstance(obj, dict)],
            )
        logger.info(f"Building loaded: {len(floors)} floors")
        return cls(floors)

    def get_floor(self, number: int) -> Optional[Floor]:
        return self.floors.get(number)

    def has_floor(self, number: int) -> bool:
        return number in self.floors

    def get_all_floors(self) -> List[int]:
        """Numéros d'étage triés du plus bas au plus haut."""
        return sorted(self.floors)

    @property
    def bottom_floor(self) -> int:
        return min(self.floors)

    @property
    def top_floor(self) -> int:
        return max(self.floors)
