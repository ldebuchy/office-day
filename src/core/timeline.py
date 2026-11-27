"""
Timeline de la matinée : lit src/data/timeline.json et émet des événements
sur l'EventBus quand l'horloge de jeu atteint l'heure prévue.

Format d'un événement :
    {"at": "HH:MM", "emit": "NOM_EVENEMENT"}                      -> event_bus.emit(NOM_EVENEMENT)
    {"at": "HH:MM", "npc": "id_pnj", "bubble": "clé_dialogue"}    -> event_bus.emit(NPC_BUBBLE, ...)
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.core.event_bus import NPC_BUBBLE, TIME_REACHED, event_bus
from src.core.utils import load_json_safe, parse_hhmm
from src.settings import DATA_PATH

logger = logging.getLogger(__name__)


@dataclass
class TimelineEvent:
    at: str
    emit: str
    payload: Dict[str, Any] = field(default_factory=dict)
    fired: bool = False


class TimelineController:
    """Déclenche les événements de la timeline sur réception de TIME_REACHED."""

    def __init__(self) -> None:
        self.events: List[TimelineEvent] = []
        event_bus.subscribe(TIME_REACHED, self._on_time_reached)

    def load(self, path: Optional[Path] = None) -> bool:
        path = path or (DATA_PATH / "timeline.json")
        data = load_json_safe(path)
        self.events.clear()
        if not data or not isinstance(data.get("events"), list):
            logger.error(f"Invalid or missing timeline: {path}")
            return False

        for raw in data["events"]:
            event = self._parse_event(raw)
            if event:
                self.events.append(event)
            else:
                logger.warning(f"Ignored invalid timeline event: {raw}")
        logger.info(f"Timeline loaded: {len(self.events)} events")
        return True

    @staticmethod
    def _parse_event(raw: Any) -> Optional[TimelineEvent]:
        if not isinstance(raw, dict) or not parse_hhmm(raw.get("at")):
            return None
        if raw.get("emit"):
            return TimelineEvent(at=raw["at"], emit=raw["emit"])
        if raw.get("npc") and raw.get("bubble"):
            return TimelineEvent(at=raw["at"], emit=NPC_BUBBLE, payload={"npc": raw["npc"], "bubble": raw["bubble"]})
        return None

    def reset(self) -> None:
        """Réarme tous les événements (nouvelle partie)."""
        for event in self.events:
            event.fired = False

    def _on_time_reached(self, payload: Dict[str, Any]) -> None:
        time_str = payload.get("time")
        for event in self.events:
            if not event.fired and event.at == time_str:
                event.fired = True
                event_bus.emit(event.emit, {"at": event.at, **event.payload})
                logger.info(f"Timeline event fired at {event.at}: {event.emit}")
