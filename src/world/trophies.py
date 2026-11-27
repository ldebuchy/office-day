"""
Évaluation des trophées (src/data/trophies.json) à partir des statistiques de fin de partie.

Les statistiques viennent de GameplayScene._gather_session_stats() :
    stats["tasks"]   -> TaskManager.get_stats()
    stats["time"]    -> {"elapsed_real_seconds", "end_time": "HH:MM", ...}
    stats["session"] -> {"elevator_trips", "floors_visited", "total_floors",
                         "npcs_talked", "total_npcs",
                         "completion_log": [(task_id, étage, "HH:MM"), ...]}  # dans l'ordre de complétion
"""

import logging
from collections import Counter
from itertools import groupby
from typing import Any, Callable, Dict, List

logger = logging.getLogger(__name__)

Condition = Dict[str, Any]
Stats = Dict[str, Any]


def _minutes(hhmm: str) -> int:
    hours, minutes = map(int, hhmm.split(":"))
    return hours * 60 + minutes


def _task_completed(cond: Condition, stats: Stats) -> bool:
    return cond.get("task_id") in set(stats["tasks"].get("completed_task_ids", []))


def _tasks_count(cond: Condition, stats: Stats) -> bool:
    by_type = stats["tasks"].get("completed_by_type", {})
    return by_type.get(cond.get("task_type"), 0) >= int(cond.get("min_count", 0))


def _all_main_tasks(cond: Condition, stats: Stats) -> bool:
    return bool(stats["tasks"].get("all_main_completed"))


def _all_tasks(cond: Condition, stats: Stats) -> bool:
    return bool(stats["tasks"].get("all_completed"))


def _time_limit(cond: Condition, stats: Stats) -> bool:
    scope_done = _all_tasks if cond.get("tasks") == "all_tasks" else _all_main_tasks
    elapsed = float(stats["time"].get("elapsed_real_seconds", float("inf")))
    return scope_done(cond, stats) and elapsed <= int(cond.get("max_minutes", 0)) * 60


def _floors_visited(cond: Condition, stats: Stats) -> bool:
    return stats["session"].get("floors_visited", 0) >= int(cond.get("min_floors", 0))


def _all_npcs_talked(cond: Condition, stats: Stats) -> bool:
    session = stats["session"]
    return session.get("total_npcs", 0) > 0 and session.get("npcs_talked", 0) >= session["total_npcs"]


def _elevator_uses(cond: Condition, stats: Stats) -> bool:
    return stats["session"].get("elevator_trips", 0) >= int(cond.get("min_uses", 0))


def _tasks_same_floor(cond: Condition, stats: Stats) -> bool:
    per_floor = Counter(floor for _, floor, _ in stats["session"].get("completion_log", []))
    return max(per_floor.values(), default=0) >= int(cond.get("min_tasks", 0))


def _task_in_final_minutes(cond: Condition, stats: Stats) -> bool:
    end = _minutes(stats["time"]["end_time"])
    window_start = end - int(cond.get("final_minutes", 0))
    return any(_minutes(t) >= window_start for _, _, t in stats["session"].get("completion_log", []))


def _help_per_floor(cond: Condition, stats: Stats) -> bool:
    session = stats["session"]
    floors_helped = {floor for _, floor, _ in session.get("completion_log", [])}
    return session.get("total_floors", 0) > 0 and len(floors_helped) >= session["total_floors"]


def _tasks_in_floor_order(cond: Condition, stats: Stats) -> bool:
    """« Méthodique » : le joueur a travaillé étage par étage."""
    floors: List[int] = [floor for _, floor, _ in stats["session"].get("completion_log", [])]
    if len(floors) < int(cond.get("min_tasks", 4)):
        return False
    # Étage par étage : une fois qu'on a quitté un étage, on n'y termine plus de tâche
    blocks = [floor for floor, _ in groupby(floors)]
    return len(blocks) == len(set(blocks))


EVALUATORS: Dict[str, Callable[[Condition, Stats], bool]] = {
    "task_completed": _task_completed,
    "tasks_count": _tasks_count,
    "all_main_tasks": _all_main_tasks,
    "all_tasks": _all_tasks,
    "time_limit": _time_limit,
    "floors_visited": _floors_visited,
    "all_npcs_talked": _all_npcs_talked,
    "elevator_uses": _elevator_uses,
    "tasks_same_floor": _tasks_same_floor,
    "task_in_final_minutes": _task_in_final_minutes,
    "help_per_floor": _help_per_floor,
    "tasks_in_floor_order": _tasks_in_floor_order,
}


def evaluate(condition: Condition, stats: Stats) -> bool:
    """Vrai si la condition du trophée est remplie par les statistiques de la partie."""
    evaluator = EVALUATORS.get(condition.get("type", ""))
    if evaluator is None:
        logger.warning(f"Unknown trophy condition: {condition}")
        return False
    stats = {"tasks": {}, "time": {}, "session": {}, **stats}
    return evaluator(condition, stats)


def earned_trophies(trophies: List[Dict[str, Any]], stats: Stats) -> List[Dict[str, Any]]:
    return [trophy for trophy in trophies if evaluate(trophy.get("condition", {}), stats)]
