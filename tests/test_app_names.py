"""Themes mit Wortfeldern, Namensendungen und Warnliste (App Names, App-Namen)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from codename_generator.generator import (
    Generator,
    Method,
    Pattern,
    PresentOptions,
    StackRequest,
    VariantKeep,
    takes_suffix,
)
from codename_generator.scoring import worn_parts
from codename_generator.wordlist import load_user_themes, only_field

APP_THEMES = ("app-names", "app-namen")
FIELDS = ("time", "data", "web", "media", "dev")
_PLAIN = PresentOptions(mutation_chance=0)


@pytest.mark.parametrize("slug", APP_THEMES)
@pytest.mark.parametrize("field", FIELDS)
def test_every_field_fills_the_longest_list(slug: str, field: str) -> None:
    gen = Generator.load(seed=1)
    theme = gen.themes[slug]
    stack = gen.build_stack(StackRequest(theme=theme, count=40, field=field))
    shown = gen.present(stack.recipes, stack.theme, _PLAIN)
    assert len(shown) == 40
    allowed = set(dict(theme.fields)[field])
    assert {item.recipe.theme_word for item in shown} <= allowed


@pytest.mark.parametrize("slug", APP_THEMES)
def test_curated_words_do_not_trigger_their_own_warning(slug: str) -> None:
    theme = Generator.load(seed=1).themes[slug]
    joined = [w + s for w in theme.words for s in theme.suffixes if takes_suffix(w, s)]
    names = [*theme.words, *theme.verbs, *theme.adjectives, *joined]
    assert [n for n in names if worn_parts(n, theme.overused)] == []


def test_german_words_all_carry_a_gender() -> None:
    theme = Generator.load(seed=1).themes["app-namen"]
    assert [w for w in theme.words if not theme.gender_of(w)] == []
    # Das Genus bleibt auch im eingeschraenkten Theme am richtigen Wort.
    part = only_field(theme, "dev")
    assert all(part.gender_of(w) == theme.gender_of(w) for w in part.words)


def test_unknown_field_keeps_the_whole_theme() -> None:
    theme = Generator.load(seed=1).themes["app-names"]
    assert only_field(theme, "cooking") is theme
    assert only_field(theme, "") is theme


def test_field_also_limits_the_mix_partner() -> None:
    gen = Generator.load(seed=1)
    apps = gen.themes["app-names"]
    stack = gen.build_stack(
        StackRequest(theme=gen.themes["animals"], count=20, partner=apps, field="data")
    )
    assert {r.theme_word for r in stack.recipes} <= set(dict(apps.fields)["data"])


def test_variants_keep_word_or_ending() -> None:
    gen = Generator.load(seed=4)
    theme = gen.themes["app-names"]
    recipes = gen.generate_theme_recipes(theme, 40)
    base = next(r for r in recipes if gen.render(r, theme).pattern == Pattern.THEME_SUFFIX)
    name = gen.render(base, theme, mutation_chance=0).name
    by_word = gen.generate_variant_recipes(base, theme, VariantKeep.WORD, 20)
    names = [gen.render(r, theme, mutation_chance=0).name for r in by_word]
    assert len(names) == len(set(names)) == 20
    assert name not in names
    assert {r.theme_word for r in by_word} == {base.theme_word}
    by_ending = gen.generate_variant_recipes(base, theme, VariantKeep.MODIFIER, 20)
    assert {r.suffix for r in by_ending} == {base.suffix}


@pytest.mark.parametrize("method", [Method.WORDS, Method.COINED, Method.BLEND, Method.ACRONYM])
def test_warning_list_survives_every_method(method: Method) -> None:
    gen = Generator.load(seed=1)
    apps = gen.themes["app-names"]
    partner = gen.themes["animals"] if method != Method.ACRONYM else None
    stack = gen.build_stack(
        StackRequest(theme=apps, count=5, method=method, partner=partner, letters="st")
    )
    assert stack.theme.overused == apps.overused


def test_own_word_gets_the_hint() -> None:
    gen = Generator.load(seed=1)
    apps = gen.themes["app-names"]
    theme = gen.anchored_theme("Smart", apps)
    shown = gen.present(gen.generate_anchored_recipes("Smart", apps, 5), theme, _PLAIN)
    assert [item.worn for item in shown] == [("smart",)] * 5
    animals = gen.themes["animals"]
    theme = gen.anchored_theme("Smart", animals)
    shown = gen.present(gen.generate_anchored_recipes("Smart", animals, 5), theme, _PLAIN)
    assert all(item.worn == () for item in shown)


def test_own_theme_may_use_fields_endings_and_warnings(tmp_path: Path) -> None:
    (tmp_path / "cafe.yaml").write_text(
        "language: de\n"
        "patterns: [theme-suffix]\n"
        "suffixes: [stube]\n"
        "overused: [cafe]\n"
        "words: [Kanne|f]\n"
        "fields:\n"
        "  hot: [Mokka|m, Tee|m]\n"
        "  cold: [Saft|m, Tee]\n",
        encoding="utf-8",
    )
    (tmp_path / "bad.yaml").write_text("fields: [one, two]\n", encoding="utf-8")
    result = load_user_themes(tmp_path)
    assert [e.split(":")[0] for e in result.errors] == ["bad.yaml"]
    theme = result.themes["cafe"]
    assert theme.words == ("Kanne", "Mokka", "Tee", "Saft")
    assert theme.genders == ("f", "m", "m", "m")
    assert theme.field_names == ("hot", "cold")
    gen = Generator.load(seed=1)
    recipe = replace(gen.generate_theme_recipes(theme, 1)[0], theme_word="Mokka")
    assert gen.render(recipe, theme, mutation_chance=0).name == "Mokkastube"
    # Nur Endungen: das Wort laesst sich trotzdem variieren.
    assert gen.generate_variant_recipes(recipe, theme, VariantKeep.MODIFIER, 3)
