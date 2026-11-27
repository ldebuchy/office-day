"""
Charge une partie neuve depuis les fichiers de données : bâtiment, tâches, joueur et PNJ.
"""

import logging
from dataclasses import dataclass
from typing import Dict, Optional

from src.core.utils import load_json_safe
from src.settings import DATA_PATH
from src.world.building import Building
from src.world.entities import NPC, Player
from src.world.geometry import ELEVATOR_X
from src.world.tasks import TaskManager

logger = logging.getLogger(__name__)


@dataclass
class World:
    building: Building
    task_manager: TaskManager
    player: Player
    npcs: Dict[str, NPC]


def _create_npcs(building: Building) -> Dict[str, NPC]:
    npcs = {}
    for floor in building.floors.values():
        for obj in floor.objects:
            if obj.get("kind") != "npc":
                continue
            props = obj.get("props", {})
            npcs[obj["id"]] = NPC(
                id=obj["id"],
                name=props.get("name", "PNJ"),
                x=float(obj.get("x", 200)),
                current_floor=floor.number,
                sprite_key=props.get("sprite_key", "npc_generic"),
                props=props,
            )
    return npcs


def load_world() -> Optional[World]:
    """Retourne un monde neuf, ou None si les données sont illisibles."""
    floors_data = load_json_safe(DATA_PATH / "floors.json")
    if not floors_data or not floors_data.get("floors"):
        logger.error("Could not load floors.json")
        return None

    building = Building.from_data(floors_data)
    task_manager = TaskManager()
    if not task_manager.load_from_json(DATA_PATH / "tasks.json"):
        return None

    # Le joueur commence dans le bureau du boss, juste à droite de l'ascenseur
    player = Player(x=ELEVATOR_X + 74, floor=building.top_floor)
    return World(building, task_manager, player, _create_npcs(building))
