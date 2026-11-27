"""
Scène de gameplay principale pour Office Day.
Gère le jeu complet avec building, ascenseur, tâches, etc.
"""

import logging
from datetime import timedelta
from typing import Optional

import pygame

from src.core.assets import asset_manager
from src.core.camera import Camera
from src.core.ambient_sounds import AmbientSoundManager
from src.core.event_bus import event_bus, NPC_BUBBLE
from src.core.scene_manager import Scene
from src.core.utils import load_json_safe
from src.settings import WIDTH, HEIGHT, DATA_PATH
from src.ui.dialogue import DialogueSystem
from src.ui.overlay import HUD, NotificationManager
from src.ui.speech_bubbles import SpeechBubbleManager
from src.scenes.gameplay_interactions import InteractionController
from src.world.npc_movement import NPCMovementManager
from src.world.world_loader import WorldLoader

logger = logging.getLogger(__name__)


class GameplayScene(Scene):
    """
    Scène de gameplay principale.

    Coordonne tous les systèmes : world, entities, UI, tasks, etc.
    """

    def __init__(self, scene_manager):
        super().__init__(scene_manager)

        # Systèmes principaux
        self.world_loader = WorldLoader()
        self.hud = HUD()
        self.notification_manager = NotificationManager()
        self.dialogue_system = DialogueSystem()
        self.speech_bubbles = SpeechBubbleManager()
        self.camera = Camera(initial_y=0.0, speed=800.0)  # Caméra smooth et rapide pour les changements d'étage
        self.npc_movement_manager = NPCMovementManager()
        self.interactions = InteractionController(self)

        # État du jeu
        self.game_clock = None
        self.building = None
        self.elevator = None
        self.entity_manager = None
        self.task_manager = None
        self.flags = set()
        self._subscriptions = []
        self.audio = None
        self.ambient_sounds = None
        # Statistiques de session (trophées)
        self.elevator_trips = 0
        self.floors_visited = set()
        self.npcs_talked = set()
        self.task_completion_log = []  # (task_id, étage, heure de jeu "HH:MM")

        # Données de localisation
        self.strings = {}

        # Map des PNJ runtime (source unique de vérité)
        self.runtime_npcs = {}  # id -> objet PNJ runtime (celui que déplace NPCMovement)

        logger.info("GameplayScene initialized")

    def enter(self, **kwargs):
        """Démarre une nouvelle partie."""
        super().enter(**kwargs)
        context = self.scene_manager.context
        self.game_clock = context.get("game_clock")
        self.audio = context.get("audio_manager")
        timeline = context.get("timeline")

        # Charger le monde (recrée bâtiment, tâches et joueur)
        if not self._load_world():
            logger.error("Failed to load world, returning to menu")
            self.switch_to("menu")
            return

        self._load_strings()
        self._setup_ui()

        # Remise à zéro de l'état d'une partie précédente
        self.flags.clear()
        self.elevator_trips = 0
        self.floors_visited.clear()
        self.npcs_talked.clear()
        self.task_completion_log.clear()
        self.speech_bubbles.clear()
        if timeline:
            timeline.reset()
        if self.game_clock:
            self.game_clock.reset()
            self.game_clock.start()

        self._subscribe_events()

        # Musique de fond et ambiance du bureau
        if self.audio:
            self.ambient_sounds = AmbientSoundManager(self.audio)
            self.audio.set_music_volume(0.6)
            self.audio.play_music("lobby_time", loop=-1)
            self.audio.play_sound("office_ambiance", volume=0.15, loops=-1)

        # Charger l'étage initial
        if self.building and self.entity_manager:
            player = self.entity_manager.get_player()
            if player:
                initial_floor = player.current_floor
                self.world_loader.change_player_floor(initial_floor)

                # Calculer les limites de la caméra basées sur les étages disponibles
                floor_height = HEIGHT // 3
                all_floors = sorted(self.building.floors.keys())
                floor_count = len(all_floors)
                min_floor = min(all_floors)
                max_floor = max(all_floors)

                # Calculer les limites pour le centrage
                # Étage le plus haut : position minimale (centré en haut)
                min_y = (max_floor - max_floor) * floor_height  # = 0
                # Étage le plus bas : position maximale (centré en bas)
                max_y = (max_floor - min_floor) * floor_height - (HEIGHT - floor_height)
                self.camera.set_bounds(min_y, max_y)

                # Initialiser la caméra centrée sur l'étage initial
                self._update_camera_for_floor(initial_floor)

        # Initialiser le mouvement des NPCs
        self._setup_npc_movement()
        if self.entity_manager and self.entity_manager.get_player():
            self.floors_visited.add(self.entity_manager.get_player().current_floor)

        logger.info("Gameplay started")

    def pause(self):
        """Le menu pause s'ouvre par-dessus : on suspend le son."""
        pygame.mixer.pause()
        pygame.mixer.music.pause()

    def resume(self):
        """Retour de la pause : la partie reprend là où elle en était."""
        pygame.mixer.unpause()
        pygame.mixer.music.unpause()

    def _load_world(self) -> bool:
        """
        Charge tous les systèmes du monde.

        Returns:
            True si le chargement a réussi
        """
        success = self.world_loader.load_world()

        if success:
            # Récupérer les références aux systèmes
            self.building = self.world_loader.get_building()
            self.elevator = self.world_loader.get_elevator()
            self.entity_manager = self.world_loader.get_entity_manager()
            self.task_manager = self.world_loader.get_task_manager()

            logger.info("World systems loaded successfully")
        else:
            logger.error("Failed to load world systems")
            errors = self.world_loader.get_load_errors()
            for error in errors:
                logger.error(f"  - {error}")

        return success

    def _load_strings(self):
        """Charge les chaînes de localisation."""
        try:
            strings_path = DATA_PATH / "strings_fr.json"
            self.strings = load_json_safe(strings_path) or {}
            logger.debug("Localization strings loaded")
        except Exception as e:
            logger.error(f"Error loading strings: {e}")
            self.strings = {}

    def _setup_ui(self):
        """Configure l'interface utilisateur."""
        # Charger les polices
        self.hud.load_fonts()
        self.notification_manager.load_fonts()
        self.dialogue_system.load_fonts()

        # Charger les données de dialogue
        dialogue_path = DATA_PATH / "strings_fr.json"
        self.dialogue_system.load_dialogue_data(dialogue_path)

    def handle_event(self, event):
        """Gère les événements."""
        # Le dialogue a priorité sur tout
        if self.dialogue_system.is_active():
            consumed = self.dialogue_system.handle_event(event)
            if consumed:
                return

        # Gestion des événements HUD (icône tâches, panneau)
        if self.hud.handle_event(event):
            return

        # Gestion des événements globaux
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.scene_manager.push_scene("pause")
                return
            elif event.key == pygame.K_e:
                # Interaction
                if self.entity_manager:
                    player = self.entity_manager.get_player()
                    if player:
                        self._handle_interact(player)
                return
            elif event.key == pygame.K_c:
                # Gestion ascenseur (entrée/sortie)
                if self.entity_manager:
                    player = self.entity_manager.get_player()
                    if player:
                        self._handle_elevator_interaction(player)
                return
            elif event.key == pygame.K_UP:
                # Changer d'étage vers le haut avec la flèche
                if self.entity_manager:
                    player = self.entity_manager.get_player()
                    if player and getattr(player, 'in_elevator', False):
                        # Dans l'ascenseur : changer d'étage
                        self._handle_arrow_floor_change(+1)
                    else:
                        # Pas dans l'ascenseur : mouvement normal
                        pass
                return
            elif event.key == pygame.K_DOWN:
                # Changer d'étage vers le bas avec la flèche
                if self.entity_manager:
                    player = self.entity_manager.get_player()
                    if player and getattr(player, 'in_elevator', False):
                        # Dans l'ascenseur : changer d'étage
                        self._handle_arrow_floor_change(-1)
                    else:
                        # Pas dans l'ascenseur : mouvement normal
                        pass
                return
            elif event.key == pygame.K_LEFT or event.key == pygame.K_RIGHT:
                # Mouvement normal du joueur (pas de sortie d'ascenseur)
                pass
                return

        # Pour l'instant, gérer les entrées directement
        # TODO: Intégrer avec l'InputManager quand disponible
        pass

    def update(self, dt):
        """Met à jour tous les systèmes."""
        # L'horloge n'avance que pendant le gameplay (donc ni en pause ni au menu)
        if self.game_clock:
            self.game_clock.tick(dt)
        if self.ambient_sounds:
            self.ambient_sounds.update(dt)

        # Mettre à jour les systèmes world
        self._update_world_systems(dt)

        # Mettre à jour l'UI
        self._update_ui_systems(dt)

        # Mettre à jour le mouvement des NPCs
        self.npc_movement_manager.update(dt)

        # Générer des conversations aléatoires (seulement pour les NPCs en mouvement)
        if self.entity_manager:
            # Filtrer pour ne prendre que les NPCs en mouvement (pas les NPCs fixes)
            moving_npcs = []
            player = self.entity_manager.get_player()
            if player and hasattr(player, 'current_floor'):
                current_floor = player.current_floor
                for movement in self.npc_movement_manager.npc_movements.values():
                    npc = movement.npc
                    if hasattr(npc, 'current_floor') and npc.current_floor == current_floor:
                        moving_npcs.append(npc)

                if moving_npcs:
                    self.speech_bubbles.add_random_conversation(moving_npcs)

        # Gérer les interactions
        self._handle_interactions()

        # Vérifier les conditions de fin
        self._check_game_end_conditions()

    def _update_camera_for_floor(self, floor_number: int) -> None:
        """
        Met à jour la vue pour centrer l'étage du joueur avec caméra smooth.

        Args:
            floor_number: Numéro d'étage cible
        """
        floor_height = HEIGHT // 3

        if not self.building:
            # Fallback si pas de building
            target_y = floor_number * floor_height
            self.camera.set_target(target_y)
            return

        all_floors = sorted(self.building.floors.keys())
        min_floor = min(all_floors)
        max_floor = max(all_floors)

        # Calculer la position Y de l'étage (inversé)
        floor_y = (max_floor - floor_number) * floor_height

        # Centrer l'étage à l'écran
        # L'étage doit être centré verticalement, donc on soustrait la moitié de l'écran
        target_y = floor_y - (HEIGHT - floor_height) // 2

        # Appliquer les limites pour éviter de sortir des étages
        # Étage le plus haut : centrer en haut
        if floor_number == max_floor:
            target_y = floor_y
        # Étage le plus bas : centrer en bas
        elif floor_number == min_floor:
            target_y = floor_y - (HEIGHT - floor_height)

        # Définir la cible de la caméra pour une transition smooth
        self.camera.set_target(target_y)
        logger.debug(f"Camera centered on floor {floor_number}, y={target_y}")

    def _update_world_systems(self, dt):
        """Met à jour les systèmes du monde."""
        # Mettre à jour la caméra
        self.camera.update(dt)

        # Récupérer les entrées directement de pygame pour l'instant
        keys = pygame.key.get_pressed()
        dx = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
        dy = (keys[pygame.K_DOWN] or keys[pygame.K_s]) - (keys[pygame.K_UP] or keys[pygame.K_w])
        input_vector = (dx, dy)

        # Mettre à jour les entités
        if self.entity_manager:
            self.entity_manager.update(dt, input_vector)

        # Mettre à jour l'ascenseur et ajuster la caméra si nécessaire
        if self.elevator:
            old_floor = self.elevator.current_floor
            self.elevator.update(dt)

            # Si l'ascenseur a changé d'étage, déplacer le joueur s'il est dedans
            if old_floor != self.elevator.current_floor:
                # Si le joueur est dans l'ascenseur, le déplacer aussi
                if self.entity_manager:
                    player = self.entity_manager.get_player()
                    # Vérifier si le joueur est près de l'ascenseur
                    elevator_center_x = 30 + 40
                    if player and abs(player.x - elevator_center_x) < 60:
                        player.current_floor = self.elevator.current_floor
                        logger.info(f"Player moved to floor {self.elevator.current_floor}")

    def _update_ui_systems(self, dt):
        """Met à jour les systèmes d'interface."""
        self.notification_manager.update(dt)
        self.dialogue_system.update(dt)
        self.speech_bubbles.update(dt)

    def _handle_interactions(self):
        """Gère les interactions du joueur."""
        if not self.entity_manager:
            return

        player = self.entity_manager.get_player()
        if not player:
            return

        # Les interactions seront gérées via les événements dans handle_event()
        # pour éviter les appels répétés à chaque frame
        pass

    def _handle_interact(self, player):
        """Touche E : parler au PNJ le plus proche, sinon utiliser l'objet le plus proche."""
        npc = self._find_nearby_runtime_npc(player, max_dist_px=50)
        if npc:
            self.interactions.talk_to_npc(npc, npc.props)
            return

        floor = self.building.get_floor(player.current_floor) if self.building else None
        if floor:
            nearby_object = self._find_nearby_floor_object(player.get_position(), floor.objects)
            if nearby_object:
                self.interactions.use_object(nearby_object)
                return

        self.notification_manager.add_notification("Rien à faire ici.", 2.0)

    def on_task_completed(self, task) -> None:
        """Appelé par InteractionController après chaque tâche terminée."""
        self.notification_manager.add_notification(f"Tâche terminée : {task.title}", 3.0)
        player = self.entity_manager.get_player() if self.entity_manager else None
        floor = player.current_floor if player else None
        time_str = self.game_clock.get_time_str() if self.game_clock else ""
        self.task_completion_log.append((task.id, floor, time_str))

    def _find_nearby_floor_object(self, player_pos, objects_list):
        """
        Trouve un objet proche du joueur dans la liste d'objets de l'étage.

        Args:
            player_pos: Position du joueur (x, y)
            objects_list: Liste des objets de l'étage

        Returns:
            Objet proche ou None
        """
        player_x = player_pos[0]

        # 1) ignorer les "npc" (ils servent de spawner, pas d'objet interactif)
        for obj_data in objects_list:
            if obj_data.get('kind') == 'npc':
                continue
            obj_x = obj_data.get('x', 0)
            if abs(player_x - obj_x) < 50:
                return obj_data
        return None

    def _find_nearby_runtime_npc(self, player, max_dist_px=50):
        """
        Trouve le PNJ runtime le plus proche du joueur sur le même étage.

        Args:
            player: Le joueur
            max_dist_px: Distance maximale en pixels

        Returns:
            PNJ runtime le plus proche ou None
        """
        if not hasattr(self, "runtime_npcs"):
            return None

        floor = player.current_floor
        best = None
        best_d = 1e9

        for npc in self.runtime_npcs.values():
            if getattr(npc, "current_floor", None) != floor:
                continue
            d = abs(player.x - getattr(npc, "x", 0))
            if d < best_d and d <= max_dist_px:
                best = npc
                best_d = d

        return best

    def _handle_elevator_interaction(self, player):
        """
        Gère l'interaction avec l'ascenseur (entrée/sortie).

        Args:
            player: Le joueur
        """
        if not self.elevator or not self.building:
            return

        # Position de l'ascenseur (décalé vers la droite)
        elevator_x = 30 + 40 + 20  # Centre de l'ascenseur (décalé de 20px vers la droite)

        # Vérifier si le joueur est proche de l'ascenseur (zone réduite)
        distance = abs(player.x - elevator_x)
        if distance < 32:  # Zone d'interaction augmentée de 1.2 (27 * 1.2 = 32)
            if not getattr(player, 'in_elevator', False):
                # Faire entrer le joueur dans l'ascenseur
                player.in_elevator = True
                self.play_sound("elevator_door")  # Son de fermeture des portes en entrée
            else:
                # Faire sortir le joueur de l'ascenseur
                player.in_elevator = False
                self.play_sound("elevator_bell")  # Son de cloche en sortie

    def _handle_elevator_call(self, player):
        """
        Gère l'appel de l'ascenseur (méthode legacy, maintenant redirigée).

        Args:
            player: Le joueur
        """
        self._handle_elevator_interaction(player)

    def _handle_floor_selection(self, floor_number):
        """
        Gère la sélection d'étage.

        Args:
            floor_number: Numéro d'étage sélectionné
        """
        if not self.elevator or not self.building:
            return

        if self.building.has_floor(floor_number):
            player = self.entity_manager.get_player()
            if player:
                # Position de l'ascenseur (décalé vers la droite)
                elevator_x = 30 + 40 + 20  # Centre de l'ascenseur (décalé de 20px vers la droite)
                distance = abs(player.x - elevator_x)

                if distance < 32:  # Zone d'interaction augmentée de 1.2 (27 * 1.2 = 32)
                    # Ne nécessite plus que l'ascenseur soit au même étage
                    self._change_player_floor(floor_number)

    def _change_player_floor(self, new_floor):
        """
        Change l'étage du joueur avec transition smooth de la caméra.

        Args:
            new_floor: Nouvel étage
        """
        # Vérifier si c'est vraiment un changement d'étage
        player = self.entity_manager.get_player()
        if player and player.current_floor == new_floor:
            return  # Pas de changement nécessaire

        # Changer l'étage du joueur
        success = self.world_loader.change_player_floor(new_floor)

        # Mettre à jour la caméra pour suivre le nouvel étage
        if success:
            self._update_camera_for_floor(new_floor)
            self.elevator_trips += 1
            self.floors_visited.add(new_floor)
            self.play_sound("elevator_ding")

    def _check_game_end_conditions(self):
        """Vérifie les conditions de fin de jeu."""
        if self.game_clock and self.game_clock.is_deadline():
            logger.info("Game deadline reached, end-of-morning banner then fade then summary")
            screen = pygame.display.get_surface()
            if screen:
                if self.audio:
                    self.audio.stop_music()
                    self.audio.stop_all_sounds()
                    self.audio.play_sound("elevator_ding", volume=0.6)
                self._show_end_of_morning_banner(screen, duration_ms=2000)
                self._fade_out(screen, duration_ms=1200)
            stats = self._gather_session_stats()
            self.switch_to("summary", stats=stats)

    def _show_end_of_morning_banner(self, screen, duration_ms=2000):
        """Affiche un bandeau « Fin de la matinée » par-dessus la scène figée."""
        W, H = screen.get_size()
        background = screen.copy()
        font = asset_manager.get_font("title_font")
        text = font.render("Fin de la matinée !", True, (255, 255, 255))
        banner = pygame.Surface((W, text.get_height() + 40), pygame.SRCALPHA)
        banner.fill((0, 0, 0, 170))
        banner_y = (H - banner.get_height()) // 2
        clock = pygame.time.Clock()
        t0 = pygame.time.get_ticks()
        while pygame.time.get_ticks() - t0 < duration_ms:
            pygame.event.pump()  # Garde la fenêtre réactive pendant la séquence
            screen.blit(background, (0, 0))
            screen.blit(banner, (0, banner_y))
            screen.blit(text, text.get_rect(center=(W // 2, H // 2)))
            pygame.display.flip()
            clock.tick(60)

    def _fade_out(self, screen, duration_ms=1200, color=(0, 0, 0)):
        """Fondu progressif vers une couleur unie."""
        W, H = screen.get_size()
        background = screen.copy()
        overlay = pygame.Surface((W, H))
        overlay.fill(color)
        clock = pygame.time.Clock()
        t0 = pygame.time.get_ticks()
        while True:
            pygame.event.pump()
            t = min(1.0, (pygame.time.get_ticks() - t0) / duration_ms)
            overlay.set_alpha(int(255 * t))
            screen.blit(background, (0, 0))
            screen.blit(overlay, (0, 0))
            pygame.display.flip()
            if t >= 1.0:
                break
            clock.tick(60)

    def draw(self, screen):
        """Dessine la scène."""
        # Fond noir
        screen.fill((0, 0, 0))

        # Dessiner le monde (simplifié pour l'instant)
        self._draw_world(screen)

        # Dessiner l'UI
        self._draw_ui(screen)

        # Debug supprimé - logs console uniquement

    def _draw_world(self, screen):
        """Dessine les éléments du monde avec caméra smooth."""

        if not self.entity_manager or not self.building:
            return

        player = self.entity_manager.get_player()
        if not player:
            return

        # Configuration vue avec caméra smooth
        floor_height = HEIGHT // 3  # Chaque étage prend exactement 1/3 de l'écran
        world_width = WIDTH - 150  # Largeur de la zone de jeu
        world_x = 120  # Position X de début de la zone de jeu

        # Obtenir l'offset de la caméra
        camera_offset_x, camera_offset_y = self.camera.get_offset()

        # Déterminer les étages visibles basés sur l'étage actuel du joueur
        current_floor = player.current_floor
        all_floors = sorted(self.building.floors.keys())

        # Calculer les limites de la zone visible (masquer l'extérieur)
        min_floor = min(all_floors)
        max_floor = max(all_floors)

        # Zone noire au-dessus du premier étage (étage le plus haut)
        first_floor_y = (max_floor - max_floor) * floor_height + camera_offset_y  # = 0 + camera_offset_y
        if first_floor_y > 0:
            pygame.draw.rect(screen, (0, 0, 0), (0, 0, WIDTH, first_floor_y))

        # Zone noire en-dessous du dernier étage (étage le plus bas)
        last_floor_y = (max_floor - min_floor) * floor_height + camera_offset_y
        if last_floor_y + floor_height < HEIGHT:
            pygame.draw.rect(screen, (0, 0, 0), (0, last_floor_y + floor_height, WIDTH, HEIGHT - (last_floor_y + floor_height)))

        # Dessiner tous les étages avec la caméra smooth
        for floor_num in all_floors:
            floor = self.building.get_floor(floor_num)
            if not floor:
                continue

            # Position Y à l'écran avec offset de caméra (inversé pour avoir les étages supérieurs en haut)
            max_floor = max(all_floors)
            world_y = (max_floor - floor_num) * floor_height
            screen_y = world_y + camera_offset_y

            # Culling : ne dessiner que les étages visibles à l'écran
            if screen_y + floor_height < 0 or screen_y > HEIGHT:
                continue

            # 1. Dessiner le sprite d'étage complet (couvre toute la largeur, inclut ascenseur)
            floor_sprite = self._get_floor_sprite(floor_num)
            if floor_sprite:
                # Redimensionner pour couvrir exactement la hauteur d'étage sans espaces
                # Calculer le ratio pour maintenir les proportions
                sprite_ratio = floor_sprite.get_width() / floor_sprite.get_height()
                screen_ratio = WIDTH / floor_height

                # Forcer la hauteur exacte pour éviter les espaces
                scaled_height = floor_height
                scaled_width = int(floor_height * sprite_ratio)

                # Redimensionner le sprite
                floor_scaled = pygame.transform.scale(floor_sprite, (scaled_width, scaled_height))

                # Aligner à gauche (comme l'ascenseur) - la droite peut s'étendre indéfiniment
                x_offset = 0
                screen.blit(floor_scaled, (x_offset, screen_y))
            else:
                # Fallback : fond par défaut
                floor_rect = pygame.Rect(0, screen_y, WIDTH, floor_height)
                color = (240, 240, 240) if floor_num == current_floor else (200, 200, 200)
                pygame.draw.rect(screen, color, floor_rect)

            # Texte d'étage supprimé

            # 2. Dessiner l'ascenseur sur tous les étages visibles
            if self.elevator:
                self._draw_elevator(screen, screen_y, floor_height, floor_num, current_floor)

            # 3. Dessiner les objets de l'étage (nouveau système)
            for obj_data in floor.objects:
                self._draw_floor_object(screen, obj_data, screen_y, floor_height)

            # 4. Dessiner le joueur s'il est sur cet étage et pas dans l'ascenseur
            if floor_num == current_floor and self.entity_manager:
                player = self.entity_manager.get_player()
                if player and not getattr(player, 'in_elevator', False):
                    player_sprite = asset_manager.get_image("player_idle")
                    # Utiliser la taille définie dans le manifest (pas de redimensionnement automatique)
                    # Le sprite est déjà redimensionné par l'AssetManager selon assets_manifest.json
                    player_x = player.x - player_sprite.get_width() // 2
                    # Positionner le joueur au sol avec baseline cohérente
                    # Le joueur est posé sur le plancher de l'étage
                    baseline_y = screen_y + floor_height - 1
                    player_y = baseline_y - player_sprite.get_height()
                    screen.blit(player_sprite, (player_x, player_y))

                    # Ancre pour les bulles (au sommet de la tête, centré)
                    player._bubble_anchor_x = player_x + player_sprite.get_width() // 2
                    player._bubble_anchor_y = player_y

            # 4. Dessiner les objets interactifs legacy (compatibilité) - sur tous les étages
            if self.entity_manager:
                # Objets interactifs legacy
                for obj in self.entity_manager.interactables.values():
                    if getattr(obj, 'current_floor', current_floor) == floor_num:
                        self._draw_legacy_object(screen, obj, screen_y, floor_height)

            # 5. Dessiner les NPCs en mouvement (nouveau système)
            for movement in self.npc_movement_manager.npc_movements.values():
                npc = movement.npc
                if hasattr(npc, 'current_floor') and npc.current_floor == floor_num:
                    # Utiliser le sprite approprié
                    sprite_key = getattr(npc, 'sprite_key', 'npc_generic')
                    npc_sprite = asset_manager.get_image(sprite_key)
                    npc_x = npc.x - npc_sprite.get_width() // 2
                    # Positionner le NPC au sol avec baseline cohérente
                    baseline_y = screen_y + floor_height - 1
                    npc_y = baseline_y - npc_sprite.get_height()
                    screen.blit(npc_sprite, (npc_x, npc_y))

                    # Dessiner le nom du NPC au-dessus de sa tête
                    self._draw_npc_name(screen, npc, npc_x + npc_sprite.get_width() // 2, int(npc_y))

                    # Ancre pour les bulles (au sommet de la tête, centré)
                    npc._bubble_anchor_x = npc_x + npc_sprite.get_width() // 2
                    npc._bubble_anchor_y = npc_y

            # 4b. Dessiner les PNJ FIXES (boss, réception, etc.)
            for npc in getattr(self.npc_movement_manager, "static_npcs", {}).values():
                if hasattr(npc, 'current_floor') and npc.current_floor == floor_num:
                    sprite_key = getattr(npc, 'sprite_key', 'npc_generic')
                    npc_sprite = asset_manager.get_image(sprite_key)
                    npc_x = npc.x - npc_sprite.get_width() // 2
                    baseline_y = screen_y + floor_height - 1
                    npc_y = baseline_y - npc_sprite.get_height()
                    screen.blit(npc_sprite, (npc_x, npc_y))

                    # Dessiner le nom du NPC au-dessus de sa tête
                    self._draw_npc_name(screen, npc, npc_x + npc_sprite.get_width() // 2, int(npc_y))

                    npc._bubble_anchor_x = npc_x + npc_sprite.get_width() // 2
                    npc._bubble_anchor_y = npc_y

            # 5. Dessiner le joueur s'il est sur cet étage
            if floor_num == current_floor and self.entity_manager:
                player = self.entity_manager.get_player()
                if player and not getattr(player, 'in_elevator', False):
                    player_sprite = asset_manager.get_image("player_idle")
                    player_x = player.x - player_sprite.get_width() // 2
                    baseline_y = screen_y + floor_height - 1
                    player_y = baseline_y - player_sprite.get_height()
                    screen.blit(player_sprite, (player_x, player_y))

                    # Ancre pour les bulles (au sommet de la tête, centré)
                    player._bubble_anchor_x = player_x + player_sprite.get_width() // 2
                    player._bubble_anchor_y = player_y

    def _draw_floor_object(self, screen, obj_data: dict, screen_y: int, floor_height: int) -> None:
        """
        Dessine un objet positionné sur un étage.

        Args:
            screen: Surface de rendu
            obj_data: Données de l'objet depuis floors.json
            screen_y: Position Y de l'étage à l'écran
            floor_height: Hauteur d'un étage
        """

        kind = obj_data.get("kind", "unknown")
        # IMPORTANT : ne JAMAIS dessiner les PNJ ici, ils sont rendus par le manager de mouvement
        if kind == "npc":
            return

        obj_x = obj_data.get("x", 0)
        obj_y = obj_data.get("y", 0)
        props = obj_data.get("props", {})

        # Calculer la position à l'écran (objets posés au sol)
        # Les objets sont maintenant positionnés par rapport à la largeur complète de l'écran
        screen_obj_x = obj_x

        # Choisir le sprite selon le kind
        sprite_key = self._get_sprite_key_for_kind(kind, props)
        if sprite_key:
            obj_sprite = asset_manager.get_image(sprite_key)

            # Positionner l'objet au sol avec baseline cohérente
            final_x = screen_obj_x - obj_sprite.get_width() // 2
            baseline_y = screen_y + floor_height - 1

            # Positionnement uniforme selon le type d'objet
            if kind in ["plant", "printer", "desk", "coffee"]:
                # Objets volumineux posés sur le sol
                final_y = baseline_y - obj_sprite.get_height()
            elif kind in ["papers", "water"]:
                # Petits objets posés sur le sol (léger écrasement visuel)
                final_y = baseline_y - obj_sprite.get_height() - 2
            else:
                # Objets par défaut
                final_y = baseline_y - obj_sprite.get_height()

            # Effets spéciaux selon les props
            if kind in ["plant"] and props.get("thirst", 0) > 0.7:
                # Plante assoiffée - teinter en jaune
                tinted_sprite = obj_sprite.copy()
                tinted_sprite.fill((255, 255, 0, 50), special_flags=pygame.BLEND_ADD)
                screen.blit(tinted_sprite, (final_x, final_y))
            elif kind == "printer" and props.get("jammed", False):
                # Imprimante bloquée - teinter en rouge
                tinted_sprite = obj_sprite.copy()
                tinted_sprite.fill((255, 0, 0, 50), special_flags=pygame.BLEND_ADD)
                screen.blit(tinted_sprite, (final_x, final_y))
            else:
                screen.blit(obj_sprite, (final_x, final_y))

            # Ancre pour les bulles (au sommet de l'objet)
            obj_data['_bubble_anchor_x'] = final_x + obj_sprite.get_width() // 2
            obj_data['_bubble_anchor_y'] = final_y

            # Debug visuel désactivé pour le joueur
            # pygame.draw.circle(screen, (255, 0, 0, 50), (int(screen_obj_x), int(final_y + obj_sprite.get_height()//2)), 50, 2)

    def _get_floor_sprite(self, floor_num: int):
        """
        Récupère le sprite d'étage pour un numéro d'étage donné.

        Args:
            floor_num: Numéro d'étage

        Returns:
            Surface du sprite d'étage ou None si non trouvé
        """

        # Utiliser le nouveau sprite d'étage complet qui inclut l'ascenseur
        try:
            # Utiliser get_background pour les sprites d'étage
            if hasattr(asset_manager, 'get_background'):
                return asset_manager.get_background("floor_complete")
            else:
                return asset_manager.get_image("floor_complete")
        except:
            pass

        # Fallback vers le sprite par défaut
        try:
            if hasattr(asset_manager, 'get_background'):
                return asset_manager.get_background("floor_default")
            else:
                return asset_manager.get_image("floor_default")
        except:
            return None

    def _get_sprite_key_for_kind(self, kind: str, props: Optional[dict] = None) -> str:
        """
        Retourne la clé de sprite pour un type d'objet donné.

        Args:
            kind: Type d'objet (plant, papers, npc, etc.)
            props: Propriétés de l'objet (peut contenir sprite_key)

        Returns:
            Clé de sprite dans le manifest
        """
        # Si c'est un NPC et qu'il a un sprite_key spécifique, l'utiliser
        if kind == "npc" and props and "sprite_key" in props:
            return props["sprite_key"]

        sprite_mapping = {
            "plant": "interactable_plant",
            "papers": "interactable_papers",
            "printer": "interactable_printer",
            "npc": "npc_generic",
            "coffee": "coffee",
            "water": "water",
            "receptionist": "receptionist",
            "desk": "desk",
            "reception": "interactable_printer",  # Fallback
            "decoration": "interactable_plant",  # Fallback
            "lightbulb": "interactable_papers",  # Fallback
            "filing_cabinet": "interactable_printer",  # Fallback
            "server": "interactable_printer",  # Fallback
            "presentation": "interactable_papers",  # Fallback
            "phone": "interactable_papers",  # Fallback
            "boxes": "interactable_papers",  # Fallback
        }
        return sprite_mapping.get(kind, "interactable_plant")

    def _draw_legacy_object(self, screen, obj, screen_y: int, floor_height: int) -> None:
        """
        Dessine un objet du système legacy pour compatibilité.

        Args:
            screen: Surface de rendu
            obj: Objet legacy
            screen_y: Position Y de l'étage à l'écran
            floor_height: Hauteur d'un étage
        """

        # Choisir le bon sprite selon le type d'objet
        if obj.type == "plant":
            obj_sprite = asset_manager.get_image("interactable_plant")
        elif obj.type == "papers":
            obj_sprite = asset_manager.get_image("interactable_papers")
        elif obj.type == "printer":
            obj_sprite = asset_manager.get_image("interactable_printer")
        else:
            obj_sprite = asset_manager.get_image("interactable_plant")

        # Griser si déjà interagi
        if obj.interacted:
            gray_sprite = obj_sprite.copy()
            gray_sprite.fill((128, 128, 128, 128), special_flags=pygame.BLEND_MULT)
            obj_sprite = gray_sprite

        obj_x = obj.x - obj_sprite.get_width() // 2
        obj_y = screen_y + floor_height - obj_sprite.get_height() - 10
        screen.blit(obj_sprite, (obj_x, obj_y))

    def _draw_ui(self, screen):
        """Dessine l'interface utilisateur."""
        # HUD principal
        if self.game_clock and self.task_manager:
            current_time = self.game_clock.get_time_str()
            progress = self.game_clock.get_progress()

            self.hud.draw_clock(screen, current_time, progress)

            # Tâches
            available_tasks = self.task_manager.get_available_tasks()
            task_statuses = {task.id: self.task_manager.get_task_status(task.id)
                           for task in self.task_manager.tasks.values()}
            self.hud.draw_tasks(screen, available_tasks, task_statuses)

            # Indicateur d'étage
            if self.entity_manager:
                player = self.entity_manager.get_player()
                if player and self.building:
                    floor = self.building.get_floor(player.current_floor)
                    floor_name = floor.name if floor else ""
                    self.hud.draw_floor_indicator(screen, player.current_floor, floor_name)

        # Indication d'interaction
        self._update_interaction_hint()
        self.hud.draw_interaction_hint(screen)

        # Notifications
        self.notification_manager.draw(screen)

        # Dialogue
        self.dialogue_system.draw(screen)

        # Bulles de conversation
        self.speech_bubbles.draw(screen)

    def _gather_session_stats(self) -> dict:
        """Statistiques de fin de partie, pour l'écran de résumé et les trophées (voir src/world/trophies.py)."""
        stats = {
            "tasks": self.task_manager.get_stats() if self.task_manager else {},
            "session": {
                "elevator_trips": self.elevator_trips,
                "floors_visited": len(self.floors_visited),
                "total_floors": len(self.building.floors) if self.building else 0,
                "npcs_talked": len(self.npcs_talked),
                "total_npcs": len(self.runtime_npcs),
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

    def _update_interaction_hint(self):
        """Met à jour l'indication d'interaction."""
        if not self.entity_manager:
            self.hud.hide_interaction_hint()
            return

        player = self.entity_manager.get_player()
        if not player:
            self.hud.hide_interaction_hint()
            return

        player_pos = player.get_position()
        current_floor = player.current_floor

        # D'abord PNJ runtime
        npc = self._find_nearby_runtime_npc(player, max_dist_px=50)
        if npc:
            name = getattr(npc, "name", "Personne")
            self.hud.show_interaction_hint(f"E : Parler à {name}")
            return

        # Sinon objets d'étage (déjà filtrés)
        if self.building:
            floor = self.building.get_floor(current_floor)
            if floor:
                nearby_object = self._find_nearby_floor_object(player_pos, floor.objects)
                if nearby_object:
                    kind = nearby_object.get('kind', 'objet')
                    action_names = {
                        "plant": "Arroser",
                        "papers": "Ranger",
                        "printer": "Utiliser",
                        "reception": "Utiliser"
                    }
                    action = action_names.get(kind, "Examiner")
                    self.hud.show_interaction_hint(f"E : {action} {kind}")
                    return

        # Fallback vers le système legacy
        nearby_npcs = self.entity_manager.get_nearby_npcs(player_pos)
        nearby_objects = self.entity_manager.get_nearby_interactables(player_pos)

        if nearby_npcs:
            npc = nearby_npcs[0]
            self.hud.show_interaction_hint(f"E : Parler à {npc.name}")
        elif nearby_objects:
            obj = nearby_objects[0]
            self.hud.show_interaction_hint(f"E : Utiliser {obj.type}")
        else:
            # Vérifier si proche de l'ascenseur
            if self.elevator:
                elevator_x = 30 + 40 + 20  # Centre de l'ascenseur (décalé de 20px vers la droite)
                distance = abs(player.x - elevator_x)
                if distance < 32:  # Zone d'interaction augmentée de 1.2 (27 * 1.2 = 32)
                    if getattr(player, 'in_elevator', False):
                        # Dans l'ascenseur : contrôles verticaux
                        self.hud.show_interaction_hint("^/v : Changer d'étage | C : Sortir")
                    else:
                        # Pas dans l'ascenseur : entrer
                        self.hud.show_interaction_hint("C : Entrer dans l'ascenseur")
                else:
                    self.hud.hide_interaction_hint()

    def _handle_arrow_floor_change(self, direction: int) -> None:
        """
        Change d'un étage dans la direction donnée si le joueur est près de l'ascenseur.

        Args:
            direction: +1 pour monter, -1 pour descendre
        """
        if not self.building or not self.entity_manager:
            return
        player = self.entity_manager.get_player()
        if not player:
            return
        # Vérifier que le joueur est dans l'ascenseur
        if not getattr(player, 'in_elevator', False):
            return

        # Calculer nouvel étage borné aux étages existants
        current = player.current_floor
        all_floors = self.building.get_all_floors()
        if not all_floors:
            return

        # Debug : afficher les étages disponibles
        logger.debug(f"Available floors: {all_floors}, current: {current}")
        if current not in all_floors:
            current = all_floors[0]
        try:
            idx = all_floors.index(current)
        except ValueError:
            idx = 0
        new_idx = max(0, min(len(all_floors) - 1, idx + (1 if direction > 0 else -1)))
        new_floor = all_floors[new_idx]

        if new_floor != current:
            self._change_player_floor(new_floor)


    def exit(self):
        """Fin de partie (retour au menu ou résumé)."""
        super().exit()
        for event_type, handler in self._subscriptions:
            event_bus.unsubscribe(event_type, handler)
        self._subscriptions.clear()
        if self.audio:
            self.audio.stop_music()
            self.audio.stop_all_sounds()
        logger.info("Exited GameplayScene")

    def play_sound(self, sound_id: str) -> None:
        if self.audio:
            self.audio.play_sound(sound_id)

    def _subscribe(self, event_type: str, handler) -> None:
        event_bus.subscribe(event_type, handler)
        self._subscriptions.append((event_type, handler))

    def _subscribe_events(self) -> None:
        if self.game_clock and self.audio:
            # Musique de tension 2 minutes avant la fin
            switch_time = (self.game_clock.end_time - timedelta(minutes=2)).strftime("%H:%M")
            self._subscribe(f"TIME_REACHED:{switch_time}", lambda _payload: self.audio.play_music("anxiety", loop=-1))
        self._subscribe(NPC_BUBBLE, self._on_npc_bubble)

    def _on_npc_bubble(self, payload: dict) -> None:
        """Bulle d'ambiance programmée dans timeline.json."""
        npc = self.runtime_npcs.get(payload.get("npc"))
        if npc:
            self.speech_bubbles.speak_from_dict(self.strings, ["dialogues", payload.get("bubble")], npc, color=(200, 200, 255))

    def _setup_npc_movement(self) -> None:
        """Configure le mouvement des NPCs."""
        self.runtime_npcs.clear()
        if not self.building:
            return

        # Largeur jouable (paramètre de NPCMovement)
        floor_width = WIDTH

        for floor_num, floor in self.building.floors.items():
            for obj in floor.objects:
                if obj.get("kind") == "npc":
                    props = obj.get("props", {})
                    npc_id = props.get("npc_id", obj.get("id"))
                    if not npc_id:
                        continue

                    # Crée un petit objet PNJ runtime
                    npc = type("RuntimeNPC", (), {})()
                    npc.id = npc_id
                    npc.name = props.get("name", "NPC")
                    npc.x = float(obj.get("x", 200))
                    npc.y = 0.0  # on ne s'en sert pas, on blitte sur baseline
                    npc.current_floor = floor_num
                    npc.sprite_key = props.get("sprite_key", "npc_generic")
                    npc.props = props

                    # Enregistre
                    self.runtime_npcs[npc_id] = npc

                    # Active le mouvement
                    self.npc_movement_manager.add_npc(npc, floor_width=floor_width)

        logger.info("NPC movement system configured")

    def _draw_elevator(self, screen, screen_y: int, floor_height: int, floor_num: int, current_floor: int) -> None:
        """
        Dessine l'ascenseur sur tous les étages visibles.
        L'ascenseur s'ouvre seulement sur l'étage actuel du joueur.

        Args:
            screen: Surface de rendu
            screen_y: Position Y de l'étage à l'écran
            floor_height: Hauteur d'un étage
            floor_num: Numéro de l'étage en cours de rendu
            current_floor: Étage actuel du joueur
        """

        if not self.entity_manager or not self.elevator:
            return

        player = self.entity_manager.get_player()
        if not player:
            return

        # Position de l'ascenseur (décalé vers la droite)
        elevator_x = 30 + 40 + 20  # Centre de l'ascenseur (décalé de 20px vers la droite)

        # Déterminer l'état de l'ascenseur
        is_near_elevator = False
        is_player_in_elevator = getattr(player, 'in_elevator', False)

        # Choisir le sprite selon l'état du joueur et la proximité
        if floor_num == current_floor:
            # Seulement sur l'étage actuel du joueur
            if is_player_in_elevator:
                # Le joueur est dans l'ascenseur : utiliser le sprite "utilisé"
                elevator_sprite = asset_manager.get_image("elevator_used")
            else:
                # Vérifier si le joueur est proche de l'ascenseur
                distance = abs(player.x - elevator_x)
                is_near_elevator = distance < 32  # Zone de détection augmentée de 1.2 (27 * 1.2 = 32)

                if is_near_elevator:
                    # Le joueur est proche mais pas dans l'ascenseur : ouvert
                    elevator_sprite = asset_manager.get_image("elevator_open")
                else:
                    # Le joueur n'est pas proche : fermé
                    elevator_sprite = asset_manager.get_image("elevator_close")
        else:
            # Sur les autres étages : toujours fermé
            elevator_sprite = asset_manager.get_image("elevator_close")

        # Redimensionner l'ascenseur pour s'adapter exactement à la hauteur de l'étage
        # Conserver les proportions originales
        original_height = elevator_sprite.get_height()
        original_width = elevator_sprite.get_width()

        # Calculer la nouvelle largeur en gardant les proportions
        aspect_ratio = original_width / original_height
        new_height = floor_height
        new_width = int(new_height * aspect_ratio)

        # Redimensionner le sprite
        elevator_scaled = pygame.transform.scale(elevator_sprite, (new_width, new_height))

        # Positionner l'ascenseur au sol (hauteur complète de l'étage)
        elevator_y = screen_y

        # Dessiner l'ascenseur centré horizontalement sur sa position
        screen.blit(elevator_scaled, (elevator_x - new_width // 2, elevator_y))

    def _draw_npc_name(self, screen, npc, center_x: int, top_y: int) -> None:
        """
        Dessine le nom du NPC au-dessus de sa tête.

        Args:
            screen: Surface de rendu
            npc: Objet NPC
            center_x: Position X centrée du NPC
            top_y: Position Y du sommet du NPC
        """
        # Récupérer le nom du NPC
        npc_name = getattr(npc, 'name', 'Inconnu')

        # Utiliser la police UI pour le nom
        font = asset_manager.get_font("ui_font")
        if not font:
            return

        # Créer le texte du nom
        name_surface = font.render(npc_name, True, (255, 255, 255))  # Blanc

        # Position du nom (centré au-dessus de la tête)
        name_x = center_x - name_surface.get_width() // 2
        name_y = top_y - name_surface.get_height() - 5  # 5px au-dessus de la tête

        # Dessiner un fond semi-transparent pour le nom
        padding = 4
        bg_rect = pygame.Rect(
            name_x - padding,
            name_y - padding,
            name_surface.get_width() + padding * 2,
            name_surface.get_height() + padding * 2
        )

        # Fond noir semi-transparent
        bg_surface = pygame.Surface((bg_rect.width, bg_rect.height))
        bg_surface.set_alpha(128)
        bg_surface.fill((0, 0, 0))
        screen.blit(bg_surface, (bg_rect.x, bg_rect.y))

        # Dessiner le nom
        screen.blit(name_surface, (name_x, name_y))