"""
Scène de gameplay : une matinée au bureau, de START_TIME à END_TIME.

La scène orchestre ; le détail est délégué :
- world_loader     : crée le bâtiment, les tâches, le joueur et les PNJ
- interactions     : touche E (PNJ, objets, quêtes)
- world_renderer   : dessin des étages
- HUD / bulles / notifications : interface
"""

import logging
from datetime import timedelta
from typing import Optional

import pygame

from src.core.ambient_sounds import AmbientSoundManager
from src.core.assets import asset_manager
from src.core.camera import Camera
from src.core.event_bus import NPC_BUBBLE, event_bus
from src.core.scene_manager import Scene
from src.core.utils import load_json_safe
from src.scenes.gameplay_interactions import InteractionController
from src.scenes.world_renderer import WorldRenderer
from src.settings import DATA_PATH, WIDTH
from src.ui.overlay import HUD, NotificationManager
from src.ui.speech_bubbles import SpeechBubbleManager
from src.world.geometry import INTERACT_REACH, camera_max_y, camera_target_for_floor, is_near_elevator
from src.world.npc_movement import NPCMovementManager
from src.world.world_loader import load_world

logger = logging.getLogger(__name__)

# Fin de matinée : bandeau puis fondu au noir, avant l'écran de résumé (secondes)
END_BANNER_DURATION = 2.0
END_FADE_DURATION = 1.2

# Verbe affiché dans l'indice « E : ... » selon le type d'objet
ACTION_VERBS = {"plant": "Arroser", "papers": "Ranger", "printer": "Utiliser", "reception": "Utiliser"}


