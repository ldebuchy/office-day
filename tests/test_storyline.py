"""
Tests des quêtes, avec les vraies données (tasks.json, floors.json, strings_fr.json)
et une scène factice : on vérifie la logique d'InteractionController sans pygame.
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.scenes.gameplay_interactions import InteractionController
from src.world.tasks import TaskManager

DATA = Path("src/data")


class FakeBubbles:
    random_phrases = ["..."]

    def __init__(self):
        self.said = []  # (texte, locuteur)

    def add_bubble(self, text, speaker=None, duration=None, color=None):
        self.said.append((text, speaker))


class FakeScene:
    def __init__(self):
        self.task_manager = TaskManager()
        assert self.task_manager.load_from_json(DATA / "tasks.json")
        self.strings = json.loads((DATA / "strings_fr.json").read_text(encoding="utf-8"))
        self.flags = set()
        self.npcs_talked = set()
        self.speech_bubbles = FakeBubbles()
        self.player = None
        self.completed = []
        self.sounds = []

    def on_task_completed(self, task):
        self.completed.append(task.id)

    def play_sound(self, sound_id):
        self.sounds.append(sound_id)


def _floor_objects():
    floors = json.loads((DATA / "floors.json").read_text(encoding="utf-8"))["floors"]
    return {obj["id"]: obj for floor in floors.values() for obj in floor["objects"]}


@pytest.fixture
def game():
    scene = FakeScene()
    objects = _floor_objects()
    controller = InteractionController(scene)

    def use(object_id):
        controller.use_object(objects[object_id])

    def talk(npc_id):
        controller.talk_to_npc(SimpleNamespace(id=npc_id), objects[npc_id].get("props", {}))

    return SimpleNamespace(scene=scene, tasks=scene.task_manager, objects=objects, use=use, talk=talk)


def test_main_story_chain(game):
    game.talk("boss_reed")
    assert game.tasks.is_task_completed("M1")
    game.talk("jim_halpert_it")
    assert game.tasks.is_task_completed("chat_with_jim")
    game.use("printer_97")
    assert game.tasks.is_task_completed("M3")
    game.talk("boss_reed")
    assert game.tasks.is_task_completed("M4")

    # M5 imprime les documents (drapeau), M6 les remet au boss (consomme le drapeau)
    game.use("printer_97")
    assert game.tasks.is_task_completed("M5")
    assert "has_boss_docs" in game.scene.flags
    game.talk("boss_reed")
    assert game.tasks.is_task_completed("M6")
    assert "has_boss_docs" not in game.scene.flags


def test_watering_needs_water_first(game):
    # Sans eau, la plante ne propose aucune tâche
    game.use("plant_97")
    assert not game.tasks.is_task_completed("S1")

    game.use("water_97")
    assert "has_water" in game.scene.flags
    game.use("plant_97")
    assert game.tasks.is_task_completed("S1")


def test_collect_multi_counts_distinct_objects(game):
    game.use("papers_97_1")
    game.use("papers_97_1")
    game.use("papers_97_2")
    assert not game.tasks.is_task_completed("S2")
    game.use("papers_97_3")
    assert game.tasks.is_task_completed("S2")
    assert "papers_collected" in game.scene.flags


def test_used_objects_change_state(game):
    """Le rendu se base sur les props : imprimante réparée, plante arrosée, papiers ramassés."""
    game.talk("boss_reed")
    game.talk("jim_halpert_it")
    game.use("printer_97")
    assert game.objects["printer_97"]["props"]["jammed"] is False

    game.use("papers_97_1")
    assert game.objects["papers_97_1"]["props"]["picked_up"]
    assert not game.objects["papers_97_2"].get("props", {}).get("picked_up")


def test_picked_up_objects_leave_the_floor():
    from src.world.building import Floor

    papers = {"id": "papers", "kind": "papers", "x": 300, "props": {"picked_up": True}}
    plant = {"id": "plant", "kind": "plant", "x": 400}
    assert Floor(23, [papers, plant]).items == [plant]


def test_guard_offers_badge_quest(game):
    # Avant de parler au garde, le badge ne sert à rien
    game.use("badge_90")
    assert not game.tasks.is_task_completed("S6")

    game.talk("guard")
    assert game.tasks.is_task_available("S6")
    game.use("badge_90")
    assert "has_badge" in game.scene.flags
    game.talk("guard")
    assert game.tasks.is_task_completed("S6b")
    assert "has_badge" not in game.scene.flags


def test_kelly_coffee_quest(game):
    game.talk("kelly_kapoor_marketing")
    assert game.tasks.is_task_available("kelly_coffee_quest")
    # Kelly attend tant que le café n'est pas arrivé
    game.talk("kelly_kapoor_marketing")
    assert not game.tasks.is_task_completed("kelly_give_coffee")

    game.use("coffee_machine_97")
    game.talk("kelly_kapoor_marketing")
    assert game.tasks.is_task_completed("kelly_give_coffee")


def test_talking_is_tracked_for_trophies(game):
    game.talk("oscar_martinez_it")
    game.talk("guard")
    assert game.scene.npcs_talked == {"oscar_martinez_it", "guard"}
