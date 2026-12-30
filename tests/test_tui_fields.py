"""Wortfeld-Zeile der TUI: sichtbar nur wo es Felder gibt, gespeichert, ohne leere Listen."""

from __future__ import annotations

import asyncio
import json

import pytest
from textual.containers import Horizontal
from textual.pilot import Pilot
from textual.widgets import DataTable, Select
from textual_widgets import CrashGuard

from codename_generator import settings as settings_module
from codename_generator.tui import FIELD_ANY, CodenameApp
from codename_generator.wordlist import only_field


@pytest.fixture(autouse=True)
def no_crash_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ein Absturz soll den Test rot machen, nicht als Dialog enden."""
    monkeypatch.delattr(CrashGuard, "_handle_exception")


def _select(app: CodenameApp) -> Select[str]:
    return app.query_one("#field-select", Select)


def _bar_visible(app: CodenameApp) -> bool:
    return not app.query_one("#field-bar", Horizontal).has_class("hidden")


async def _choose(pilot: Pilot[object], app: CodenameApp, value: str) -> None:
    _select(app).value = value
    for _ in range(50):
        await pilot.pause()
        if app._field == ("" if value == FIELD_ANY else value):
            break
    await pilot.pause()


def _shown_words(app: CodenameApp) -> set[str]:
    return {recipe.theme_word for recipe in app._shown_recipes}


def _field_words(app: CodenameApp, slug: str, name: str) -> set[str]:
    return set(only_field(app.generator.themes[slug], name).words)


def test_bar_only_where_fields_exist() -> None:
    async def run() -> None:
        app = CodenameApp()
        async with app.run_test(size=(150, 45)) as pilot:
            await pilot.pause()
            assert not _bar_visible(app)
            app._switch_theme("theme-app-names")
            await pilot.pause()
            assert _bar_visible(app)
            assert _select(app).region.width > 1
            app.action_toggle_favorite()
            app._switch_theme(CodenameApp.FAVORITES_ITEM_ID)
            await pilot.pause()
            assert not _bar_visible(app)
            app._switch_theme("theme-animals")
            await pilot.pause()
            assert not _bar_visible(app)

    asyncio.run(run())


def test_field_is_applied_saved_and_restored() -> None:
    async def run() -> None:
        app = CodenameApp()
        async with app.run_test(size=(150, 45)) as pilot:
            app._switch_theme("theme-app-names")
            await pilot.pause()
            await _choose(pilot, app, "time")
            assert _shown_words(app)
            assert _shown_words(app) <= _field_words(app, "app-names", "time")
        stored = json.loads(settings_module._SETTINGS_FILE.read_text(encoding="utf-8"))
        assert stored["field"] == "time"
        again = CodenameApp()
        async with again.run_test(size=(150, 45)) as pilot:
            await pilot.pause()
            await pilot.pause()
            assert again.theme_slug == "app-names"
            assert _select(again).value == "time"
            assert _shown_words(again) <= _field_words(again, "app-names", "time")
            await _choose(pilot, again, FIELD_ANY)
            assert not _shown_words(again) <= _field_words(again, "app-names", "time")

    asyncio.run(run())


def test_field_survives_the_language_switch() -> None:
    async def run() -> None:
        app = CodenameApp()
        async with app.run_test(size=(150, 45)) as pilot:
            app._switch_theme("theme-app-names")
            await pilot.pause()
            await _choose(pilot, app, "dev")
            await app._apply_language("de")
            await pilot.pause()
            app._switch_theme("theme-app-namen")
            await pilot.pause()
            assert app._field == "dev"
            assert _select(app).value == "dev"
            assert _shown_words(app) <= _field_words(app, "app-namen", "dev")

    asyncio.run(run())


def test_own_word_uses_the_field_of_its_partner() -> None:
    async def run() -> None:
        app = CodenameApp()
        async with app.run_test(size=(150, 45)) as pilot:
            app._switch_theme("theme-app-names")
            await pilot.pause()
            await _choose(pilot, app, "time")
            app._on_seed_entered("Smart")
            await pilot.pause()
            assert not _bar_visible(app)  # Zusaetze statt Partner - keine Felder
            app.query_one("#seed-partner-select", Select).value = "app-names"
            for _ in range(5):
                await pilot.pause()
            assert _bar_visible(app)
            assert _shown_words(app) <= _field_words(app, "app-names", "time")
            table = app.query_one("#suggestions", DataTable)
            assert table.get_row_at(0)[-1] == "smart"
            await _choose(pilot, app, "data")
            assert _shown_words(app) <= _field_words(app, "app-names", "data")

    asyncio.run(run())


def test_list_is_not_empty_after_a_change_in_the_seed_view() -> None:
    """Anzahl im Custom Seed geaendert: die Themenansicht braucht danach neue Recipes."""

    async def run() -> None:
        app = CodenameApp()
        async with app.run_test(size=(150, 45)) as pilot:
            app._switch_theme("theme-app-names")
            await pilot.pause()
            await _choose(pilot, app, "time")
            app._on_seed_entered("Sitemap")
            await pilot.pause()
            app.query_one("#count-slider").value = 10  # type: ignore[attr-defined]
            for _ in range(5):
                await pilot.pause()
            app._switch_theme("theme-app-names")
            await pilot.pause()
            assert len(app.suggestions) == 10
            assert _shown_words(app) <= _field_words(app, "app-names", "time")

    asyncio.run(run())


def test_variants_hide_the_bar_and_a_new_field_is_kept() -> None:
    async def run() -> None:
        app = CodenameApp()
        async with app.run_test(size=(150, 45)) as pilot:
            app._switch_theme("theme-app-names")
            await pilot.pause()
            await _choose(pilot, app, "web")
            app.query_one("#suggestions", DataTable).move_cursor(row=0)
            app.action_vary_modifier()
            await pilot.pause()
            assert app._variant_mode
            assert not _bar_visible(app)
            assert _shown_words(app) <= _field_words(app, "app-names", "web")
            app._switch_theme("theme-app-names")
            await pilot.pause()
            assert _bar_visible(app)
            assert _select(app).value == "web"

    asyncio.run(run())
