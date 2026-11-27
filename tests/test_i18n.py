"""Tests du module de traduction."""

import pytest

from src.core import i18n


@pytest.fixture(autouse=True)
def restore_language():
    previous = i18n.get_language()
    yield
    i18n.set_language(previous)


def test_translates_with_parameters():
    i18n.set_language("fr")
    assert i18n.t("notify.task_done", title="Café") == "Tâche terminée : Café"
    i18n.set_language("en")
    assert i18n.t("notify.task_done", title="Coffee") == "Task completed: Coffee"


def test_missing_key_returns_the_key():
    assert i18n.t("does.not.exist") == "does.not.exist"


def test_missing_parameter_returns_unformatted_text():
    i18n.set_language("fr")
    assert i18n.t("notify.task_done") == "Tâche terminée : {title}"


def test_unknown_language_is_ignored():
    i18n.set_language("fr")
    i18n.set_language("xx")
    assert i18n.get_language() == "fr"


def test_next_language_cycles():
    i18n.set_language("fr")
    assert i18n.next_language() == "en"
    i18n.set_language("en")
    assert i18n.next_language() == "fr"


def test_lines_returns_dialogue_lists():
    assert isinstance(i18n.lines("dialogues.boss_morning"), list)


def test_pixel_font_has_every_character_used_in_translations():
    """Un caractère absent de Pixellari s'affiche en carré vide à l'écran."""
    import json
    import os
    from pathlib import Path

    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    pygame.font.init()
    font = pygame.font.Font("assets/fonts/Pixellari.ttf", 18)

    def glyph(char):
        return pygame.image.tobytes(font.render(char, False, (255, 255, 255)), "RGB")

    def strings(node):
        if isinstance(node, dict):
            for value in node.values():
                yield from strings(value)
        elif isinstance(node, list):
            for value in node:
                yield from strings(value)
        elif isinstance(node, str):
            yield node

    missing_glyph = glyph("\U000F0000")
    for language in i18n.LANGUAGES:
        catalog = json.loads(Path(f"src/data/strings_{language}.json").read_text(encoding="utf-8"))
        chars = set("".join(strings(catalog))) - {" "}
        assert sorted(c for c in chars if glyph(c) == missing_glyph) == [], language
