"""
Système de caméra avec lissage pour Office Day.
Gère le défilement fluide lors des déplacements d'étage.
"""

import logging
from typing import Tuple

logger = logging.getLogger(__name__)


class Camera:
    """
    Caméra verticale avec lissage pour le défilement d'étages.
    
    Gère l'interpolation fluide entre les positions pour éviter
    l'effet de "rester sur place" lors des déplacements d'ascenseur.
    """
    
    def __init__(self, initial_y: float = 500.0, speed: float = 400.0):
        """
        Initialise la caméra.
        
        Args:
            initial_y: Position Y initiale
            speed: Vitesse maximale d'interpolation en pixels/seconde
        """
        self.y = initial_y
        self.target_y = initial_y
        self.max_speed = speed  # Vitesse maximale
        self.min_speed = 50.0   # Vitesse minimale pour éviter l'arrêt complet
        self.is_moving = False
        self.min_y = None  # Limite minimale Y
        self.max_y = None  # Limite maximale Y
        
        logger.debug(f"Camera initialized at y={initial_y}, max_speed={speed}")
    
    def jump_to(self, y: float) -> None:
        """Place la caméra immédiatement, sans transition (début de partie)."""
        self.y = self.target_y = y
        self.is_moving = False

    def set_target(self, target_y: float) -> None:
        """
        Définit la position cible de la caméra.
        
        Args:
            target_y: Position Y cible
        """
        # Appliquer les limites si elles sont définies
        if self.min_y is not None:
            target_y = max(self.min_y, target_y)
        if self.max_y is not None:
            target_y = min(self.max_y, target_y)
        
        if abs(target_y - self.target_y) > 1.0:  # Éviter les micro-ajustements
            self.target_y = target_y
            self.is_moving = True
            logger.debug(f"Camera target set to y={target_y}")
    
    def update(self, dt: float) -> None:
        """
        Met à jour la position de la caméra avec interpolation et ralentissement progressif.
        
        Args:
            dt: Temps écoulé depuis la dernière frame en secondes
        """
        if not self.is_moving:
            return
        
        # Distance à parcourir
        distance = self.target_y - self.y
        
        # Vérifier si on est arrivé (seuil de 0.5 pixel pour plus de précision)
        if abs(distance) <= 0.5:
            self.y = self.target_y
            self.is_moving = False
            logger.debug(f"Camera reached target y={self.target_y}")
            return
        
        # Calculer la vitesse variable basée sur la distance restante
        # Plus on est proche, plus on ralentit
        distance_ratio = min(abs(distance) / 200.0, 1.0)  # Normaliser sur 200 pixels
        current_speed = self.min_speed + (self.max_speed - self.min_speed) * distance_ratio
        
        # Interpolation avec vitesse variable
        move_distance = current_speed * dt
        if abs(distance) < move_distance:
            # Éviter le dépassement
            self.y = self.target_y
            self.is_moving = False
            logger.debug(f"Camera reached target y={self.target_y}")
        else:
            # Déplacement vers la cible avec vitesse variable
            direction = 1.0 if distance > 0 else -1.0
            self.y += move_distance * direction
    
    def get_offset(self) -> Tuple[float, float]:
        """
        Retourne l'offset de la caméra pour le rendu.
        
        Returns:
            Tuple (offset_x, offset_y) - offset_x toujours 0 pour cette caméra verticale
        """
        return (0.0, -self.y)
    

    def is_at_target(self) -> bool:
        """
        Vérifie si la caméra a atteint sa position cible.
        
        Returns:
            True si la caméra est à sa position cible
        """
        return not self.is_moving
    

    def get_position(self) -> float:
        """
        Retourne la position Y actuelle de la caméra.
        
        Returns:
            Position Y actuelle
        """
        return self.y
    
    def get_target(self) -> float:
        """
        Retourne la position Y cible de la caméra.
        
        Returns:
            Position Y cible
        """
        return self.target_y
    
    def set_bounds(self, min_y: float, max_y: float) -> None:
        """
        Définit les limites de la caméra.
        
        Args:
            min_y: Position Y minimale
            max_y: Position Y maximale
        """
        self.min_y = min_y
        self.max_y = max_y
        logger.debug(f"Camera bounds set: min_y={min_y}, max_y={max_y}")
    
