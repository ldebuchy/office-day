"""
Système de tâches pour Office Day.
Gère les tâches principales et annexes, leurs dépendances et leur disponibilité.

Règle de disponibilité : une tâche est disponible quand ses dépendances sont terminées ET
qu'elle est principale, ou offerte par un PNJ, ou marquée du tag "auto".
"""

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set

from src.core.utils import load_json_safe, safe_get

logger = logging.getLogger(__name__)


class TaskType(Enum):
    INTERACTION = "interaction"
    DIALOGUE = "dialogue"
    EXPLORATION = "exploration"
    COLLECTION = "collection"


class TaskStatus(Enum):
    LOCKED = "locked"        # Dépendances non remplies, ou pas encore offerte
    AVAILABLE = "available"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


@dataclass
class Task:
    id: str
    title: str
    description: str
    task_type: TaskType
    floor: Optional[int] = None
    interactable_id: Optional[str] = None  # objet d'étage ciblé ; "prefixe_*" pour un groupe d'objets
    npc_id: Optional[str] = None           # PNJ ciblé
    reward_points: int = 0
    required: bool = False
    dependencies: List[str] = field(default_factory=list)
    completion_message: str = ""
    priority: int = 0
    tags: List[str] = field(default_factory=list)
    # Mécanique de quête
    action: str = "interact"               # interact | talk | collect | collect_multi | deliver | linger
    gives_flag: Optional[str] = None       # drapeau donné à la complétion (ex : "has_water")
    needs_flag: Optional[str] = None       # drapeau requis pour pouvoir terminer la tâche
    clears_flag: Optional[str] = None      # drapeau retiré à la complétion
    collect_goal: int = 0                  # nombre d'objets distincts à ramasser (collect_multi)
    linger_seconds: float = 0.0            # durée de la pause (linger)
    done_dialogue: Optional[str] = None    # réplique du PNJ ciblé quand la tâche est terminée
    # Échéances optionnelles (affichées par le HUD)
    due_by: Optional[str] = None
    soft_due: Optional[str] = None

    @property
    def is_auto(self) -> bool:
        return "auto" in self.tags

    def targets_object(self, object_id: str) -> bool:
        target = self.interactable_id
        if not target:
            return False
        if target.endswith("*"):
            return object_id.startswith(target[:-1])
        return target == object_id


