"""Tests des conditions de trophées (src/world/trophies.py)."""

import json
from pathlib import Path

from src.world.trophies import EVALUATORS, evaluate


def _log(*floors, time="09:05"):
    return {"session": {"completion_log": [(f"t{i}", floor, time) for i, floor in enumerate(floors)]}}


def test_every_trophy_condition_has_an_evaluator():
    trophies = json.loads(Path("src/data/trophies.json").read_text(encoding="utf-8"))["trophies"]
    assert [t["id"] for t in trophies if t["condition"]["type"] not in EVALUATORS] == []


def test_tasks_in_floor_order_accepts_blocks():
    assert evaluate({"type": "tasks_in_floor_order"}, _log(22, 22, 20, 24))


def test_tasks_in_floor_order_rejects_coming_back():
    assert not evaluate({"type": "tasks_in_floor_order"}, _log(22, 20, 22, 24))


def test_tasks_in_floor_order_needs_enough_tasks():
    assert not evaluate({"type": "tasks_in_floor_order"}, _log(20, 22))


def test_task_in_final_minutes():
    stats = {**_log(20, time="09:17"), "time": {"end_time": "09:18"}}
    assert evaluate({"type": "task_in_final_minutes", "final_minutes": 2}, stats)
    stats = {**_log(20, time="09:10"), "time": {"end_time": "09:18"}}
    assert not evaluate({"type": "task_in_final_minutes", "final_minutes": 2}, stats)


def test_help_per_floor():
    stats = _log(20, 21, 22, 23, 24)
    stats["session"]["total_floors"] = 5
    assert evaluate({"type": "help_per_floor"}, stats)
    stats["session"]["completion_log"].pop()
    assert not evaluate({"type": "help_per_floor"}, stats)


def test_unknown_condition_is_false():
    assert not evaluate({"type": "nope"}, {})
