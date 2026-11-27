"""
Bus d'événements minimal pour découpler l'horloge, la timeline et les scènes.
"""

import logging
from typing import Any, Callable, Dict, List

logger = logging.getLogger(__name__)

Handler = Callable[[Dict[str, Any]], None]


class EventBus:
    def __init__(self) -> None:
        self._subscribers: Dict[str, List[Handler]] = {}

    def subscribe(self, event_type: str, handler: Handler) -> None:
        self._subscribers.setdefault(event_type, []).append(handler)

    def unsubscribe(self, event_type: str, handler: Handler) -> None:
        handlers = self._subscribers.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)

    def emit(self, event_type: str, payload: Dict[str, Any] | None = None) -> None:
        # Copie de la liste : un handler peut se désabonner pendant l'émission
        for handler in list(self._subscribers.get(event_type, [])):
            try:
                handler(payload or {})
            except Exception:
                # Une erreur de handler ne doit pas casser la boucle, mais doit se voir
                logger.exception(f"Error in handler for event {event_type}")


event_bus = EventBus()

# Événements standards
TIME_REACHED = "TIME_REACHED"      # payload: {"time": "HH:MM"}
NPC_BUBBLE = "NPC_BUBBLE"          # payload: {"npc": id, "bubble": clé de dialogue}
