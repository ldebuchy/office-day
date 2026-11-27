"""
Traductions : tout le texte affiché vient de src/data/strings_<langue>.json.

    t("ui.pause.resume")                      -> "Reprendre"
    t("notify.task_done", title="Café")       -> "Tâche terminée : Café"
    lines("dialogues.boss_morning")           -> ["Ah, bonjour !", ...]

Une clé absente de la langue courante retombe sur le français, puis sur la clé
elle-même (visible à l'écran, et signalée une fois dans les logs).
"""

import logging
from typing import Any, Dict, List, Union

from src.core.utils import load_json_safe
from src.settings import DATA_PATH

logger = logging.getLogger(__name__)

LANGUAGES = ("fr", "en")
FALLBACK_LANGUAGE = "fr"

_catalogs: Dict[str, Dict[str, Any]] = {}
_language = FALLBACK_LANGUAGE
_reported_missing: set = set()


def _catalog(language: str) -> Dict[str, Any]:
    if language not in _catalogs:
        _catalogs[language] = load_json_safe(DATA_PATH / f"strings_{language}.json") or {}
    return _catalogs[language]


def _lookup(catalog: Dict[str, Any], key: str) -> Any:
    node: Any = catalog
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def set_language(language: str) -> None:
    global _language
    if language not in LANGUAGES:
        logger.warning(f"Unknown language '{language}', keeping '{_language}'")
        return
    _language = language


def get_language() -> str:
    return _language


def next_language() -> str:
    """Langue suivante dans LANGUAGES (pour le bouton Options)."""
    return LANGUAGES[(LANGUAGES.index(_language) + 1) % len(LANGUAGES)]


def lines(key: str) -> Union[str, List[str], None]:
    """Valeur brute d'une clé (texte ou liste de répliques), None si absente partout."""
    for language in (_language, FALLBACK_LANGUAGE):
        value = _lookup(_catalog(language), key)
        if value is not None:
            return value
    return None


def t(key: str, **params: Any) -> str:
    """Texte traduit de `key`, formaté avec `params` ({title}, {name}...)."""
    value = lines(key)
    if not isinstance(value, str):
        if key not in _reported_missing:
            _reported_missing.add(key)
            logger.warning(f"Missing translation: {key}")
        return key
    try:
        return value.format(**params) if params else value
    except (KeyError, IndexError):
        logger.warning(f"Translation '{key}' expects other parameters than {sorted(params)}")
        return value
