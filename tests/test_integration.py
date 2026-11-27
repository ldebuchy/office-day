"""
Tests d'intégration pour les nouvelles fonctionnalités de Office Day.
"""

import pygame
from src.core.camera import Camera
from src.world.building import Building
from src.world.geometry import camera_max_y, camera_target_for_floor
from src.ui.widgets import IconButton, Panel


def test_camera_movement():
    """La caméra avance vers sa cible en ralentissant à l'approche, puis s'arrête dessus."""
    camera = Camera(initial_y=0.0, speed=100.0)

    camera.set_target(100.0)
    assert camera.is_moving
    assert camera.get_target() == 100.0

    camera.update(0.5)
    first_step = camera.get_position()
    assert 0.0 < first_step < 100.0
    assert camera.is_moving

    for _ in range(200):
        camera.update(0.1)
    assert camera.get_position() == 100.0
    assert camera.is_at_target()


def test_building_floor_order():
    """Les étages sont triés et le haut/bas du bâtiment se déduisent des données."""
    building = Building.from_data({
        "floors": {
            "20": {"name": "Lobby", "objects": []},
            "25": {"name": "Top", "objects": [{"id": "boss", "kind": "npc"}, {"id": "plant", "kind": "plant"}]},
            "22": {"name": "Middle", "objects": []},
        }
    })

    assert building.get_all_floors() == [20, 22, 25]
    assert (building.bottom_floor, building.top_floor) == (20, 25)
    assert not building.has_floor(21)
    assert [obj["id"] for obj in building.get_floor(25).items] == ["plant"]


def test_camera_target_stays_inside_the_building():
    # 5 étages de 200 px dans une fenêtre de 600 px : la caméra va de 0 à 400
    assert camera_max_y(20, 24) == 400
    assert camera_target_for_floor(24, 20, 24) == 0      # étage du haut collé en haut
    assert camera_target_for_floor(22, 20, 24) == 200    # étage du milieu centré
    assert camera_target_for_floor(20, 20, 24) == 400    # étage du bas collé en bas


def test_icon_button_creation():
    """Test que les IconButton se créent correctement."""
    pygame.init()
    pygame.display.set_mode((100, 100))  # Surface minimale pour les tests
    
    # Créer un bouton avec callback
    clicked = False
    def on_click():
        nonlocal clicked
        clicked = True
    
    button = IconButton(10, 10, 32, "ui_task_icon", callback=on_click)
    
    assert button.rect.x == 10
    assert button.rect.y == 10
    assert button.rect.width == 32
    assert button.rect.height == 32
    assert button.enabled
    assert button.visible
    
    # Test de base - la création fonctionne
    assert button.icon_key == "ui_task_icon"


def test_panel_toggle():
    """Test que les Panel se toggle correctement."""
    pygame.init()
    pygame.display.set_mode((100, 100))
    
    panel = Panel(50, 50, 200, 150, "Test Panel")
    
    # État initial
    assert not panel.is_visible()
    
    # Toggle
    panel.toggle()
    assert panel.is_visible()
    
    panel.toggle()
    assert not panel.is_visible()
    
    # Show/Hide direct
    panel.show()
    assert panel.is_visible()
    
    panel.hide()
    assert not panel.is_visible()
