"""
Interactions du joueur avec les PNJ et les objets des étages.

Toute la logique de quête est pilotée par les données :
- tasks.json : cible (npc_id / interactable_id), action, drapeaux, done_dialogue
- floors.json (props des PNJ) : dialogue_key, offers, offer_dialogue, wait_dialogue, progress_dialogues
- strings_<langue>.json : répliques (dialogues.*), pensées du joueur (interact.*)

Ce module ne connaît pas le rendu : il agit sur le TaskManager, les drapeaux
de la partie, les bulles et les notifications de la scène.
"""

import logging
import random
from typing import TYPE_CHECKING, Optional

from src.core.i18n import lines, t
from src.world.tasks import Task

if TYPE_CHECKING:
    from src.scenes.gameplay import GameplayScene

logger = logging.getLogger(__name__)

NPC_COLOR = (200, 200, 255)
POSITIVE_COLOR = (200, 255, 200)
NEUTRAL_COLOR = (220, 220, 220)
MISSING_COLOR = (255, 200, 200)

# Couleur et son quand une tâche liée à un objet est terminée ; le texte vient de interact.feedback.<kind>
KIND_FEEDBACK = {
    "plant": ((100, 255, 100), "water_plant"),
    "papers": ((255, 255, 100), "paper_pickup"),
    "printer": ((100, 200, 255), "printer_sound"),
    "coffee": ((210, 160, 110), "coffee_sip"),
    "water": ((100, 255, 100), "water_plant"),
    "pickup": ((255, 200, 100), None),
    "trash": (POSITIVE_COLOR, "paper_pickup"),
    "copier": ((100, 200, 255), "printer_sound"),
}

# État d'un objet une fois utilisé pour sa tâche : la plante et l'imprimante ne sont plus
# teintées, et ce qui se ramasse disparaît du sol (Floor.items l'ignore)
KIND_DONE_PROPS = {
    "plant": {"thirst": 0.0},
    "printer": {"jammed": False},
    "papers": {"picked_up": True},
    "pickup": {"picked_up": True},
}

# Dialogues affichés en séquence (tous les segments) plutôt qu'une réplique au hasard
SEQUENTIAL_MARKERS = ("_after_", "_offer_", "_coffee", "_badge", "ambient_")


class InteractionController:
    """Exécute l'interaction E du joueur avec un PNJ ou un objet."""

    def __init__(self, scene: "GameplayScene"):
        self.scene = scene

    # --- raccourcis vers la scène ---
    @property
    def tasks(self):
        return self.scene.task_manager

    def _player(self):
        return self.scene.player

    def _bubble(self, text, speaker, duration: Optional[float] = None, color=NPC_COLOR) -> None:
        self.scene.speech_bubbles.add_bubble(text, speaker, duration, color)

    def _say_key(self, key: str, speaker, color=NPC_COLOR) -> bool:
        """Fait dire au PNJ le dialogue `key` de strings_*.json. Retourne False si la clé n'existe pas."""
        text = lines(f"dialogues.{key}") if key else None
        if not text:
            return False
        if isinstance(text, list) and not any(marker in key for marker in SEQUENTIAL_MARKERS):
            text = random.choice(text)
        self._bubble(text, speaker, color=color)
        return True

    # --- tâches ---
    def _missing_flag(self, task: Task) -> bool:
        return bool(task.needs_flag) and task.needs_flag not in self.scene.flags

    def _complete(self, task: Task) -> bool:
        if not self.tasks.complete_task(task.id):
            return False
        flags = self.scene.flags
        if task.clears_flag:
            flags.discard(task.clears_flag)
        if task.gives_flag:
            flags.add(task.gives_flag)
        self.scene.on_task_completed(task)
        return True

    # --- PNJ ---
    def talk_to_npc(self, npc, props: dict) -> None:
        npc_id = npc.id
        self.scene.npcs_talked.add(npc_id)

        # 1) Une tâche disponible qui cible ce PNJ (et dont on a l'objet requis)
        task = self.tasks.get_task_for_npc(npc_id)
        if task and not self._missing_flag(task) and self._complete(task):
            key = task.done_dialogue or props.get("dialogue_key", "")
            if not self._say_key(key, npc, POSITIVE_COLOR):
                self._bubble(task.completion_message, npc, color=POSITIVE_COLOR)
            return

        # 2) Le PNJ propose ses quêtes la première fois
        offers = props.get("offers", [])
        if offers and not all(self.tasks.is_task_offered(t) for t in offers):
            for task_id in offers:
                self.tasks.offer_task(task_id)
            self._say_key(props.get("offer_dialogue", ""), npc)
            return

        # 3) Il attend que ses quêtes soient terminées
        if offers and props.get("wait_dialogue") and not all(self.tasks.is_task_completed(t) for t in offers):
            self._say_key(props["wait_dialogue"], npc)
            return

        # 4) Réplique qui dépend de l'avancement de l'histoire
        for step in props.get("progress_dialogues", []):
            if not self.tasks.is_task_completed(step["until"]):
                self._say_key(step["key"], npc)
                return

        # 5) Réplique habituelle du personnage
        if not self._say_key(props.get("dialogue_key", ""), npc):
            self._bubble(random.choice(lines("chatter.phrases")), npc, 3.0)

    # --- objets ---
    @staticmethod
    def _mark_used(obj: dict) -> None:
        obj.setdefault("props", {}).update(KIND_DONE_PROPS.get(obj.get("kind", ""), {}))

    def use_object(self, obj: dict) -> None:
        kind = obj.get("kind", "")
        player = self._player()

        task = self.tasks.get_task_for_interactable(obj.get("id", ""))
        if not task:
            hint = lines(f"interact.hint.{kind}")
            if isinstance(hint, str):
                self._bubble(hint, player, 1.8, NEUTRAL_COLOR)
            return

        if self._missing_flag(task):
            self._bubble(t("interact.missing"), player, 1.8, MISSING_COLOR)
            return

        if task.action == "collect_multi":
            self.tasks.register_collect(task.id, obj["id"])
            self._mark_used(obj)
            if not self.tasks.is_collect_goal_reached(task.id):
                self._bubble(t("interact.collect_more"), player, 1.6, (220, 220, 255))
                return

        if not self._complete(task):
            return
        self._mark_used(obj)

        if task.action == "linger":
            self._bubble(t("interact.linger"), player, float(task.linger_seconds or 5), (150, 200, 255))
            return

        color, sound = KIND_FEEDBACK.get(kind, (POSITIVE_COLOR, None))
        feedback = lines(f"interact.feedback.{kind}")
        self._bubble(feedback if isinstance(feedback, str) else task.completion_message, player, 2.0, color)
        if sound:
            self.scene.play_sound(sound)
