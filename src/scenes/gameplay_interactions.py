"""
Interactions du joueur avec les PNJ et les objets des étages.

Toute la logique de quête est pilotée par les données :
- tasks.json : cible (npc_id / interactable_id), action, drapeaux, done_dialogue
- floors.json (props des PNJ) : dialogue_key, offers, offer_dialogue, wait_dialogue, progress_dialogues

Ce module ne connaît pas le rendu : il agit sur le TaskManager, les drapeaux
de la partie, les bulles et les notifications de la scène.
"""

import logging
import random
from typing import TYPE_CHECKING, Optional

from src.world.tasks import Task

if TYPE_CHECKING:
    from src.scenes.gameplay import GameplayScene

logger = logging.getLogger(__name__)

NPC_COLOR = (200, 200, 255)
POSITIVE_COLOR = (200, 255, 200)
NEUTRAL_COLOR = (220, 220, 220)
MISSING_COLOR = (255, 200, 200)

# Retour visuel et sonore quand une tâche liée à un objet est terminée : (bulle, couleur, son)
KIND_FEEDBACK = {
    "plant": ("*glou glou*", (100, 255, 100), "water_plant"),
    "papers": ("Tout bien rangé !", (255, 255, 100), "paper_pickup"),
    "printer": ("*vrrrr* Ça marche !", (100, 200, 255), "printer_sound"),
    "coffee": ("Mmmh, ça sent bon !", (210, 160, 110), "coffee_sip"),
    "water": ("De l'eau fraîche.", (100, 255, 100), "water_plant"),
    "pickup": ("Badge en poche !", (255, 200, 100), None),
    "trash": ("Débarrassé !", POSITIVE_COLOR, "paper_pickup"),
    "copier": ("Les copies sont prêtes.", (100, 200, 255), "printer_sound"),
}

# Ce que pense le joueur d'un objet quand aucune tâche n'y est disponible
KIND_HINTS = {
    "plant": "Je devrais d'abord trouver de l'eau.",
    "trash": "Je n'ai rien à déposer.",
    "printer": "C'est une imprimante.",
    "coffee": "Pas le moment.",
    "papers": "On me demandera peut-être de les trier.",
    "pickup": "Pas maintenant.",
    "supply": "Je devrais voir si quelqu'un a demandé quelque chose.",
    "stapler": "Il me faut des agrafes.",
    "copier": "On m'a demandé un dossier ?",
    "vents": "Juste un coup d'œil.",
    "whiteboard": "Je peux le nettoyer rapidement.",
    "mug": "Ces tasses s'accumulent...",
    "sink": "Je n'ai rien à laver.",
    "cables": "Ces câbles traînent.",
    "water": "Un distributeur d'eau.",
    "reception": "Le bureau d'accueil.",
    "receptionist": "La réceptionniste.",
    "desk": "Un bureau bien rangé.",
    "meeting": "Une salle de réunion.",
    "window": "Une belle vue.",
    "lightbulb": "Une ampoule.",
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
        return self.scene.entity_manager.get_player() if self.scene.entity_manager else None

    def _bubble(self, text, speaker, duration: Optional[float] = None, color=NPC_COLOR) -> None:
        self.scene.speech_bubbles.add_bubble(text, speaker, duration, color)

    def _say_key(self, key: str, speaker, color=NPC_COLOR) -> bool:
        """Fait dire au PNJ le dialogue `key` de strings_*.json. Retourne False si la clé n'existe pas."""
        lines = self.scene.strings.get("dialogues", {}).get(key)
        if not lines:
            return False
        if isinstance(lines, list) and not any(marker in key for marker in SEQUENTIAL_MARKERS):
            lines = random.choice(lines)
        self._bubble(lines, speaker, color=color)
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
                self._bubble(task.completion_message or "Parfait.", npc, color=POSITIVE_COLOR)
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
            self._bubble(random.choice(self.scene.speech_bubbles.random_phrases), npc, 3.0)

    # --- objets ---
    def use_object(self, obj: dict) -> None:
        kind = obj.get("kind", "")
        player = self._player()

        task = self.tasks.get_task_for_interactable(obj.get("id", ""))
        if not task:
            hint = KIND_HINTS.get(kind)
            if hint:
                self._bubble(hint, player, 1.8, NEUTRAL_COLOR)
            return

        if self._missing_flag(task):
            self._bubble("Il me manque quelque chose...", player, 1.8, MISSING_COLOR)
            return

        if task.action == "collect_multi":
            self.tasks.register_collect(task.id, obj["id"])
            if not self.tasks.is_collect_goal_reached(task.id):
                self._bubble("Encore quelques-uns...", player, 1.6, (220, 220, 255))
                return

        if not self._complete(task):
            return

        if task.action == "linger":
            self._bubble("Un moment de détente...", player, float(task.linger_seconds or 5), (150, 200, 255))
            return

        text, color, sound = KIND_FEEDBACK.get(kind, (task.completion_message or "C'est fait.", POSITIVE_COLOR, None))
        self._bubble(text, player, 2.0, color)
        if sound:
            self.scene.play_sound(sound)
