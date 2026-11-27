"""
Vérifie que les fichiers de données (src/data/*.json) sont cohérents entre eux
et avec les assets présents sur disque.

Ces tests ne chargent pas pygame : ils lisent seulement les JSON.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "src" / "data"
ASSETS = ROOT / "assets"


def _load(name: str) -> dict:
    with open(DATA / name, encoding="utf-8") as f:
        return json.load(f)


def _manifest_entries():
    """Itère sur (section, clé, entrée) pour toutes les entrées du manifest."""
    manifest = _load("assets_manifest.json")
    for section, content in manifest.items():
        if not isinstance(content, dict):
            continue
        if section == "audio":
            for sub, entries in content.items():
                for key, entry in entries.items():
                    yield f"audio.{sub}", key, entry
        else:
            for key, entry in content.items():
                yield section, key, entry


def _all_tasks() -> list[dict]:
    tasks = _load("tasks.json")
    return tasks["main_tasks"] + tasks["side_tasks"]


def _floor_objects() -> list[dict]:
    floors = _load("floors.json")["floors"]
    return [obj for floor in floors.values() for obj in floor["objects"]]


def _flatten_keys(data: dict, prefix: str = "") -> set[str]:
    keys = set()
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            keys |= _flatten_keys(value, path)
        else:
            keys.add(path)
    return keys


def test_manifest_files_exist():
    missing = [
        f"{section}.{key} -> {entry['path']}"
        for section, key, entry in _manifest_entries()
        if "path" in entry and not (ASSETS / entry["path"]).exists()
    ]
    assert missing == []


def test_floor_bg_keys_exist_in_manifest():
    backgrounds = _load("assets_manifest.json")["backgrounds"]
    floors = _load("floors.json")
    bg_keys = [f.get("bg_key") for f in floors["floors"].values()] + [floors.get("default_bg_key")]
    assert [k for k in bg_keys if k and k not in backgrounds] == []


def test_floor_sprite_keys_exist_in_manifest():
    images = {key for section, key, _ in _manifest_entries() if section in ("images", "spritesheets")}
    unknown = [
        f"{obj['id']} -> {obj['props']['sprite_key']}"
        for obj in _floor_objects()
        if obj.get("props", {}).get("sprite_key") and obj["props"]["sprite_key"] not in images
    ]
    assert unknown == []


def test_floor_task_ids_exist():
    task_ids = {t["id"] for t in _all_tasks()}
    unknown = [
        f"{obj['id']} -> {obj['props']['task_id']}"
        for obj in _floor_objects()
        if obj.get("props", {}).get("task_id") and obj["props"]["task_id"] not in task_ids
    ]
    assert unknown == []


def test_task_targets_exist_on_floors():
    object_ids = {obj["id"] for obj in _floor_objects()}

    def target_exists(target: str) -> bool:
        # "papers_97_*" désigne un groupe d'objets
        if target.endswith("*"):
            return any(oid.startswith(target[:-1]) for oid in object_ids)
        return target in object_ids

    unknown = [
        f"{t['id']} -> {t['interactable_id']}"
        for t in _all_tasks()
        if t.get("interactable_id") and not target_exists(t["interactable_id"])
    ]
    assert unknown == []


def test_task_dependencies_exist():
    task_ids = {t["id"] for t in _all_tasks()}
    unknown = [
        f"{t['id']} -> {dep}"
        for t in _all_tasks()
        for dep in t.get("dependencies", [])
        if dep not in task_ids
    ]
    assert unknown == []


def test_timeline_npcs_exist():
    npc_ids = {obj["id"] for obj in _floor_objects() if obj["kind"] == "npc"}
    unknown = [e["npc"] for e in _load("timeline.json")["events"] if "npc" in e and e["npc"] not in npc_ids]
    assert unknown == []


def test_trophy_task_ids_exist():
    task_ids = {t["id"] for t in _all_tasks()}
    unknown = [
        f"{tr['id']} -> {tr['condition']['task_id']}"
        for tr in _load("trophies.json")["trophies"]
        if "task_id" in tr["condition"] and tr["condition"]["task_id"] not in task_ids
    ]
    assert unknown == []


def test_translations_have_same_keys():
    fr = _flatten_keys(_load("strings_fr.json"))
    en = _flatten_keys(_load("strings_en.json"))
    assert sorted(fr - en) == [], "clés présentes en FR mais absentes en EN"
    assert sorted(en - fr) == [], "clés présentes en EN mais absentes en FR"


def _dialogue_keys_referenced() -> set[str]:
    keys = set()
    for obj in _floor_objects():
        props = obj.get("props", {})
        keys |= {props[k] for k in ("dialogue_key", "offer_dialogue", "wait_dialogue") if props.get(k)}
        keys |= {step["key"] for step in props.get("progress_dialogues", [])}
    keys |= {t["done_dialogue"] for t in _all_tasks() if t.get("done_dialogue")}
    keys |= {e["bubble"] for e in _load("timeline.json")["events"] if "bubble" in e}
    return keys


def test_referenced_dialogues_exist():
    dialogues = _load("strings_fr.json")["dialogues"]
    assert sorted(_dialogue_keys_referenced() - set(dialogues)) == []


def test_every_task_trophy_and_floor_has_text():
    strings = _load("strings_fr.json")
    assert sorted({t["id"] for t in _all_tasks()} - set(strings["task_text"])) == []
    assert sorted({t["id"] for t in _load("trophies.json")["trophies"]} - set(strings["trophies"])) == []
    assert sorted(set(_load("floors.json")["floors"]) - set(strings["floors"])) == []
