"""
Réglages du joueur conservés d'une partie à l'autre (ex : la langue).
Stockés hors du dépôt, dans ~/.office-day/settings.json.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)

SETTINGS_PATH = Path.home() / ".office-day" / "settings.json"


def load() -> Dict[str, Any]:
    try:
        return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as e:
        logger.warning(f"Could not read {SETTINGS_PATH}: {e}")
        return {}


def save(settings: Dict[str, Any]) -> None:
    try:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    except OSError as e:
        logger.warning(f"Could not save {SETTINGS_PATH}: {e}")
