"""
Gestionnaire audio : effets sonores et musique.

Les sons et leurs volumes viennent du manifest via AssetManager, qui met en cache
les pygame.mixer.Sound. Ce module ne fait qu'appliquer les volumes et piloter la musique.
"""

import logging
from typing import Optional

import pygame

from src.core.assets import AssetManager
from src.core.utils import clamp

logger = logging.getLogger(__name__)


class AudioManager:
    """Joue les effets sonores et la musique de fond."""

    def __init__(self, asset_manager: AssetManager):
        self.asset_manager = asset_manager
        self.music_playing: Optional[str] = None
        self.master_volume = 0.7
        self.music_volume = 0.3

    def play_sound(self, sound_id: str, volume: Optional[float] = None, loops: int = 0) -> bool:
        """
        Joue un effet sonore du manifest (section audio.sfx).

        Args:
            sound_id: Clé du son dans le manifest
            volume: Facteur de volume pour cette lecture (multiplié par celui du manifest)
            loops: Nombre de répétitions (-1 pour boucler indéfiniment)
        """
        sound = self.asset_manager.get_sound(sound_id)
        if sound is None:
            logger.warning(f"Sound not found: {sound_id}")
            return False
        channel = sound.play(loops=loops)
        if channel and volume is not None:
            channel.set_volume(clamp(volume, 0.0, 1.0))
        return True

    def stop_all_sounds(self) -> None:
        """Coupe tous les effets sonores en cours (pas la musique)."""
        pygame.mixer.stop()

    def play_music(self, music_id: str, loop: int = -1) -> bool:
        """Joue une musique de fond du manifest (section audio.music)."""
        music_path = self.asset_manager.get_music_path(music_id)
        if not music_path:
            logger.warning(f"Music not found: {music_id}")
            return False

        audio_section = self.asset_manager.get_manifest_section("audio") or {}
        meta_volume = float((audio_section.get("music") or {}).get(music_id, {}).get("volume", 1.0))
        try:
            pygame.mixer.music.load(music_path)
            pygame.mixer.music.set_volume(clamp(meta_volume * self.music_volume * self.master_volume, 0.0, 1.0))
            pygame.mixer.music.play(loop)
        except pygame.error as e:
            logger.error(f"Error playing music {music_id}: {e}")
            return False
        self.music_playing = music_id
        logger.info(f"Playing music: {music_id}")
        return True

    def stop_music(self) -> None:
        pygame.mixer.music.stop()
        self.music_playing = None

    def set_music_volume(self, volume: float) -> None:
        self.music_volume = clamp(volume, 0.0, 1.0)
        if self.music_playing:
            pygame.mixer.music.set_volume(self.music_volume * self.master_volume)
