"""
Déplacement des PNJ : ils marchent vers un point au hasard de leur étage, s'arrêtent,
puis repartent, en évitant de se coller aux autres PNJ du même étage.
"""

import logging
import random
from collections import defaultdict
from typing import Dict, List

from src.core.utils import clamp
from src.world.entities import NPC
from src.world.geometry import OFFICE_MAX_X, OFFICE_MIN_X

logger = logging.getLogger(__name__)

MIN_GAP_TARGET = 80     # écart minimal entre la cible choisie et un autre PNJ
MIN_GAP_WALKING = 60    # en marchant, on s'arrête si on s'approche à moins de ça
WALK_MARGIN = 25        # demi-largeur d'un personnage : il reste entier dans la zone de bureau


class NPCMovement:
    def __init__(self, npc: NPC, speed: float):
        self.npc = npc
        self.speed = speed
        self.target_x = npc.x
        self.moving = False
        self.idle_timer = 0.0
        self.idle_duration = random.uniform(2.0, 8.0)
        self.min_x = OFFICE_MIN_X + WALK_MARGIN   # ne pas se poster devant l'ascenseur
        self.max_x = OFFICE_MAX_X - WALK_MARGIN

    def update(self, dt: float, neighbours: List[NPC]) -> None:
        if self.moving:
            self._walk(dt, neighbours)
            return
        self.idle_timer += dt
        if self.idle_timer >= self.idle_duration:
            self._choose_target(neighbours)
            self.moving = True
            self.idle_timer = 0.0

    def _choose_target(self, neighbours: List[NPC]) -> None:
        for _ in range(10):
            target = random.uniform(self.min_x, self.max_x)
            if all(other is self.npc or abs(target - other.x) >= MIN_GAP_TARGET for other in neighbours):
                self.target_x = target
                self.idle_duration = random.uniform(3.0, 10.0)
                return
        # Pas de place libre : rester sur place un moment
        self.target_x = self.npc.x
        self.idle_duration = random.uniform(1.0, 3.0)

    def _walk(self, dt: float, neighbours: List[NPC]) -> None:
        if abs(self.target_x - self.npc.x) < 5:
            self.npc.x = self.target_x
            self.moving = False
            return

        direction = 1 if self.target_x > self.npc.x else -1
        new_x = self.npc.x + direction * self.speed * dt
        if any(other is not self.npc and abs(new_x - other.x) < MIN_GAP_WALKING for other in neighbours):
            self.moving = False
            self.idle_duration = random.uniform(1.0, 3.0)
            return
        self.npc.x = clamp(new_x, self.min_x, self.max_x)


class NPCMovementManager:
    def __init__(self):
        self.movements: Dict[str, NPCMovement] = {}
        self.static_npcs: List[NPC] = []

    def setup(self, npcs: Dict[str, NPC]) -> None:
        """Fait marcher tous les PNJ qui ne sont pas « static » ; les autres restent des obstacles."""
        self.movements = {
            npc.id: NPCMovement(npc, speed=random.uniform(15.0, 35.0))
            for npc in npcs.values() if not npc.is_static
        }
        self.static_npcs = [npc for npc in npcs.values() if npc.is_static]

    def moving_npcs_on(self, floor: int) -> List[NPC]:
        return [m.npc for m in self.movements.values() if m.npc.current_floor == floor]

    def update(self, dt: float) -> None:
        by_floor: Dict[int, List[NPCMovement]] = defaultdict(list)
        for movement in self.movements.values():
            by_floor[movement.npc.current_floor].append(movement)
        for floor, movements in by_floor.items():
            neighbours = [m.npc for m in movements] + [n for n in self.static_npcs if n.current_floor == floor]
            for movement in movements:
                movement.update(dt, neighbours)
