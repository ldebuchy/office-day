#!/usr/bin/env python3
"""
Vérifie que chaque entrée du manifest (src/data/assets_manifest.json) pointe vers un fichier existant.

Usage : python tools/asset_check.py   (code de sortie 1 si des assets manquent)
Le même contrôle tourne dans les tests : tests/test_data_integrity.py.
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.core.assets import AssetManager  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.ERROR)
    manager = AssetManager()
    if not manager.load_manifest():
        print("Manifest introuvable ou invalide.")
        return 1

    print(f"Assets trouvés : {len(manager.discovered_assets)}")
    for key in sorted(manager.missing_assets):
        print(f"  manquant : {key}")
    return 1 if manager.missing_assets else 0


if __name__ == "__main__":
    sys.exit(main())