class TaskManager:
    """Gestionnaire des tâches du jeu."""

    def __init__(self):
        self.tasks: Dict[str, Task] = {}
        self.task_status: Dict[str, TaskStatus] = {}
        self.completed_tasks: Set[str] = set()
        self.available_tasks: Set[str] = set()
        self.offered_tasks: Set[str] = set()
        self.collected: Dict[str, Set[str]] = {}  # task_id -> ids des objets ramassés

        self.total_points = 0
        self.main_tasks_completed = 0
        self.side_tasks_completed = 0

    # --- chargement ---
    def load_from_json(self, file_path) -> bool:
        data = load_json_safe(file_path)
        if not data:
            logger.error(f"Could not load tasks from {file_path}")
            return False

        for section, required in (("main_tasks", True), ("side_tasks", False)):
            for task_data in safe_get(data, section, []):
                task = self._create_task_from_data(task_data, required)
                if task:
                    self.add_task(task)

        self._update_available_tasks()
        logger.info(f"Loaded {len(self.tasks)} tasks")
        return True

    def _create_task_from_data(self, data: Dict[str, Any], required: bool) -> Optional[Task]:
        if not isinstance(data, dict) or not data.get("id"):
            logger.error(f"Invalid task data: {data}")
            return None

        try:
            task_type = TaskType(data.get("type", "interaction"))
        except ValueError:
            logger.warning(f"Unknown task type '{data.get('type')}' for {data['id']}, using INTERACTION")
            task_type = TaskType.INTERACTION

        return Task(
            id=data["id"],
            title=data.get("title", "Tâche sans nom"),
            description=data.get("description", ""),
            task_type=task_type,
            floor=data.get("floor"),
            interactable_id=data.get("interactable_id"),
            npc_id=data.get("npc_id"),
            reward_points=int(data.get("reward_points", 0)),
            required=bool(data.get("required", required)),
            dependencies=list(data.get("dependencies") or []),
            completion_message=data.get("completion_message", "Tâche terminée !"),
            priority=int(data.get("priority", 0) or 0),
            tags=list(data.get("tags") or []),
            action=data.get("action", "interact"),
            gives_flag=data.get("gives_flag"),
            needs_flag=data.get("needs_flag"),
            clears_flag=data.get("clears_flag"),
            collect_goal=int(data.get("collect_goal", 0)),
            linger_seconds=float(data.get("linger_seconds", 0)),
            done_dialogue=data.get("done_dialogue"),
            due_by=data.get("due_by"),
            soft_due=data.get("soft_due"),
        )

    def add_task(self, task: Task) -> None:
        self.tasks[task.id] = task
        if self._should_be_available(task):
            self.task_status[task.id] = TaskStatus.AVAILABLE
            self.available_tasks.add(task.id)
        else:
            self.task_status[task.id] = TaskStatus.LOCKED

    # --- disponibilité ---
    def _are_dependencies_met(self, task: Task) -> bool:
        return all(dep in self.completed_tasks for dep in task.dependencies)

    def _should_be_available(self, task: Task) -> bool:
        if task.id in self.completed_tasks:
            return False
        unlocked = task.required or task.is_auto or task.id in self.offered_tasks
        return unlocked and self._are_dependencies_met(task)

    def _update_available_tasks(self) -> None:
        for task_id, task in self.tasks.items():
            if task_id in self.completed_tasks:
                continue
            if self._should_be_available(task):
                if task_id not in self.available_tasks:
                    logger.info(f"Task unlocked: {task.title}")
                self.task_status[task_id] = TaskStatus.AVAILABLE
                self.available_tasks.add(task_id)
            else:
                self.task_status[task_id] = TaskStatus.LOCKED
                self.available_tasks.discard(task_id)

    def offer_task(self, task_id: str) -> bool:
        """Un PNJ propose la tâche : elle devient disponible dès que ses dépendances sont remplies."""
        if task_id not in self.tasks:
            logger.warning(f"Cannot offer unknown task: {task_id}")
            return False
        self.offered_tasks.add(task_id)
        self._update_available_tasks()
        return True

    # --- progression ---
    def complete_task(self, task_id: str) -> bool:
        if task_id not in self.tasks:
            logger.warning(f"Task not found: {task_id}")
            return False
        if task_id in self.completed_tasks:
            return False

        task = self.tasks[task_id]
        self.completed_tasks.add(task_id)
        self.task_status[task_id] = TaskStatus.COMPLETED
        self.available_tasks.discard(task_id)
        self.total_points += task.reward_points
        if task.required:
            self.main_tasks_completed += 1
        else:
            self.side_tasks_completed += 1

        self._update_available_tasks()
        logger.info(f"Task completed: {task.title} (+{task.reward_points} points)")
        return True

    def register_collect(self, task_id: str, object_id: str) -> None:
        """Note qu'un objet d'une tâche collect_multi a été ramassé (chaque objet ne compte qu'une fois)."""
        self.collected.setdefault(task_id, set()).add(object_id)

    def is_collect_goal_reached(self, task_id: str) -> bool:
        task = self.tasks.get(task_id)
        return bool(task) and len(self.collected.get(task_id, ())) >= task.collect_goal

    # --- requêtes ---
    def get_task(self, task_id: str) -> Optional[Task]:
        return self.tasks.get(task_id)

    def get_task_status(self, task_id: str) -> Optional[TaskStatus]:
        return self.task_status.get(task_id)

    def is_task_completed(self, task_id: str) -> bool:
        return task_id in self.completed_tasks

    def is_task_available(self, task_id: str) -> bool:
        return task_id in self.available_tasks

    def is_task_offered(self, task_id: str) -> bool:
        return task_id in self.offered_tasks

    def get_available_tasks(self) -> List[Task]:
        return [self.tasks[task_id] for task_id in self.available_tasks if task_id in self.tasks]

    def get_main_tasks(self) -> List[Task]:
        return [task for task in self.tasks.values() if task.required]

    def get_side_tasks(self) -> List[Task]:
        return [task for task in self.tasks.values() if not task.required]

    def _best_candidate(self, candidates: List[Task]) -> Optional[Task]:
        # Priorité : tâches principales, puis priority décroissante, puis id
        candidates.sort(key=lambda t: (not t.required, -t.priority, t.id))
        return candidates[0] if candidates else None

    def get_task_for_interactable(self, object_id: str) -> Optional[Task]:
        """Tâche disponible qui cible cet objet d'étage."""
        return self._best_candidate([t for t in self.get_available_tasks() if t.targets_object(object_id)])

    def get_task_for_npc(self, npc_id: str) -> Optional[Task]:
        """Tâche disponible qui cible ce PNJ."""
        return self._best_candidate([
            t for t in self.get_available_tasks() if npc_id in (t.npc_id, t.interactable_id)
        ])

    def are_all_main_tasks_completed(self) -> bool:
        return all(task.id in self.completed_tasks for task in self.get_main_tasks())

    def are_all_tasks_completed(self) -> bool:
        return len(self.completed_tasks) == len(self.tasks)

    def get_completion_percentage(self) -> float:
        if not self.tasks:
            return 1.0
        return len(self.completed_tasks) / len(self.tasks)

    def get_main_tasks_completion_percentage(self) -> float:
        main_tasks = self.get_main_tasks()
        if not main_tasks:
            return 1.0
        return sum(1 for task in main_tasks if task.id in self.completed_tasks) / len(main_tasks)

    def reset(self) -> None:
        """Remet toutes les tâches à leur état initial."""
        self.completed_tasks.clear()
        self.available_tasks.clear()
        self.offered_tasks.clear()
        self.collected.clear()
        self.total_points = 0
        self.main_tasks_completed = 0
        self.side_tasks_completed = 0
        self._update_available_tasks()

    def get_stats(self) -> Dict[str, Any]:
        completed_by_type: Dict[str, int] = {}
        for task_id in self.completed_tasks:
            key = self.tasks[task_id].task_type.value
            completed_by_type[key] = completed_by_type.get(key, 0) + 1

        return {
            "total_tasks": len(self.tasks),
            "completed_tasks": len(self.completed_tasks),
            "available_tasks": len(self.available_tasks),
            "main_tasks_completed": self.main_tasks_completed,
            "side_tasks_completed": self.side_tasks_completed,
            "total_points": self.total_points,
            "completion_percentage": self.get_completion_percentage(),
            "main_completion_percentage": self.get_main_tasks_completion_percentage(),
            "all_main_completed": self.are_all_main_tasks_completed(),
            "all_completed": self.are_all_tasks_completed(),
            "completed_task_ids": list(self.completed_tasks),
            "completed_by_type": completed_by_type,
        }
