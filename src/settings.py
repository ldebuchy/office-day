import os
from pathlib import Path
from typing import Tuple

GAME_TITLE = "Office Day"

# Fenêtre
WIDTH = 1200
HEIGHT = 600
FPS = 60
WINDOW_SIZE: Tuple[int, int] = (WIDTH, HEIGHT)

# Temps de jeu : 18 minutes de jeu (09:00 -> 09:18) en 5 minutes réelles
START_TIME = "09:00"
END_TIME = "09:18"
GAME_SECONDS_PER_REAL_SECOND = 3.6

# Joueur
PLAYER_WIDTH = 144
WORLD_PX_PER_METER = 100
WALK_SPEED_MPS = 3.0

# Fichiers
ASSETS_PATH = Path("assets")
DATA_PATH = Path("src/data")

# Développement
DEV_MODE = os.getenv("DEV_MODE", "True").lower() == "true"   # F5 recharge les assets
ASSET_SCALE = int(os.getenv("ASSET_SCALE", "1"))
FALLBACK_FONT_SIZE = int(os.getenv("FALLBACK_FONT_SIZE", "16"))

# Couleurs
WHITE = (255, 255, 255)
UI_BACKGROUND = (0, 0, 0, 150)  # fond semi-transparent
UI_HOVER = (200, 0, 0, 180)     # survol rouge
UI_TEXT = WHITE
UI_PANEL = (0, 0, 0, 140)       # panneau semi-transparent
