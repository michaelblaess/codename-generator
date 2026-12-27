"""Eigenes Wort: mehrteilige Woerter bekommen Zusaetze, gleiche Namen erscheinen einmal."""

from __future__ import annotations

from pathlib import Path

import pytest

from codename_generator.generator import Generator, PresentOptions
from codename_generator.wordlist import load_user_themes


@pytest.mark.parametrize("word_count", [2, 3])
def test_seed_of_two_words_still_gets_modifiers(word_count: int) -> None:
    gen = Generator.load(seed=1)
    recipes = gen.generate_seeded_recipes("Sitemap Tool", 30)
    options = PresentOptions(word_count=word_count, mutation_chance=0)
    names = [p.suggestion.name for p in gen.present(recipes, gen.seeded_theme("x"), options)]
    assert len(names) == len(set(names)) == 30
    assert all("Sitemap Tool" in name and name != "Sitemap Tool" for name in names)


def test_seed_alone_is_listed_once() -> None:
    gen = Generator.load(seed=1)
    recipes = gen.generate_seeded_recipes("Sitemap", 30)
    shown = gen.present(recipes, gen.seeded_theme("Sitemap"), PresentOptions(1, 0))
    assert [p.suggestion.name for p in shown] == ["Sitemap"]


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("words: [Alpha]\nlanguage: fr\n", "unknown language 'fr'"),
        ('words: [Alpha, ""]\n', "empty entry"),
    ],
)
def test_unusable_own_theme_is_reported(tmp_path: Path, text: str, reason: str) -> None:
    (tmp_path / "own.yaml").write_text(text, encoding="utf-8")
    loaded = load_user_themes(tmp_path)
    assert loaded.themes == {}
    assert reason in loaded.errors[0]
