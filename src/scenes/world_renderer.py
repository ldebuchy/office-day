"""
Rendu de la vue en coupe : étages, ascenseur, objets, PNJ et joueur.

Les surfaces coûteuses (sprites redimensionnés, teintés, étiquettes de nom) sont mises
en cache : elles ne dépendent que des assets, pas de l'état de la partie.
"""

from typing import Dict, Iterable, Tuple

import pygame

from src.core.assets import asset_manager
from src.settings import HEIGHT
from src.world.building import Building, Floor
from src.world.entities import NPC, Player
from src.world.geometry import ELEVATOR_X, FLOOR_HEIGHT, floor_world_y, is_near_elevator

# Sprite utilisé pour chaque kind d'objet (les objets sans sprite dédié réutilisent la plante)
KIND_SPRITES = {
    "plant": "interactable_plant",
    "papers": "interactable_papers",
    "printer": "interactable_printer",
    "coffee": "coffee",
    "water": "water",
    "receptionist": "receptionist",
    "desk": "desk",
    "reception": "interactable_printer",
    "lightbulb": "interactable_papers",
}
DEFAULT_OBJECT_SPRITE = "interactable_plant"
SMALL_OBJECTS = {"papers", "water"}  # légèrement surélevés pour ne pas « s'enfoncer » dans le sol

NAME_PADDING = 4


class WorldRenderer:
    def __init__(self):
        self._scaled: Dict[str, pygame.Surface] = {}
        self._tinted: Dict[Tuple[str, Tuple[int, int, int, int]], pygame.Surface] = {}
        self._labels: Dict[str, pygame.Surface] = {}

    # --- caches ---
    def _scaled_to_floor(self, key: str) -> pygame.Surface:
        """Sprite redimensionné à la hauteur d'un étage, proportions conservées."""
        if key not in self._scaled:
            sprite = asset_manager.get_background(key)
            width = int(FLOOR_HEIGHT * sprite.get_width() / sprite.get_height())
            self._scaled[key] = pygame.transform.scale(sprite, (width, FLOOR_HEIGHT))
        return self._scaled[key]

    def _tinted_sprite(self, key: str, tint: Tuple[int, int, int, int]) -> pygame.Surface:
        if (key, tint) not in self._tinted:
            sprite = asset_manager.get_image(key).copy()
            sprite.fill(tint, special_flags=pygame.BLEND_ADD)
            self._tinted[(key, tint)] = sprite
        return self._tinted[(key, tint)]

    def _name_label(self, name: str) -> pygame.Surface:
        if name not in self._labels:
            text = asset_manager.get_font("ui_font").render(name, True, (255, 255, 255))
            label = pygame.Surface((text.get_width() + NAME_PADDING * 2, text.get_height() + NAME_PADDING * 2),
                                   pygame.SRCALPHA)
            label.fill((0, 0, 0, 128))
            label.blit(text, (NAME_PADDING, NAME_PADDING))
            self._labels[name] = label
        return self._labels[name]

    # --- rendu ---
    def draw(self, screen: pygame.Surface, building: Building, player: Player,
             npcs: Iterable[NPC], camera_y: float) -> None:
        npcs_by_floor: Dict[int, list] = {}
        for npc in npcs:
            npcs_by_floor.setdefault(npc.current_floor, []).append(npc)

        for floor in building.floors.values():
            screen_y = int(floor_world_y(floor.number, building.top_floor) - camera_y)
            if screen_y + FLOOR_HEIGHT < 0 or screen_y > HEIGHT:
                continue  # étage hors de l'écran
            self._draw_floor(screen, floor, screen_y, player)
            for npc in npcs_by_floor.get(floor.number, []):
                self._draw_npc(screen, npc, screen_y)
            if floor.number == player.current_floor and not player.in_elevator:
                player.bubble_anchor = self._blit_on_floor(screen, asset_manager.get_image("player_idle"),
                                                           player.x, screen_y)

    def _draw_floor(self, screen: pygame.Surface, floor: Floor, screen_y: int, player: Player) -> None:
        screen.blit(self._scaled_to_floor("floor_complete"), (0, screen_y))

        elevator = self._scaled_to_floor(self._elevator_sprite_key(floor.number, player))
        screen.blit(elevator, (ELEVATOR_X - elevator.get_width() // 2, screen_y))

        for obj in floor.items:
            self._draw_object(screen, obj, screen_y)

    @staticmethod
    def _elevator_sprite_key(floor_number: int, player: Player) -> str:
        if floor_number != player.current_floor:
            return "elevator_close"
        if player.in_elevator:
            return "elevator_used"
        return "elevator_open" if is_near_elevator(player.x) else "elevator_close"

    def _draw_object(self, screen: pygame.Surface, obj: dict, screen_y: int) -> None:
        kind = obj.get("kind", "")
        props = obj.get("props", {})
        key = KIND_SPRITES.get(kind, DEFAULT_OBJECT_SPRITE)

        if kind == "plant" and props.get("thirst", 0) > 0.7:
            sprite = self._tinted_sprite(key, (255, 255, 0, 50))   # plante assoiffée : jaunie
        elif kind == "printer" and props.get("jammed"):
            sprite = self._tinted_sprite(key, (255, 0, 0, 50))     # imprimante bloquée : rougie
        else:
            sprite = asset_manager.get_image(key)
        lift = 2 if kind in SMALL_OBJECTS else 0
        self._blit_on_floor(screen, sprite, obj.get("x", 0), screen_y, lift)

    def _draw_npc(self, screen: pygame.Surface, npc: NPC, screen_y: int) -> None:
        anchor = self._blit_on_floor(screen, asset_manager.get_image(npc.sprite_key), npc.x, screen_y)
        npc.bubble_anchor = anchor
        label = self._name_label(npc.name)
        screen.blit(label, (anchor[0] - label.get_width() // 2, anchor[1] - label.get_height() - 1))

    @staticmethod
    def _blit_on_floor(screen: pygame.Surface, sprite: pygame.Surface, center_x: float,
                       screen_y: int, lift: int = 0) -> Tuple[int, int]:
        """Pose le sprite sur le sol de l'étage, centré en x. Retourne le haut-centre (ancre de bulle)."""
        x = int(center_x - sprite.get_width() // 2)
        y = screen_y + FLOOR_HEIGHT - 1 - sprite.get_height() - lift
        screen.blit(sprite, (x, y))
        return (x + sprite.get_width() // 2, y)
