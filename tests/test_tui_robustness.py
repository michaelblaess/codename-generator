"""Eingaben und Dateien, an denen die TUI frueher abstuerzte oder Daten verlor."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest
from textual.pilot import Pilot
from textual.widgets import DataTable, ListView, Select
from textual.widgets._footer import FooterKey
from textual_widgets import CrashGuard

from codename_generator import settings as settings_module
from codename_generator import wordlist
from codename_generator.tui import FAVORITE_COLUMN, FAVORITE_MARK, CodenameApp

FAVORITE = {
    "name": "Silent Orion",
    "slug": "silent-orion",
    "pattern": "adj-theme",
    "mutated": False,
    "source_words": ["Orion", "Silent"],
}

Steps = Callable[[CodenameApp, Pilot[object]], Awaitable[None]]


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    settings_file = tmp_path / "settings.json"
    monkeypatch.setattr(settings_module, "_SETTINGS_DIR", tmp_path)
    monkeypatch.setattr(settings_module, "_SETTINGS_FILE", settings_file)
    # Ohne Netz: ein Fehler soll den Test brechen, nicht den Fehlerdialog oeffnen.
    monkeypatch.delattr(CrashGuard, "_handle_exception")
    return settings_file


def _run(steps: Steps) -> None:
    async def run() -> None:
        app = CodenameApp()
        async with app.run_test(size=(160, 50)) as pilot:
            await pilot.pause()
            await steps(app, pilot)
            await pilot.pause()

    asyncio.run(run())


def _own_theme(file_name: str, text: str) -> None:
    wordlist.USER_THEMES_DIR.mkdir(parents=True, exist_ok=True)
    (wordlist.USER_THEMES_DIR / file_name).write_text(text, encoding="utf-8")


@pytest.mark.parametrize("file_name", ["my theme.yaml", "küche.yaml", "v1.2.yaml"])
def test_own_theme_with_any_file_name_can_be_selected(file_name: str) -> None:
    _own_theme(file_name, "name: Own\nwords: [Alpha, Beta, Gamma]\n")

    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        slug = Path(file_name).stem
        app.query_one("#theme-list", ListView).index = 2 + app._visible_theme_slugs().index(slug)
        await pilot.pause()
        assert app.theme_slug == slug
        assert len(app.suggestions) == 3

    _run(steps)


def test_markup_in_own_theme_is_shown_literally() -> None:
    _own_theme(
        "own.yaml", 'name: "Foo [/b] bar"\ndescription: "[/dim] x"\nwords: ["A[/b]", "B[red]"]\n'
    )

    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        app._switch_theme("theme-own")
        await pilot.pause()
        assert app.theme_slug == "own"
        assert "Foo [/b] bar" in str(app.query_one("#info").render())
        app.query_one("#mix-select", Select).value = "own"
        await pilot.pause()

    _run(steps)


@pytest.mark.parametrize("seed", ["[/b]", "[link", "Foo [red]"])
def test_markup_in_seed_survives_every_action(seed: str) -> None:
    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        app._on_seed_entered(seed)
        app.query_one("#suggestions", DataTable).focus()
        await pilot.pause()
        for key in ("f", "n", "c", "w"):
            await pilot.press(key)
            await pilot.pause()
        assert app._variant_mode
        await pilot.press("v")
        await pilot.pause()
        assert len(app.screen_stack) == 2

    _run(steps)


@pytest.mark.parametrize("method", ["coined", "blend"])
def test_method_without_result_explains_itself(method: str) -> None:
    _own_theme("own.yaml", "name: Own\nwords: [Alpha, Beta]\n")

    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        app._switch_theme("theme-own")
        app.query_one("#method-select", Select).value = method
        await pilot.pause()
        await pilot.pause()
        assert app._method == method
        assert app.suggestions == []
        assert "too few" in app.query_one("#suggestions", DataTable).get_row_at(0)[1]

    _run(steps)


def test_plus_is_in_the_footer_only_for_favorites() -> None:
    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        def plus() -> list[bool]:
            keys = [key for key in app.query(FooterKey) if key.key_display == "+"]
            return [key.has_class("-disabled") for key in keys]

        assert plus() == []
        app._switch_theme(app.FAVORITES_ITEM_ID)
        # Die Fusszeile baut sich verzoegert neu auf, auf langsamen CI-Rechnern dauert das laenger.
        for _ in range(100):
            if plus():
                break
            await pilot.pause(0.05)
        assert plus() == [False]

    _run(steps)


def test_changing_the_mix_leaves_the_variants_completely() -> None:
    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        app._on_seed_entered("Sitemap")
        await pilot.pause()
        app.action_vary_word()
        assert app._variant_mode
        app.query_one("#mix-select", Select).value = app.theme_slugs[5]
        await pilot.pause()
        await pilot.pause()
        assert app.sub_title == app.theme_slug
        assert app.query_one("#theme-list", ListView).index == app._list_index_of_theme()

    _run(steps)


def test_mutation_key_stops_at_100_and_wraps_to_zero() -> None:
    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        app.mutation_percent = 85
        app.action_bump_mutation()
        assert app.mutation_percent == 100
        app.action_bump_mutation()
        assert app.mutation_percent == 0

    _run(steps)


def test_custom_favorite_slug_writes_out_umlauts() -> None:
    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        app._on_custom_favorite_entered("Grüner Blitz")
        assert app.favorites[-1].slug == "gruener-blitz"

    _run(steps)


@pytest.mark.parametrize(
    "content",
    [
        json.dumps({"favorites": [FAVORITE]})[:-1].encode() + b",}",
        '{"custom_seed": "Grün"}'.encode("cp1252"),
        b"[]",
    ],
)
def test_damaged_settings_are_kept_aside(isolated_settings: Path, content: bytes) -> None:
    isolated_settings.write_bytes(content)

    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        app._save_settings()

    _run(steps)
    kept = list(isolated_settings.parent.glob("settings.broken-*.json"))
    assert [path.read_bytes() for path in kept] == [content]
    assert json.loads(isolated_settings.read_text(encoding="utf-8"))["favorites"] == []


def test_settings_with_bom_keep_the_favorites(isolated_settings: Path) -> None:
    isolated_settings.write_text(json.dumps({"favorites": [FAVORITE]}), encoding="utf-8-sig")

    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        assert [favorite.slug for favorite in app.favorites] == ["silent-orion"]

    _run(steps)


def test_failed_save_is_reported(isolated_settings: Path) -> None:
    # Ein Ordner an der Stelle der Datei laesst sich nicht ueberschreiben.
    isolated_settings.mkdir()
    assert settings_module.JsonSettingsStore().save({"a": 1}) is False
    assert not list(isolated_settings.parent.glob("*.tmp"))


@pytest.mark.parametrize(("height", "rows"), [(45, 15), (30, 8)])
def test_settings_leave_room_for_the_theme_list(height: int, rows: int) -> None:
    async def run() -> None:
        app = CodenameApp()
        async with app.run_test(size=(120, height)) as pilot:
            await pilot.pause()
            assert app.query_one("#theme-list", ListView).size.height >= rows
            # Auch das letzte Feld bleibt erreichbar - das Panel rollt mit dem Fokus.
            position = app.query_one("#seed-position-select", Select)
            position.focus()
            await pilot.pause(0.3)
            pane = app.query_one("#settings-pane")
            assert pane.region.contains_region(position.region)

    asyncio.run(run())


def test_last_theme_comes_back_after_a_restart() -> None:
    async def choose(app: CodenameApp, pilot: Pilot[object]) -> None:
        app._switch_theme("theme-game-titles")

    async def check(app: CodenameApp, pilot: Pilot[object]) -> None:
        assert app.theme_slug == "game-titles"
        assert app.query_one("#theme-list", ListView).index == app._list_index_of_theme()

    _run(choose)
    _run(check)


def test_favorite_is_marked_in_the_table() -> None:
    async def steps(app: CodenameApp, pilot: Pilot[object]) -> None:
        table = app.query_one("#suggestions", DataTable)
        table.focus()
        assert table.get_row_at(0)[FAVORITE_COLUMN] == ""
        await pilot.press("f")
        assert table.get_row_at(0)[FAVORITE_COLUMN] == FAVORITE_MARK
        app._rerender()
        assert table.get_row_at(0)[FAVORITE_COLUMN] == FAVORITE_MARK
        await pilot.press("f")
        assert table.get_row_at(0)[FAVORITE_COLUMN] == ""

    _run(steps)
