"""
Sons d'ambiance aléatoires du bureau (téléphone, clavier, café).

Chaque son a un délai avant sa première lecture puis un intervalle entre deux lectures,
tous deux tirés au hasard dans une plage (en secondes réelles).
"""

import logging
import random
from dataclasses import dataclass
from typing import List, Tuple

from src.core.audio_manager import AudioManager

logger = logging.getLogger(__name__)


@dataclass
class AmbientSound:
    sound_id: str
    first_delay: Tuple[float, float]
    interval: Tuple[float, float]
    timer: float = 0.0


def _default_sounds() -> List[AmbientSound]:
    return [
        AmbientSound("phone_ring", first_delay=(60.0, 120.0), interval=(60.0, 180.0)),
        AmbientSound("phone_pickup", first_delay=(30.0, 60.0), interval=(45.0, 120.0)),
        AmbientSound("keyboard_typing", first_delay=(15.0, 30.0), interval=(20.0, 60.0)),
        AmbientSound("coffee_sip", first_delay=(60.0, 120.0), interval=(60.0, 180.0)),
    ]


class AmbientSoundManager:
    """Joue les sons d'ambiance à intervalles aléatoires pendant le gameplay."""

    def __init__(self, audio_manager: AudioManager):
        self.audio_manager = audio_manager
        self.sounds = _default_sounds()
        self.reset()

    def reset(self) -> None:
        """Réarme les délais initiaux (nouvelle partie)."""
        for sound in self.sounds:
            sound.timer = random.uniform(*sound.first_delay)

    def update(self, dt: float) -> None:
        for sound in self.sounds:
            sound.timer -= dt
            if sound.timer <= 0:
                self.audio_manager.play_sound(sound.sound_id)
                sound.timer = random.uniform(*sound.interval)