class GameplayScene(Scene):
    def __init__(self, scene_manager):
        super().__init__(scene_manager)
        self.hud = HUD()
        self.notification_manager = NotificationManager()
        self.speech_bubbles = SpeechBubbleManager()
        self.camera = Camera(initial_y=0.0, speed=800.0)
        self.npc_movement = NPCMovementManager()
        self.interactions = InteractionController(self)
        self.renderer = WorldRenderer()

        # Systèmes partagés (fournis par Game via scene_manager.context)
        self.game_clock = None
        self.audio = None
        self.ambient_sounds: Optional[AmbientSoundManager] = None

        # État de la partie
        self.building = None
        self.task_manager = None
        self.player = None
        self.npcs = {}
        self.flags = set()
        self.strings = {}
        self._subscriptions = []
        self._ending_elapsed: Optional[float] = None  # None tant que la matinée n'est pas finie

        # Statistiques de session (trophées)
        self.elevator_trips = 0
        self.floors_visited = set()
        self.npcs_talked = set()
        self.task_completion_log = []  # (task_id, étage, heure de jeu "HH:MM")

    # ------------------------------------------------------------------ cycle de vie
    def enter(self, **kwargs):
        """Démarre une nouvelle partie."""
        super().enter(**kwargs)
        context = self.scene_manager.context
        self.game_clock = context.get("game_clock")
        self.audio = context.get("audio_manager")

        world = load_world()
        if world is None:
            logger.error("Failed to load world, returning to menu")
            self.switch_to("menu")
            return
        self.building, self.task_manager = world.building, world.task_manager
        self.player, self.npcs = world.player, world.npcs
        self.npc_movement.setup(self.npcs, floor_width=WIDTH)
        self.strings = load_json_safe(DATA_PATH / "strings_fr.json") or {}

        self.flags.clear()
        self.elevator_trips = 0
        self.floors_visited = {self.player.current_floor}
        self.npcs_talked.clear()
        self.task_completion_log.clear()
        self.speech_bubbles.clear()
        self._ending_elapsed = None

        self.hud.load_fonts()
        self.notification_manager.load_fonts()
        self.camera.set_bounds(0, camera_max_y(self.building.bottom_floor, self.building.top_floor))
        self.camera.jump_to(self._camera_target(self.player.current_floor))

        timeline = context.get("timeline")
        if timeline:
            timeline.reset()
        if self.game_clock:
            self.game_clock.reset()
            self.game_clock.start()
        self._subscribe_events()

        if self.audio:
            self.ambient_sounds = AmbientSoundManager(self.audio)
            self.audio.set_music_volume(0.6)
            self.audio.play_music("lobby_time", loop=-1)
            self.audio.play_sound("office_ambiance", volume=0.15, loops=-1)
        logger.info("Gameplay started")

    def exit(self):
        """Fin de partie (retour au menu ou résumé)."""
        super().exit()
        for event_type, handler in self._subscriptions:
            event_bus.unsubscribe(event_type, handler)
        self._subscriptions.clear()
        if self.audio:
            self.audio.stop_music()
            self.audio.stop_all_sounds()

    def pause(self):
        """Le menu pause s'ouvre par-dessus : on suspend le son."""
        pygame.mixer.pause()
        pygame.mixer.music.pause()

    def resume(self):
        """Retour de la pause : la partie reprend là où elle en était."""
        pygame.mixer.unpause()
        pygame.mixer.music.unpause()

    def _subscribe(self, event_type: str, handler) -> None:
        event_bus.subscribe(event_type, handler)
        self._subscriptions.append((event_type, handler))

    def _subscribe_events(self) -> None:
        if self.game_clock and self.audio:
            # Musique de tension pour les deux dernières minutes
            switch_time = (self.game_clock.end_time - timedelta(minutes=2)).strftime("%H:%M")
            self._subscribe(f"TIME_REACHED:{switch_time}", lambda _payload: self.audio.play_music("anxiety", loop=-1))
        self._subscribe(NPC_BUBBLE, self._on_npc_bubble)

    def _on_npc_bubble(self, payload: dict) -> None:
        """Bulle d'ambiance programmée dans timeline.json."""
        npc = self.npcs.get(payload.get("npc"))
        if npc:
            self.speech_bubbles.speak_from_dict(self.strings, ["dialogues", payload.get("bubble")], npc,
                                                color=(200, 200, 255))

    # ------------------------------------------------------------------ entrées
    def handle_event(self, event):
        if self._ending_elapsed is not None or self.player is None:
            return
        if self.hud.handle_event(event):
            return
        if event.type != pygame.KEYDOWN:
            return

        if event.key == pygame.K_ESCAPE:
            self.scene_manager.push_scene("pause")
        elif event.key == pygame.K_e:
            self._interact()
        elif event.key == pygame.K_c:
            self._toggle_elevator()
        elif event.key == pygame.K_UP and self.player.in_elevator:
            self._ride_elevator(+1)
        elif event.key == pygame.K_DOWN and self.player.in_elevator:
            self._ride_elevator(-1)

    def _nearby_npc(self):
        candidates = [npc for npc in self.npcs.values()
                      if npc.current_floor == self.player.current_floor
                      and abs(npc.x - self.player.x) <= INTERACT_REACH]
        return min(candidates, key=lambda npc: abs(npc.x - self.player.x), default=None)

    def _nearby_object(self):
        floor = self.building.get_floor(self.player.current_floor)
        if not floor:
            return None
        return next((obj for obj in floor.items if abs(self.player.x - obj.get("x", 0)) < INTERACT_REACH), None)

    def _interact(self) -> None:
        """Touche E : parler au PNJ le plus proche, sinon utiliser l'objet le plus proche."""
        npc = self._nearby_npc()
        if npc:
            self.interactions.talk_to_npc(npc, npc.props)
            return
        obj = self._nearby_object()
        if obj:
            self.interactions.use_object(obj)
            return
        self.notification_manager.add_notification("Rien à faire ici.", 2.0)

    # ------------------------------------------------------------------ ascenseur
    def _toggle_elevator(self) -> None:
        """Touche C devant l'ascenseur : entrer ou sortir."""
        if not is_near_elevator(self.player.x):
            return
        self.player.in_elevator = not self.player.in_elevator
        self.play_sound("elevator_door" if self.player.in_elevator else "elevator_bell")

    def _ride_elevator(self, direction: int) -> None:
        """Flèches dans l'ascenseur : monter ou descendre d'un étage."""
        floors = self.building.get_all_floors()
        index = floors.index(self.player.current_floor) + direction
        if 0 <= index < len(floors):
            self._go_to_floor(floors[index])

    def _go_to_floor(self, floor: int) -> None:
        if floor == self.player.current_floor or not self.building.has_floor(floor):
            return
        self.player.current_floor = floor
        self.camera.set_target(self._camera_target(floor))
        self.elevator_trips += 1
        self.floors_visited.add(floor)
        self.play_sound("elevator_ding")

    def _camera_target(self, floor: int) -> float:
        return camera_target_for_floor(floor, self.building.bottom_floor, self.building.top_floor)

    # ------------------------------------------------------------------ appelés par InteractionController
    def on_task_completed(self, task) -> None:
        self.notification_manager.add_notification(f"Tâche terminée : {task.title}", 3.0)
        time_str = self.game_clock.get_time_str() if self.game_clock else ""
        self.task_completion_log.append((task.id, self.player.current_floor, time_str))

    def play_sound(self, sound_id: str) -> None:
        if self.audio:
            self.audio.play_sound(sound_id)

    # ------------------------------------------------------------------ mise à jour
    def update(self, dt):
        if self.player is None:
            return
        if self._ending_elapsed is not None:
            self._update_ending(dt)
            return

        # L'horloge n'avance que pendant le gameplay (donc ni en pause ni au menu)
        if self.game_clock:
            self.game_clock.tick(dt)
            if self.game_clock.is_deadline():
                self._start_ending()
                return
        if self.ambient_sounds:
            self.ambient_sounds.update(dt)

        keys = pygame.key.get_pressed()
        direction = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
        self.player.update(dt, direction)
        self.camera.update(dt)
        self.npc_movement.update(dt)

        self.notification_manager.update(dt)
        self.speech_bubbles.update(dt)
        self.speech_bubbles.add_random_conversation(self.npc_movement.moving_npcs_on(self.player.current_floor))

    def _start_ending(self) -> None:
        logger.info("Deadline reached: end-of-morning sequence")
        self._ending_elapsed = 0.0
        if self.audio:
            self.audio.stop_music()
            self.audio.stop_all_sounds()
            self.audio.play_sound("elevator_ding", volume=0.6)

    def _update_ending(self, dt: float) -> None:
        self._ending_elapsed += dt
        if self._ending_elapsed >= END_BANNER_DURATION + END_FADE_DURATION:
            self.switch_to("summary", stats=self._gather_session_stats())

    def _gather_session_stats(self) -> dict:
        """Statistiques de fin de partie, pour le résumé et les trophées (voir src/world/trophies.py)."""
        stats = {
            "tasks": self.task_manager.get_stats(),
            "session": {
                "elevator_trips": self.elevator_trips,
                "floors_visited": len(self.floors_visited),
                "total_floors": len(self.building.floors),
                "npcs_talked": len(self.npcs_talked),
                "total_npcs": len(self.npcs),
                "completion_log": list(self.task_completion_log),
            },
        }
        if self.game_clock:
            stats["time"] = {
                "current": self.game_clock.get_time_str(),
                "elapsed_real_seconds": self.game_clock.get_elapsed_real_time(),
                "end_time": self.game_clock.end_time.strftime("%H:%M"),
            }
        return stats

    # ------------------------------------------------------------------ rendu
    def draw(self, screen):
        screen.fill((0, 0, 0))
        if self.player is None:
            return
        self.renderer.draw(screen, self.building, self.player, self.npcs.values(), self.camera.y)
        self._draw_ui(screen)
        if self._ending_elapsed is not None:
            self._draw_ending(screen)

    def _draw_ui(self, screen) -> None:
        if self.game_clock:
            self.hud.draw_clock(screen, self.game_clock.get_time_str(), self.game_clock.get_progress())
        statuses = {task_id: self.task_manager.get_task_status(task_id) for task_id in self.task_manager.tasks}
        self.hud.draw_tasks(screen, self.task_manager.get_available_tasks(), statuses)
        floor = self.building.get_floor(self.player.current_floor)
        self.hud.draw_floor_indicator(screen, self.player.current_floor, floor.name if floor else "")

        self._update_interaction_hint()
        self.hud.draw_interaction_hint(screen)
        self.notification_manager.draw(screen)
        self.speech_bubbles.draw(screen)

    def _update_interaction_hint(self) -> None:
        npc = self._nearby_npc()
        obj = self._nearby_object() if not npc else None
        if npc:
            self.hud.show_interaction_hint(f"E : Parler à {npc.name}")
        elif obj:
            kind = obj.get("kind", "objet")
            self.hud.show_interaction_hint(f"E : {ACTION_VERBS.get(kind, 'Examiner')} {kind}")
        elif self.player.in_elevator:
            self.hud.show_interaction_hint("^/v : Changer d'étage | C : Sortir")
        elif is_near_elevator(self.player.x):
            self.hud.show_interaction_hint("C : Entrer dans l'ascenseur")
        else:
            self.hud.hide_interaction_hint()

    def _draw_ending(self, screen) -> None:
        """Bandeau « Fin de la matinée ! » puis fondu au noir."""
        width, height = screen.get_size()
        text = asset_manager.get_font("title_font").render("Fin de la matinée !", True, (255, 255, 255))
        banner = pygame.Surface((width, text.get_height() + 40), pygame.SRCALPHA)
        banner.fill((0, 0, 0, 170))
        screen.blit(banner, (0, (height - banner.get_height()) // 2))
        screen.blit(text, text.get_rect(center=(width // 2, height // 2)))

        fade = (self._ending_elapsed - END_BANNER_DURATION) / END_FADE_DURATION
        if fade > 0:
            overlay = pygame.Surface((width, height))
            overlay.set_alpha(int(255 * min(1.0, fade)))
            screen.blit(overlay, (0, 0))
