"""
Taille et placement des objets et des personnages dans les étages.

Vérifie que chaque objet a un sprite cadré sur son dessin (donc posé au sol à la bonne
taille), et que rien ne se chevauche ni ne déborde du décor dans floors.json.
Pygame tourne avec le pilote SDL "dummy" (pas de fenêtre).
"""

import json
import os
from itertools import combinations
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402
import pytest  # noqa: E402

from src.core.assets import asset_manager  # noqa: E402
from src.scenes.world_renderer import KIND_SPRITES, SCENERY_KINDS  # noqa: E402
from src.world.geometry import INTERACT_REACH, OFFICE_MAX_X, OFFICE_MIN_X  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FLOORS = json.loads((ROOT / "src" / "data" / "floors.json").read_text(encoding="utf-8"))["floors"]
MANIFEST = json.loads((ROOT / "src" / "data" / "assets_manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module", autouse=True)
def assets():
    pygame.init()
    pygame.display.set_mode((1200, 600))
    asset_manager.load_manifest()
    yield
    pygame.quit()


def _sprite_key(obj: dict):
    """Clé du sprite dessiné pour cet objet, ou None s'il fait partie du décor."""
    if obj["kind"] == "npc":
        return obj.get("props", {}).get("sprite_key", "npc_generic")
    if obj["kind"] in SCENERY_KINDS:
        return None
    return KIND_SPRITES[obj["kind"]]


def _extent(obj: dict):
    """(gauche, droite) du sprite à l'écran ; un point pour un élément du décor."""
    key = _sprite_key(obj)
    half = asset_manager.get_image(key).get_width() / 2 if key else 0
    return obj["x"] - half, obj["x"] + half


def test_every_object_kind_is_drawn():
    kinds = {obj["kind"] for floor in FLOORS.values() for obj in floor["objects"]} - {"npc"}
    unknown = kinds - set(KIND_SPRITES) - SCENERY_KINDS
    assert not unknown, f"kinds sans sprite (ajouter à KIND_SPRITES ou SCENERY_KINDS) : {sorted(unknown)}"


@pytest.mark.parametrize("key", sorted(set(KIND_SPRITES.values()) | {"boss", "npc_generic"}))
def test_object_sprite_is_cropped_to_its_drawing(key):
    """Une marge transparente rapetisse le dessin (l'image entière tient dans frame_w x frame_h)
    et le fait flotter au-dessus du sol. Les employés gardent leur marge haute : elle encode leur taille."""
    path = ROOT / "assets" / MANIFEST["images"][key]["path"]
    image = pygame.image.load(str(path))
    assert image.get_bounding_rect() == image.get_rect(), f"{path.name} : recadrer l'image sur son dessin"


@pytest.mark.parametrize("floor_num", sorted(FLOORS))
def test_floor_objects_fit_in_the_office(floor_num):
    for obj in FLOORS[floor_num]["objects"]:
        left, right = _extent(obj)
        assert OFFICE_MIN_X <= left and right <= OFFICE_MAX_X, \
            f"{obj['id']} déborde de la zone de bureau ({left:.0f}..{right:.0f})"


@pytest.mark.parametrize("floor_num", sorted(FLOORS))
def test_floor_objects_do_not_overlap(floor_num):
    for a, b in combinations(FLOORS[floor_num]["objects"], 2):
        assert abs(a["x"] - b["x"]) >= INTERACT_REACH, \
            f"{a['id']} et {b['id']} trop proches : on ne saurait pas lequel le joueur vise"
        (a_left, a_right), (b_left, b_right) = _extent(a), _extent(b)
        assert a_right <= b_left or b_right <= a_left, f"{a['id']} et {b['id']} se chevauchent"
