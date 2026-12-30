from __future__ import annotations

import dataclasses
import sys
from datetime import datetime
from typing import ClassVar

from rich.markup import escape
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.coordinate import Coordinate
from textual.events import Click, Mount
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import (
    Checkbox,
    DataTable,
    Footer,
    Header,
    Input,
    ListItem,
    ListView,
    RichLog,
    Select,
    Static,
)
from textual_slider import Slider
from textual_themes import register_all
from textual_widgets import (
    AboutScreen,
    ContextMenuItem,
    ContextMenuScreen,
    CrashGuard,
    HorizontalSplitter,
    TextInputScreen,
    VerticalSplitter,
    vim_navigation_bindings,
)
from textual_widgets.keymap import KeyBinding, KeymapProblem

from codename_generator import __author__, __version__, __year__, keymap, wordlist
from codename_generator.favorites import favorite_to_dict, parse_favorites
from codename_generator.generator import (
    CUSTOM_SEED_SLUG,
    FILTER_POOL_FACTOR,
    RANDOM_THEME_SLUG,
    AnchorPosition,
    Generator,
    Method,
    Pattern,
    PresentOptions,
    Recipe,
    StackRequest,
    Suggestion,
    VariantKeep,
    normalize_letters,
    slugify,
)
from codename_generator.keymap_screen import KeymapScreen
from codename_generator.scoring import NameFilter, sound_score
from codename_generator.settings import JsonSettingsStore
from codename_generator.settings_screen import CodenameSettingsScreen
from codename_generator.wordlist import (
    DEFAULT_LANGUAGE,
    NEUTRAL_LANGUAGE,
    TONES,
    WordList,
    only_field,
)

# Auswahlwert "kein Partner-Thema" - der Custom Seed zieht dann Adjektive und
# Verben. Ein leerer String taugt nicht, Select behandelt ihn wie "nichts".
SEED_PARTNER_MODIFIERS = "__modifiers__"

# Auswahlwert "kein Mix" - das Theme steht fuer sich. Gleicher Grund wie oben.
MIX_NONE = "__none__"

# Recipe-Cache-Schluessel der Variantenansicht - kein Theme-Slug kann so heissen.
VARIANT_KEY = "__variant__"

SEED_POSITION_LABELS: dict[AnchorPosition, str] = {
    AnchorPosition.ANY: "Anywhere",
    AnchorPosition.FRONT: "Word in front",
    AnchorPosition.BACK: "Word at the back",
}

# Anzeigenamen der Sprachen - Endonyme, damit jeder seine eigene wiedererkennt.
LANGUAGE_LABELS: dict[str, str] = {"en": "English", "de": "Deutsch"}

METHOD_LABELS: dict[Method, str] = {
    Method.WORDS: "Theme words",
    Method.COINED: "Coined words",
    Method.BLEND: "Blends",
    Method.ACRONYM: "Acronym",
}

# Spalte und Zeichen fuer gemerkte Namen in der Vorschlagstabelle.
FAVORITE_COLUMN = 6
FAVORITE_MARK = "★"

# Auswahlwert "kein Ton" - Select braucht einen nicht-leeren Wert.
TONE_ANY = "__any__"
TONE_LABELS: dict[str, str] = {
    "dark": "Dark",
    "bright": "Bright",
    "noble": "Noble",
    "swift": "Swift",
    "calm": "Calm",
    "fierce": "Fierce",
}

# Auswahlwert "alle Wortfelder" - gleicher Grund wie beim Ton.
FIELD_ANY = "__any__"
# Anzeigenamen der mitgelieferten Wortfelder. Eigene Themes duerfen eigene
# Felder haben, die stehen mit ihrer Kennung da.
FIELD_LABELS: dict[str, str] = {
    "time": "Time & planning",
    "data": "Data & storage",
    "web": "Web & network",
    "media": "Media & art",
    "dev": "Building & tools",
}

# Silbengrenze als String - on_select_changed wertet nur Strings aus.
SYLLABLE_OPTIONS: list[tuple[str, str]] = [
    ("Any length", "0"),
    ("Max 2 syllables", "2"),
    ("Max 3 syllables", "3"),
    ("Max 4 syllables", "4"),
    ("Max 5 syllables", "5"),
]
_SYLLABLE_VALUES = frozenset(int(value) for _, value in SYLLABLE_OPTIONS)


def _theme_item_id(slug: str) -> str:
    """Widget-ID eines Themes in der Liste.

    Der Slug eines eigenen Themes ist sein Dateiname ("Meine Küche.yaml"), eine
    Textual-ID erlaubt aber nur ASCII-Buchstaben, Ziffern, _ und -.
    """
    if slug.isascii() and slug.replace("-", "").replace("_", "").isalnum():
        return f"theme-{slug}"
    return f"theme-x{slug.encode().hex()}"


class SuggestionsTable(DataTable[str]):
    """Vorschlags-Tabelle, die bei Rechtsklick eine RightClicked-Message sendet.

    Textuals DataTable stoppt das Click-Event bei jedem Treffer auf eine Zelle
    (`event.stop()`), sodass ein App-weiter `on_click`-Handler nie ausgeloest
    wird. Darum faengt diese Unterklasse den Rechtsklick selbst ab, setzt den
    Cursor auf die getroffene Zeile und meldet sie per Message an die App.
    """

    def _on_mount(self, event: Mount) -> None:
        """Bindet die Vim-Navigation, wenn sie in den Einstellungen an ist.

        Die Bindung haengt am Widget und nicht an der App, weil sie nur gelten
        soll, solange die Tabelle den Fokus hat. Bewusst `_on_mount`: Textual
        ruft jeden `_on_*`-Haken der MRO, ein oeffentliches `on_mount` wuerde
        das einer Ableitung verdecken.
        """
        if not getattr(self.app, "vim_navigation", False):
            return
        for key, action in vim_navigation_bindings():
            self._bindings.bind(key, action, show=False)

    class RightClicked(Message):
        """Meldet einen Rechtsklick auf eine Tabellenzeile an die App."""

        def __init__(self, row: int, screen_x: int, screen_y: int) -> None:
            super().__init__()
            self.row = row
            self.screen_x = screen_x
            self.screen_y = screen_y

    async def _on_click(self, event: Click) -> None:
        # button 3 = Rechtsklick (SGR-Maus-Encoding).
        if event.button == 3:
            row = event.style.meta.get("row")
            if isinstance(row, int) and row >= 0:
                self.move_cursor(row=row)
                self.post_message(self.RightClicked(row, event.screen_x, event.screen_y))
            event.stop()
            return
        await super()._on_click(event)


class BarInput(Input):
    """Eingabefeld der Methodenleiste - Esc gibt den Fokus an die Vorschlagsliste zurueck.

    Solange ein Textfeld den Fokus hat, tippen Buchstaben Text statt Befehle
    auszuloesen. Esc ist der Weg zurueck, damit der Footer wieder voll ist.
    """

    BINDINGS: ClassVar[list[Binding | tuple[str, str] | tuple[str, str, str]]] = [
        Binding("escape", "leave", "Back to list", show=False),
    ]

    def action_leave(self) -> None:
        self.app.query_one("#suggestions", DataTable).focus()


class FavoritesScreen(ModalScreen[None]):
    BINDINGS: ClassVar[list[Binding | tuple[str, str] | tuple[str, str, str]]] = [
        Binding("escape,q,Q,v,V", "dismiss", "Close"),
    ]

    DEFAULT_CSS = """
    FavoritesScreen {
        align: center middle;
    }
    #fav-box {
        width: 80%;
        height: 80%;
        border: thick $accent;
        background: $surface;
        padding: 1 2;
    }
    """

    def __init__(self, favorites: list[Suggestion]) -> None:
        super().__init__()
        self.favorites = favorites

    def compose(self) -> ComposeResult:
        with Vertical(id="fav-box"):
            yield Static("[b]Favorites[/b]   (Esc to close)")
            table: DataTable[str] = DataTable(zebra_stripes=True)
            table.add_columns("Name", "Slug", "Pattern", "Mutated")
            for fav in self.favorites:
                table.add_row(
                    escape(fav.name), fav.slug, fav.pattern.value, "yes" if fav.mutated else ""
                )
            if not self.favorites:
                table.add_row("(no favorites yet)", "", "", "")
            yield table


class CodenameApp(CrashGuard, App[None]):  # type: ignore[misc]
    CSS = """
    #main {
        layout: horizontal;
        height: 1fr;
    }
    #themes-pane {
        width: 28;
    }
    #themes-pane > Static {
        padding: 0 1;
    }
    #right-pane {
        width: 1fr;
        padding: 0 1;
    }
    #info {
        height: 1;
        color: $text-muted;
        content-align: left middle;
        padding: 0 1;
    }
    #theme-list {
        height: 1fr;
    }
    #fav-theme Static {
        color: $warning;
        text-style: bold;
    }
    #seed-theme Static {
        color: $warning;
        text-style: bold;
    }
    #settings-pane {
        height: auto;
        max-height: 60%;
        padding: 0 1 0 2;
        background: $boost;
    }
    #settings-title {
        text-style: bold;
    }
    .settings-label {
        color: $text-muted;
        padding: 0;
    }
    .settings-label.locked {
        color: $text-disabled;
    }
    .settings-slider {
        width: 1fr;
    }
    #settings-pane Select {
        margin-bottom: 1;
    }
    #suggestions {
        height: 1fr;
    }
    #method-bar {
        height: 1;
        margin: 1 0;
    }
    #method-bar > * {
        margin-right: 2;
    }
    #method-select {
        width: 18;
    }
    #tone-select {
        width: 14;
    }
    #syllable-select {
        width: 19;
    }
    #letters-input {
        width: 10;
    }
    #initial-input {
        width: 13;
    }
    #field-bar {
        height: 1;
        margin-bottom: 1;
    }
    #field-bar.hidden {
        display: none;
    }
    #field-label {
        width: auto;
        margin-right: 1;
        color: $text-muted;
    }
    #field-select {
        width: 22;
    }
    #letters-input.hidden {
        display: none;
    }
    #log {
        height: 6;
        background: $boost;
        padding: 0 1;
    }
    ListView > ListItem.--highlight {
        background: $accent 40%;
    }
    """

    # Die Tasten stehen in keymap.py und werden in __init__ gebunden - der Stil
    # steht erst fest, wenn die Einstellungen geladen sind.

    MUTATION_DEFAULT: ClassVar[int] = 35
    MUTATION_BUMP: ClassVar[int] = 25
    WORD_COUNT_DEFAULT: ClassVar[int] = 2
    SUGGESTION_COUNT_DEFAULT: ClassVar[int] = 30
    DEFAULT_THEME: ClassVar[str] = "textual-dark"
    # ListItem-ID des virtuellen "Favorites"-Eintrags in der Theme-Liste.
    FAVORITES_ITEM_ID: ClassVar[str] = "fav-theme"
    # ListItem-ID des virtuellen "Custom Seed"-Eintrags in der Theme-Liste.
    CUSTOM_SEED_ITEM_ID: ClassVar[str] = "seed-theme"

    def __init__(self) -> None:
        super().__init__()
        self._settings_store = JsonSettingsStore()
        register_all(self)

        self.generator = Generator.load(user_themes_dir=wordlist.USER_THEMES_DIR)
        self.theme_slugs = list(self.generator.themes.keys())
        self._slug_by_item_id = {_theme_item_id(slug): slug for slug in self.theme_slugs}
        # Sprachen, in denen generiert werden kann (Default-Sprache zuerst).
        self.languages = list(self.generator.languages())
        self.theme_slug = self.theme_slugs[0] if self.theme_slugs else ""
        self.suggestions: list[Suggestion] = []
        # Recipes pro Theme - bleiben erhalten bis "r" neue erzeugt.
        self._recipes: dict[str, list[Recipe]] = {}
        # Favoriten-Ansicht: rechts die Favoriten statt generierter Vorschlaege.
        self._favorites_mode = False
        # Custom-Seed-Ansicht: rechts Varianten eines vom User eingegebenen Worts.
        self._seed_mode = False
        # Variantenansicht: ein Treffer, bei dem Wort oder Zusatz stehen bleibt.
        self._variant_mode = False
        self._variant_theme: WordList | None = None
        self._variant_base: Recipe | None = None
        self._variant_keep = VariantKeep.WORD
        self._variant_name = ""
        # Virtuelle Themes je Stapel (Kunstwoerter, Kofferwoerter, Akronym, Mix) -
        # sie entstehen mit ihren Recipes und muessen mit ihnen zusammenbleiben.
        self._stack_themes: dict[str, WordList] = {}
        # Wortfelder, die gerade im Auswahlfeld stehen.
        self._shown_fields: tuple[str, ...] = ()
        # Recipes in der angezeigten Reihenfolge (nach Filter und Sortierung).
        self._shown_recipes: list[Recipe] = []

        settings = self._settings_store.load()
        self.mutation_percent = self._coerce_mutation(settings.get("mutation_percent"))
        self.word_count = self._coerce_words(settings.get("word_count"))
        self.suggestion_count = self._coerce_count(settings.get("suggestion_count"))
        self.favorites = self._deserialize_favorites(settings.get("favorites"))
        self._custom_seed = str(settings.get("custom_seed", "")).strip()
        # Partner des Custom Seed: leer = Adjektive und Verben, sonst ein Theme-Slug.
        # Themen-Mix: leer = kein Mix, sonst der Slug des zweiten Themes.
        mix = str(settings.get("mix_partner", ""))
        self._mix_partner = mix if mix in self.generator.themes else ""
        partner = str(settings.get("seed_partner", ""))
        self._seed_partner = partner if partner in self.generator.themes else ""
        self._seed_position = self._coerce_position(settings.get("seed_position"))
        self._method = self._coerce_method(settings.get("method"))
        self._letters = normalize_letters(str(settings.get("acronym_letters", "")))
        tone = str(settings.get("tone", ""))
        self._tone = tone if tone in TONES else ""
        # Wortfeld der App-Themes: leer = alle. Ein Theme ohne dieses Feld bleibt ganz.
        self._field = str(settings.get("field", ""))
        self._name_filter = NameFilter(
            initial=self._clean_initial(str(settings.get("filter_initial", ""))),
            max_syllables=self._coerce_syllables(settings.get("filter_max_syllables")),
            alliteration=bool(settings.get("filter_alliteration", False)),
        )
        self._sort_by_score = bool(settings.get("sort_by_score", False))
        # Tastenbelegung aus den Einstellungen. Beanstandungen gehoeren ins
        # Log, das gibt es beim Binden aber noch nicht - also erst in on_mount.
        self._vim_navigation = bool(settings.get("keymap_vim", False))
        self._keymap_problems: tuple[KeymapProblem, ...] = ()
        self._keymap: dict[str, KeyBinding] = {}
        self._apply_keymap(settings)
        self._startup_theme = str(settings.get("theme", "")) or self.DEFAULT_THEME
        self.content_language = self._coerce_language(settings.get("language"))
        visible = self._visible_theme_slugs()
        last_theme = str(settings.get("last_theme", ""))
        if last_theme in visible:
            self.theme_slug = last_theme
        if self.theme_slug not in visible:
            self.theme_slug = visible[0] if visible else ""

    @staticmethod
    def _coerce_method(raw: object) -> Method:
        """Uebernimmt eine gespeicherte Methode, sonst Theme-Woerter."""
        try:
            return Method(str(raw))
        except ValueError:
            return Method.WORDS

    @staticmethod
    def _coerce_syllables(raw: object) -> int:
        """Silbengrenze aus den Einstellungen - nur Werte, die die Auswahl kennt."""
        try:
            value = int(str(raw))
        except ValueError:
            return 0
        return value if value in _SYLLABLE_VALUES else 0

    @staticmethod
    def _clean_initial(raw: str) -> str:
        """Anfangsbuchstaben fuer den Filter: nur Buchstaben, klein, hoechstens drei."""
        return "".join(ch for ch in raw.lower() if ch.isalpha())[:3]

    @staticmethod
    def _coerce_position(raw: object) -> AnchorPosition:
        """Uebernimmt eine gespeicherte Position, sonst ANY."""
        try:
            return AnchorPosition(str(raw))
        except ValueError:
            return AnchorPosition.ANY

    def _coerce_language(self, raw: object) -> str:
        """Uebernimmt eine gespeicherte Sprache nur, wenn es sie noch gibt."""
        value = str(raw or "")
        if value in self.languages:
            return value
        return DEFAULT_LANGUAGE if DEFAULT_LANGUAGE in self.languages else self.languages[0]

    def _visible_theme_slugs(self) -> list[str]:
        """Themes der aktiven Sprache plus die neutralen (Eigennamen)."""
        return [
            slug
            for slug in self.theme_slugs
            if self.generator.themes[slug].language in (self.content_language, NEUTRAL_LANGUAGE)
        ]

    @staticmethod
    def _coerce_mutation(raw: object) -> int:
        if not isinstance(raw, (int, float, str)):
            return CodenameApp.MUTATION_DEFAULT
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return CodenameApp.MUTATION_DEFAULT
        return max(0, min(100, value - (value % 5)))

    @staticmethod
    def _coerce_words(raw: object) -> int:
        if not isinstance(raw, (int, float, str)):
            return CodenameApp.WORD_COUNT_DEFAULT
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return CodenameApp.WORD_COUNT_DEFAULT
        return max(1, min(3, value))

    @staticmethod
    def _coerce_count(raw: object) -> int:
        """Normalisiert die Vorschlagsanzahl auf einen 10er-Schritt von 10..40."""
        if not isinstance(raw, (int, float, str)):
            return CodenameApp.SUGGESTION_COUNT_DEFAULT
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return CodenameApp.SUGGESTION_COUNT_DEFAULT
        return max(10, min(40, value - (value % 10)))

    @staticmethod
    def _deserialize_favorites(raw: object) -> list[Suggestion]:
        # Dasselbe Format wie der Austausch mit dem Web (favorites.py).
        return parse_favorites(raw if isinstance(raw, list) else [])

    def _serialize_favorites(self) -> list[dict[str, object]]:
        return [favorite_to_dict(f) for f in self.favorites]

    def _save_settings(self) -> None:
        # Zusammenfuehren statt ueberschreiben: sonst verschwinden Schluessel,
        # die hier niemand aufzaehlt - keymap_custom zum Beispiel, das nur von
        # Hand in die Datei kommt.
        data = self._settings_store.load()
        data.update(
            {
                "theme": self.theme,
                "mutation_percent": self.mutation_percent,
                "word_count": self.word_count,
                "suggestion_count": self.suggestion_count,
                "favorites": self._serialize_favorites(),
                "custom_seed": self._custom_seed,
                "seed_partner": self._seed_partner,
                "mix_partner": self._mix_partner,
                "seed_position": self._seed_position.value,
                "language": self.content_language,
                "method": self._method.value,
                "acronym_letters": self._letters,
                "tone": self._tone,
                "field": self._field,
                "filter_initial": self._name_filter.initial,
                "filter_max_syllables": self._name_filter.max_syllables,
                "filter_alliteration": self._name_filter.alliteration,
                "sort_by_score": self._sort_by_score,
            }
        )
        self._store_settings(data)

    def _store_settings(self, data: dict[str, object]) -> None:
        """Speichert und meldet einen Fehlschlag - sonst sind Favoriten still weg."""
        if not self._settings_store.save(data):
            self._log_event("[red]settings.json could not be written[/red]")
            self.notify("Settings and favorites could not be saved", severity="error")

    def watch_theme(self, theme_name: str) -> None:
        """Persistiert jede Theme-Aenderung (auch via Ctrl+P Theme-Picker)."""
        if not hasattr(self, "_settings_store"):
            return
        if self._settings_store.load().get("theme") == theme_name:
            return
        self._save_settings()

    def _theme_items(self) -> list[ListItem]:
        """Baut die Theme-Listeneintraege - Favorites + Custom Seed oben, dann die Themes."""
        fav_item = ListItem(Static("Favorites"), id=self.FAVORITES_ITEM_ID)
        fav_item.tooltip = "Your saved codenames"
        seed_label = f"Custom Seed: {self._custom_seed}" if self._custom_seed else "Custom Seed"
        seed_item = ListItem(Static(seed_label, markup=False), id=self.CUSTOM_SEED_ITEM_ID)
        seed_item.tooltip = "Combine your own word with adjectives and verbs"
        items: list[ListItem] = [fav_item, seed_item]
        for slug in self._visible_theme_slugs():
            theme = self.generator.themes[slug]
            # Eigene Themes ohne Markup, ihr Name kommt aus einer fremden Datei.
            label = (
                Static(f"{theme.name} · own", markup=False) if theme.custom else Static(theme.name)
            )
            item = ListItem(label, id=_theme_item_id(slug))
            if theme.description:
                item.tooltip = Content(theme.description)
            elif theme.custom:
                item.tooltip = Content(f"Your own theme from {wordlist.USER_THEMES_DIR}")
            items.append(item)
        return items

    def _themes_title(self) -> str:
        """Titel der Theme-Spalte - nennt die aktive Sprache."""
        label = LANGUAGE_LABELS.get(self.content_language, self.content_language)
        return f"[b]Themes[/b] [dim]{label}[/dim]"

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Horizontal(id="main"):
            with Vertical(id="themes-pane"):
                yield Static(self._themes_title(), id="themes-title")
                # Start direkt auf dem aktiven Theme: ein Start auf Index 0 meldete
                # sonst kurz die Favoriten ("viewing favorites" im Log).
                yield ListView(
                    *self._theme_items(),
                    id="theme-list",
                    initial_index=self._list_index_of_theme(),
                )
                yield HorizontalSplitter(target_id="theme-list", min_size=6)
                with VerticalScroll(id="settings-pane", can_focus=False):
                    yield Static("Settings", id="settings-title")
                    yield Static(id="mutation-label", classes="settings-label")
                    yield Slider(
                        min=0,
                        max=100,
                        step=5,
                        value=self.mutation_percent,
                        id="mutation-slider",
                        classes="settings-slider",
                    )
                    yield Static(id="wordcount-label", classes="settings-label")
                    yield Slider(
                        min=1,
                        max=3,
                        step=1,
                        value=self.word_count,
                        id="wordcount-slider",
                        classes="settings-slider",
                    )
                    yield Static(id="count-label", classes="settings-label")
                    yield Slider(
                        min=10,
                        max=40,
                        step=10,
                        value=self.suggestion_count,
                        id="count-slider",
                        classes="settings-slider",
                    )
                    yield Static("Language", classes="settings-label")
                    yield Select(
                        [(LANGUAGE_LABELS.get(lang, lang), lang) for lang in self.languages],
                        value=self.content_language,
                        allow_blank=False,
                        compact=True,
                        id="language-select",
                    )
                    yield Static("Mix with", classes="settings-label")
                    mix_select = Select(
                        self._mix_options(),
                        value=self._mix_partner or MIX_NONE,
                        allow_blank=False,
                        compact=True,
                        id="mix-select",
                    )
                    mix_select.tooltip = (
                        "Cross the active theme with a second one: "
                        "one word from each, e.g. Matterhorn Monoceros"
                    )
                    yield mix_select
                    yield Static("Seed partner", classes="settings-label")
                    yield Select(
                        self._partner_options(),
                        value=self._seed_partner or SEED_PARTNER_MODIFIERS,
                        allow_blank=False,
                        compact=True,
                        id="seed-partner-select",
                    )
                    yield Static("Seed position", classes="settings-label")
                    yield Select(
                        [(label, pos.value) for pos, label in SEED_POSITION_LABELS.items()],
                        value=self._seed_position.value,
                        allow_blank=False,
                        compact=True,
                        id="seed-position-select",
                    )
            yield VerticalSplitter(target_id="themes-pane", min_size=16, max_size=60)
            with Vertical(id="right-pane"):
                yield Static(id="info")
                yield from self._compose_method_bar()
                with Horizontal(id="field-bar", classes="hidden"):
                    yield Static("App is about", id="field-label")
                    field_select = Select(
                        self._field_options(),
                        value=self._active_field() or FIELD_ANY,
                        allow_blank=False,
                        compact=True,
                        id="field-select",
                    )
                    field_select.tooltip = "Only words from this field, e.g. time for a timesheet"
                    yield field_select
                table: SuggestionsTable = SuggestionsTable(
                    cursor_type="row",
                    zebra_stripes=True,
                    id="suggestions",
                )
                table.add_columns("#", "Name", "Slug", "Pattern", "Sound", "Mutated", "Fav", "Worn")
                yield table
                yield HorizontalSplitter(target_id="suggestions", min_size=6)
                yield RichLog(id="log", wrap=False, highlight=True, markup=True)
        yield Footer()

    def _compose_method_bar(self) -> ComposeResult:
        """Leiste ueber der Liste: Methode, Akronym, Ton, Filter und Sortierung."""
        with Horizontal(id="method-bar"):
            method = Select(
                [(label, m.value) for m, label in METHOD_LABELS.items()],
                value=self._method.value,
                allow_blank=False,
                compact=True,
                id="method-select",
            )
            method.tooltip = (
                "How names are made: theme words with modifiers, coined words that sound "
                "like the theme, blends of two theme words, or an acronym"
            )
            yield method
            letters = BarInput(
                value=self._letters.upper(),
                placeholder="Letters",
                max_length=3,
                compact=True,
                id="letters-input",
                classes="" if self._method == Method.ACRONYM else "hidden",
            )
            letters.tooltip = "Up to three letters - every word of the name starts with its letter"
            yield letters
            tone = Select(
                [("Any tone", TONE_ANY), *((TONE_LABELS[t], t) for t in TONES)],
                value=self._tone or TONE_ANY,
                allow_blank=False,
                compact=True,
                id="tone-select",
            )
            tone.tooltip = "Only modifiers of this mood, e.g. dark or calm"
            yield tone
            initial = BarInput(
                value=self._name_filter.initial.upper(),
                placeholder="Starts with",
                max_length=3,
                compact=True,
                id="initial-input",
            )
            initial.tooltip = "Only names that start with these letters"
            yield initial
            syllables = Select(
                SYLLABLE_OPTIONS,
                value=str(self._name_filter.max_syllables),
                allow_blank=False,
                compact=True,
                id="syllable-select",
            )
            syllables.tooltip = "Only names with at most this many syllables"
            yield syllables
            yield Checkbox(
                "Alliteration",
                value=self._name_filter.alliteration,
                compact=True,
                id="alliteration-check",
                tooltip="Only names whose words start with the same letter",
            )
            yield Checkbox(
                "Sort by sound",
                value=self._sort_by_score,
                compact=True,
                id="sort-check",
                tooltip="Best sounding first: short, easy to say and to spell",
            )

    def _list_index_of_theme(self) -> int:
        """Listenindex des aktiven Themes - 0/1 sind Favorites und Custom Seed."""
        visible = self._visible_theme_slugs()
        return 2 + visible.index(self.theme_slug) if self.theme_slug in visible else 2

    def on_mount(self) -> None:
        if self._startup_theme in self.available_themes:
            self.theme = self._startup_theme
        self.title = "codename-generator"
        self.sub_title = self.theme_slug
        self._log_event(f"started - theme [b]{escape(self.theme_slug)}[/b]")
        self._log_settings_problem()
        self._log_keymap_problems()
        self._log_user_themes()
        self._ensure_recipes()
        self._rerender()

    def on_unmount(self) -> None:
        """Merkt sich beim Beenden das Thema - nicht bei jedem Pfeiltastendruck."""
        data = self._settings_store.load()
        if data.get("last_theme") != self.theme_slug:
            data["last_theme"] = self.theme_slug
            self._settings_store.save(data)

    def _log_event(self, message: str) -> None:
        try:
            log = self.query_one("#log", RichLog)
        except Exception:
            return
        timestamp = datetime.now().strftime("%H:%M:%S")
        log.write(f"[dim]{timestamp}[/dim]  {message}")

    def _update_info(self) -> None:
        if self._favorites_mode:
            self._update_favorites_info()
            return
        if self._seed_mode:
            self._update_seed_info()
            return
        theme = self._current_theme()
        info = self.query_one("#info", Static)
        if self._variant_mode:
            kept = "word" if self._variant_keep == VariantKeep.WORD else "modifier"
            info.update(
                Content.from_markup(
                    f'[b]Variants[/b]  [dim]of "$name", {kept} kept - '
                    f"[b]{self._key_hint('vary_word')}[/b]/"
                    f"[b]{self._key_hint('vary_modifier')}[/b] "
                    f"vary again, [b]{self._key_hint('regenerate')}[/b] reroll, "
                    "pick a theme to leave[/dim]",
                    name=self._variant_name,
                )
            )
        else:
            info.update(
                Content.from_markup(
                    "[b]$name[/b]  [dim]$description[/dim]   "
                    f"favorites: [b]{len(self.favorites)}[/b]{self._shown_note()}",
                    name=theme.name,
                    description=theme.description,
                )
            )

        # Themes mit eigenen Patterns / mutate=false machen die Slider wirkungslos.
        mutation_locked = not theme.mutate
        words_locked = bool(theme.patterns)

        mut_label = self.query_one("#mutation-label", Static)
        wc_label = self.query_one("#wordcount-label", Static)
        self.query_one("#mutation-slider", Slider).disabled = mutation_locked
        self.query_one("#wordcount-slider", Slider).disabled = words_locked
        mut_label.set_class(mutation_locked, "locked")
        wc_label.set_class(words_locked, "locked")

        mut_label.update(
            "Mutation: [b]locked by theme[/b]"
            if mutation_locked
            else f"Mutation: [b]{self.mutation_percent}%[/b]"
        )
        wc_label.update(
            "Words: [b]locked by theme[/b]" if words_locked else f"Words: [b]{self.word_count}[/b]"
        )

        # Die Vorschlagsanzahl gilt fuer jedes Theme - nie durch das Theme gesperrt.
        # (count-slider explizit entsperren, falls zuvor die Favoriten-Ansicht aktiv war.)
        count_label = self.query_one("#count-label", Static)
        self.query_one("#count-slider", Slider).disabled = False
        count_label.set_class(False, "locked")
        count_label.update(f"Suggestions: [b]{self.suggestion_count}[/b]")

    def _shown_note(self) -> str:
        """Hinweis, wenn Filter weniger Namen durchlassen als eingestellt."""
        shown = len(self.suggestions)
        if not self._name_filter.active or shown >= self.suggestion_count:
            return ""
        return f"   [dim]filters: {shown} of {self.suggestion_count}[/dim]"

    def _partner_options(self) -> list[tuple[Content, str]]:
        """Auswahl fuer den Partner des Custom Seed: Zusaetze oder ein sichtbares Theme."""
        options = [(Content("Adjectives & verbs"), SEED_PARTNER_MODIFIERS)]
        for slug in self._visible_theme_slugs():
            options.append((Content(self.generator.themes[slug].name), slug))
        return options

    def _seed_theme(self) -> WordList:
        """Virtuelles Theme des Custom Seed - mit Zusaetzen oder mit Partner-Theme."""
        if self._seed_partner:
            return self.generator.anchored_theme(
                self._custom_seed,
                only_field(self.generator.themes[self._seed_partner], self._field),
                self.content_language,
                self._seed_position,
            )
        return self.generator.seeded_theme(
            self._custom_seed, self.content_language, self._seed_position
        )

    def _seed_recipes(self) -> list[Recipe]:
        """Frische Recipes fuer den Custom Seed, passend zu Partner und Position."""
        if self._seed_partner:
            return self.generator.generate_anchored_recipes(
                self._custom_seed,
                only_field(self.generator.themes[self._seed_partner], self._field),
                count=self._pool_count(),
                position=self._seed_position,
            )
        return self.generator.generate_seeded_recipes(
            self._custom_seed,
            count=self._pool_count(),
            language=self.content_language,
            position=self._seed_position,
            tone=self._tone,
            alliterate=self._name_filter.alliteration,
        )

    def _pool_count(self) -> int:
        """Wie viele Recipes ein Stapel zieht - mit Filter ein groesserer Vorrat."""
        factor = FILTER_POOL_FACTOR if self._name_filter.active else 1
        return self.suggestion_count * factor

    def _update_seed_info(self) -> None:
        """Info-Zeile und Slider-Status fuer die Custom-Seed-Ansicht.

        Mutation und Vorschlagsanzahl gelten immer. Die Wortzahl ist gesperrt,
        sobald Partner-Theme oder Position das Pattern festlegen - dann sind es
        genau zwei Woerter.
        """
        partner = (
            self.generator.themes[self._seed_partner].name
            if self._seed_partner
            else "adjectives and verbs"
        )
        where = SEED_POSITION_LABELS[self._seed_position].lower()
        self.query_one("#info", Static).update(
            Content.from_markup(
                '[b]Custom Seed[/b]  [dim]your idea "$seed" with $partner, '
                f"{where} - press [b]{self._key_hint('edit_seed')}[/b] to change[/dim]",
                seed=self._custom_seed,
                partner=partner,
            )
        )
        words_locked = bool(self._seed_theme().patterns)
        mut_label = self.query_one("#mutation-label", Static)
        wc_label = self.query_one("#wordcount-label", Static)
        count_label = self.query_one("#count-label", Static)
        self.query_one("#mutation-slider", Slider).disabled = False
        self.query_one("#wordcount-slider", Slider).disabled = words_locked
        self.query_one("#count-slider", Slider).disabled = False
        mut_label.set_class(False, "locked")
        wc_label.set_class(words_locked, "locked")
        count_label.set_class(False, "locked")
        mut_label.update(f"Mutation: [b]{self.mutation_percent}%[/b]")
        wc_label.update(
            "Words: [b]locked by seed partner/position[/b]"
            if words_locked
            else f"Words: [b]{self.word_count}[/b]"
        )
        count_label.update(f"Suggestions: [b]{self.suggestion_count}[/b]")

    def _update_favorites_info(self) -> None:
        """Info-Zeile und Slider-Sperren fuer die Favoriten-Ansicht.

        In der Favoriten-Ansicht wirkt nur der Mutations-Slider - Wortzahl und
        Vorschlagsanzahl sind ohne Bedeutung und werden gesperrt.
        """
        self.query_one("#info", Static).update(
            "[b]Favorites[/b]  [dim]your saved codenames - only mutation "
            f"applies here[/dim]   count: [b]{len(self.favorites)}[/b]"
        )
        mut_label = self.query_one("#mutation-label", Static)
        wc_label = self.query_one("#wordcount-label", Static)
        count_label = self.query_one("#count-label", Static)
        self.query_one("#mutation-slider", Slider).disabled = False
        self.query_one("#wordcount-slider", Slider).disabled = True
        self.query_one("#count-slider", Slider).disabled = True
        mut_label.set_class(False, "locked")
        wc_label.set_class(True, "locked")
        count_label.set_class(True, "locked")
        mut_label.update(f"Mutation: [b]{self.mutation_percent}%[/b]")
        wc_label.update("Words: [b]locked in favorites[/b]")
        count_label.update("Suggestions: [b]locked in favorites[/b]")

    def _ensure_recipes(self) -> None:
        """Erzeugt Recipes fuer das aktuelle Theme, falls noch keine im Cache."""
        if self.theme_slug and self._theme_key() not in self._recipes:
            self._build_theme_stack()

    def _ensure_seed_recipes(self) -> None:
        """Erzeugt Recipes fuer den aktuellen Custom-Seed, falls noch keine im Cache."""
        if self._custom_seed and CUSTOM_SEED_SLUG not in self._recipes:
            self._recipes[CUSTOM_SEED_SLUG] = self._seed_recipes()

    def _fresh_recipes(self) -> None:
        """Verwirft die Recipes des aktuellen Themes/Seeds und erzeugt neue."""
        if self._variant_mode:
            self._reroll_variants()
            return
        if self._seed_mode and self._custom_seed:
            self._recipes[CUSTOM_SEED_SLUG] = self._seed_recipes()
            return
        if self.theme_slug:
            self._build_theme_stack()

    def _rerender(self) -> None:
        """Rendert die vorhandenen Recipes mit aktueller Mutation/Wortzahl neu.

        Erzeugt KEINE neuen Recipes - die Grundzutaten bleiben stabil, nur die
        Darstellung (Mutation, Wortzahl) aendert sich.
        """
        # "+" gibt es nur in der Favoriten-Ansicht - der Footer zieht nach.
        self.refresh_bindings()
        self._sync_field_bar()
        if self._favorites_mode:
            self._render_favorites()
            return
        if self._seed_mode:
            self._render_seeded()
            return
        if not self.theme_slug:
            return
        theme = self._current_theme()
        recipes = self._recipes.get(VARIANT_KEY if self._variant_mode else self._theme_key(), [])
        self._show(recipes, theme, self._empty_text())
        self._update_info()

    def _render_seeded(self) -> None:
        """Rendert die Custom-Seed-Recipes mit aktueller Mutation/Wortzahl."""
        if not self._custom_seed:
            return
        theme = self._seed_theme()
        recipes = self._recipes.get(CUSTOM_SEED_SLUG, [])
        empty = (
            "(no name passes the filters)"
            if recipes
            else f"(no seed yet - press {self._key_hint('edit_seed')})"
        )
        self._show(recipes, theme, empty)
        self._update_info()

    def _show(self, recipes: list[Recipe], theme: WordList, empty_text: str) -> None:
        """Rendert Recipes mit Filter und Sortierung in die Tabelle."""
        options = PresentOptions(
            word_count=self.word_count,
            mutation_chance=self.mutation_percent / 100.0,
            language=self.content_language,
            name_filter=self._name_filter,
            sort_by_score=self._sort_by_score,
            limit=self.suggestion_count,
        )
        shown = self.generator.present(recipes, theme, options)
        self._shown_recipes = [item.recipe for item in shown]
        self.suggestions = [item.suggestion for item in shown]
        table = self.query_one("#suggestions", DataTable)
        table.clear()
        if not shown:
            table.add_row("", empty_text, "", "", "", "", "", "")
            return
        kept = {favorite.slug for favorite in self.favorites}
        for i, item in enumerate(shown, 1):
            s = item.suggestion
            table.add_row(
                str(i),
                escape(s.name),
                s.slug,
                s.pattern.value,
                str(item.score),
                "*" if s.mutated else "",
                FAVORITE_MARK if s.slug in kept else "",
                escape(", ".join(item.worn)),
            )

    def _empty_text(self) -> str:
        """Was in einer leeren Liste steht - je nach Grund."""
        if self._method == Method.ACRONYM and not self._letters:
            return "(type up to three letters for the acronym)"
        if self._method == Method.ACRONYM and not self._current_theme().patterns:
            return "(no words for these letters in this theme)"
        if self._recipes.get(self._theme_key()):
            return "(no name passes the filters)"
        if self._method in (Method.COINED, Method.BLEND):
            return "(this theme has too few single words for this method)"
        return "(nothing to show for this theme)"

    def _render_favorites(self) -> None:
        """Zeigt die gespeicherten Favoriten rechts an - mit aktueller Mutation."""
        mutation = self.mutation_percent / 100.0
        self.suggestions = [self.generator.render_favorite(fav, mutation) for fav in self.favorites]
        self._shown_recipes = []
        table = self.query_one("#suggestions", DataTable)
        table.clear()
        if not self.suggestions:
            table.add_row("", "(no favorites yet)", "", "", "", "", "", "")
        else:
            for i, s in enumerate(self.suggestions, 1):
                score = sound_score(s.name, self.content_language)
                table.add_row(
                    str(i),
                    escape(s.name),
                    s.slug,
                    s.pattern.value,
                    str(score),
                    "*" if s.mutated else "",
                    FAVORITE_MARK,
                    "",
                )
        self._update_info()

    def _current_theme(self) -> WordList:
        """Das Theme der rechten Liste - in der Variantenansicht das des Ausgangstreffers."""
        if self._variant_mode and self._variant_theme is not None:
            return self._variant_theme
        return self._theme_view()

    def _mix_active(self) -> bool:
        """Ob die Themenansicht gerade zwei Themes kreuzt."""
        return bool(self._mix_partner) and self._mix_partner != self.theme_slug

    def _uses_partner(self) -> bool:
        """Ob der Mix-Partner in den Stapel eingeht - das Akronym kennt keinen."""
        return self._mix_active() and self._method != Method.ACRONYM

    def _theme_key(self) -> str:
        """Cache-Schluessel der Themenansicht - je Methode, Mix, Ton und Vorrat ein Stapel."""
        parts = [self.theme_slug]
        if self._method != Method.WORDS:
            parts.append(self._method.value)
        if self._uses_partner():
            parts.append(f"+{self._mix_partner}")
        if self._method == Method.ACRONYM:
            parts.append(self._letters)
        if self._tone:
            parts.append(f"tone={self._tone}")
        if self._theme_field():
            parts.append(f"field={self._field}")
        if self._name_filter.active:
            parts.append("pool")
        if self._name_filter.alliteration:
            parts.append("alliterate")
        return "|".join(parts)

    def _theme_view(self) -> WordList:
        """Das Theme der Themenansicht - bei Methode oder Mix ein virtuelles."""
        key = self._theme_key()
        if key not in self._stack_themes:
            self._build_theme_stack()
        return self._stack_themes[key]

    def _build_theme_stack(self) -> None:
        """Erzeugt Theme und Recipes der Themenansicht und legt beide in den Cache."""
        partner = self.generator.themes[self._mix_partner] if self._uses_partner() else None
        stack = self.generator.build_stack(
            StackRequest(
                theme=self.generator.themes[self.theme_slug],
                count=self._pool_count(),
                language=self.content_language,
                method=self._method,
                partner=partner,
                tone=self._tone,
                letters=self._letters,
                alliterate=self._name_filter.alliteration,
                field=self._theme_field(),
            )
        )
        key = self._theme_key()
        self._stack_themes[key] = stack.theme
        self._recipes[key] = stack.recipes

    def _field_names(self) -> tuple[str, ...]:
        """Wortfelder, die in der aktuellen Ansicht waehlbar sind.

        Sie kommen vom Theme und seinem Mix-Partner, beim eigenen Wort vom
        Partner-Theme. Varianten haengen an ihrem Treffer und kennen keine Auswahl.
        """
        if self._favorites_mode or self._variant_mode:
            return ()
        if self._seed_mode:
            return self._fields_of(self._seed_partner)
        return self._theme_view_fields()

    def _fields_of(self, *slugs: str) -> tuple[str, ...]:
        """Wortfelder dieser Themes, jedes einmal. Leere Slugs zaehlen nicht."""
        themes = self.generator.themes
        return tuple(dict.fromkeys(n for slug in slugs if slug for n in themes[slug].field_names))

    def _theme_view_fields(self) -> tuple[str, ...]:
        """Wortfelder der Themenansicht, egal welche Ansicht gerade offen ist."""
        return self._fields_of(self.theme_slug, self._mix_partner if self._uses_partner() else "")

    def _theme_field(self) -> str:
        """Das Wortfeld fuer den Stapel der Themenansicht.

        Haengt bewusst nicht an der offenen Ansicht: der Stapel wird auch aus dem
        Custom Seed heraus erneuert, sein Cache-Schluessel muss dann derselbe sein.
        """
        return self._field if self._field in self._theme_view_fields() else ""

    def _active_field(self) -> str:
        """Das gemerkte Wortfeld, wenn die aktuelle Ansicht es kennt - sonst leer."""
        return self._field if self._field in self._field_names() else ""

    def _field_options(self) -> list[tuple[Content, str]]:
        """Auswahl der Wortfelder. Eigene Themes koennen beliebige Kennungen haben."""
        return [
            (Content("Anything"), FIELD_ANY),
            *((Content(FIELD_LABELS.get(name, name)), name) for name in self._field_names()),
        ]

    def _sync_field_bar(self) -> None:
        """Zeigt die Wortfeld-Zeile nur, wo es Felder gibt, mit den Feldern der Ansicht."""
        names = self._field_names()
        self.query_one("#field-bar", Horizontal).set_class(not names, "hidden")
        if not names or names == self._shown_fields:
            return
        self._shown_fields = names
        select = self.query_one("#field-select", Select)
        select.set_options(self._field_options())
        select.value = self._active_field() or FIELD_ANY

    def _mix_options(self) -> list[tuple[Content, str]]:
        """Auswahl fuer den Mix: keiner, die Themes der Sprache, dann die der anderen.

        Ein Mix braucht keine Zusaetze, also auch keine gemeinsame Sprache -
        "Matterhorn Falke" geht. Fremdsprachige Themes tragen ihr Kuerzel.
        """
        options = [(Content("No mix"), MIX_NONE)]
        visible = self._visible_theme_slugs()
        for slug in visible:
            options.append((Content(self.generator.themes[slug].name), slug))
        for slug in self.theme_slugs:
            theme = self.generator.themes[slug]
            if slug in visible or slug.startswith(RANDOM_THEME_SLUG):
                continue
            options.append((Content(f"{theme.name} ({theme.language.upper()})"), slug))
        return options

    def action_vary_word(self) -> None:
        self._vary(VariantKeep.WORD)

    def action_vary_modifier(self) -> None:
        self._vary(VariantKeep.MODIFIER)

    def _vary(self, keep: VariantKeep) -> None:
        """Varianten des markierten Treffers: Wort oder Zusatz bleibt, der Rest wechselt.

        Geht aus einem Theme, aus dem Custom Seed und aus einer Variante heraus -
        so tastet man sich Schritt fuer Schritt an einen Namen heran. Favoriten
        tragen kein Recipe mehr und bleiben aussen vor.
        """
        if self._favorites_mode:
            self.notify("Favorites can't be varied - pick a theme", severity="warning")
            return
        if self._seed_mode:
            theme = self._seed_theme()
        elif self._variant_mode and self._variant_theme is not None:
            theme = self._variant_theme
        else:
            theme = self._theme_view()
        # Die angezeigte Reihenfolge zaehlt, nicht die gezogene - Filter und
        # Sortierung stellen die Liste um.
        recipes = self._shown_recipes
        row = self.query_one("#suggestions", DataTable).cursor_row
        if not 0 <= row < len(recipes):
            return
        base = recipes[row]
        variants = self.generator.generate_variant_recipes(
            base,
            theme,
            keep,
            count=self._pool_count(),
            language=self.content_language,
            tone=self._tone,
        )
        if not variants:
            self.notify("Nothing to vary here", severity="warning")
            return
        name = self.suggestions[row].name if row < len(self.suggestions) else base.theme_word
        self._seed_mode = False
        self._variant_mode = True
        self._variant_theme = theme
        self._variant_base = base
        self._variant_keep = keep
        self._variant_name = name
        self._recipes[VARIANT_KEY] = variants
        self.sub_title = f"variants of {name}"
        self._log_event(f"vary [b]{escape(name)}[/b], keep {keep.value}")
        self._rerender()
        self.query_one("#suggestions", DataTable).move_cursor(row=0)

    def _reroll_variants(self) -> None:
        """Neue Varianten vom selben Ausgangstreffer (Taste r, neue Vorschlagsanzahl)."""
        if self._variant_base is None or self._variant_theme is None:
            self._variant_mode = False
            return
        self._recipes[VARIANT_KEY] = self.generator.generate_variant_recipes(
            self._variant_base,
            self._variant_theme,
            self._variant_keep,
            count=self._pool_count(),
            language=self.content_language,
            tone=self._tone,
        )

    def _selected_suggestion(self) -> Suggestion | None:
        table = self.query_one("#suggestions", DataTable)
        if table.row_count == 0:
            return None
        row = table.cursor_row
        if 0 <= row < len(self.suggestions):
            return self.suggestions[row]
        return None

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        # Explizite Auswahl (Klick / Enter) - bei leerem Seed Dialog oeffnen.
        self._switch_theme(event.item.id or "", allow_dialog=True)

    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        # Reine Cursor-Bewegung (Pfeiltasten, oder gleichzeitig mit Klick) -
        # darf NICHT den Seed-Dialog oeffnen, sonst stapeln sich zwei Dialoge
        # uebereinander, weil ein Klick beide Events feuert.
        if event.item is None:
            return
        self._switch_theme(event.item.id or "", allow_dialog=False)

    def _switch_theme(self, item_id: str, *, allow_dialog: bool = True) -> None:
        # Virtueller "Favorites"-Eintrag - rechts die Favoriten anzeigen.
        if item_id == self.FAVORITES_ITEM_ID:
            if not self._favorites_mode:
                self._favorites_mode = True
                self._seed_mode = False
                self._variant_mode = False
                self.sub_title = "favorites"
                self._log_event("viewing [b]favorites[/b]")
                self._rerender()
            return
        # Virtueller "Custom Seed"-Eintrag - Eingabe abfragen, dann rendern.
        if item_id == self.CUSTOM_SEED_ITEM_ID:
            self._enter_seed_mode(allow_dialog=allow_dialog)
            return
        slug = self._slug_by_item_id.get(item_id)
        if slug is None:
            return
        was_special = self._favorites_mode or self._seed_mode or self._variant_mode
        self._favorites_mode = False
        self._seed_mode = False
        self._variant_mode = False
        if slug == self.theme_slug:
            # Gleiche Theme - nur noetig, wenn wir aus einer Sonderansicht kommen.
            if was_special:
                self.sub_title = slug
                self._rerender()
            return
        self.theme_slug = slug
        self.sub_title = slug
        self._apply_theme_default_mutation()
        self._log_event(f"theme -> [b]{escape(slug)}[/b]")
        # Vorhandene Recipes des Themes bleiben erhalten (Cache).
        self._ensure_recipes()
        self._rerender()

    def _enter_seed_mode(self, *, allow_dialog: bool = True) -> None:
        """Wechselt in den Custom-Seed-Mode - bei leerem Seed der Eingabedialog.

        `allow_dialog=False` schaltet das automatische Oeffnen des Dialogs ab.
        Wird vom Highlight-Handler verwendet, damit ein Klick (der zugleich
        Highlight + Select feuert) keine zwei gestapelten Dialoge erzeugt.
        """
        self._favorites_mode = False
        if not self._custom_seed:
            if allow_dialog:
                self.action_edit_seed()
            return
        self._variant_mode = False
        if not self._seed_mode:
            self._seed_mode = True
            self.sub_title = f"seed: {self._custom_seed}"
            self._log_event(f"seed mode [b]{escape(self._custom_seed)}[/b]")
        self._ensure_seed_recipes()
        self._rerender()

    def _apply_theme_default_mutation(self) -> None:
        """Setzt die Mutation auf den Theme-Default beim Wechsel (falls deklariert)."""
        theme = self.generator.themes[self.theme_slug]
        if theme.default_mutation is None:
            return
        value = max(0, min(100, theme.default_mutation - (theme.default_mutation % 5)))
        if value == self.mutation_percent:
            return
        self.mutation_percent = value
        self.query_one("#mutation-slider", Slider).value = value
        self._save_settings()

    def action_regenerate(self) -> None:
        if self._favorites_mode:
            self.notify("Favorites can't be regenerated", severity="warning")
            return
        if self._seed_mode and not self._custom_seed:
            self.action_edit_seed()
            return
        self._fresh_recipes()
        self._log_event("regenerated")
        self._rerender()

    def action_edit_seed(self) -> None:
        """Oeffnet den Eingabedialog fuer den Custom Seed."""
        # Doppelschutz: falls bereits ein Modal offen ist (z.B. der Dialog
        # selbst), nicht erneut pushen - sonst stapeln sich zwei.
        if len(self.screen_stack) > 1:
            return
        self.push_screen(
            TextInputScreen(
                title="Custom Seed",
                prompt='Your idea (e.g. "Sitemap" or "Link"):',
                initial=self._custom_seed,
                placeholder="Sitemap",
                validator=lambda s: None if s.strip() else "Please enter a word.",
                lang="en",
            ),
            callback=self._on_seed_entered,
        )

    def _on_seed_entered(self, raw: str | None) -> None:
        """Speichert den eingegebenen Seed und rendert die Vorschlaege."""
        if raw is None:
            # Abbruch - wenn vorher kein Seed existierte und der User noch
            # nicht im Seed-Mode war, einfach nichts tun.
            return
        seed = raw.strip()
        if not seed:
            return
        changed = seed != self._custom_seed
        self._custom_seed = seed
        if changed:
            # Neuer Seed => alte Recipes verwerfen.
            self._recipes.pop(CUSTOM_SEED_SLUG, None)
            # Label in der Theme-Liste aktualisieren.
            self._refresh_seed_label()
        self._seed_mode = True
        self._favorites_mode = False
        self._variant_mode = False
        # Die Liste links markiert jetzt den Custom Seed statt des alten Themes.
        self.query_one("#theme-list", ListView).index = 1
        self.sub_title = f"seed: {seed}"
        self._log_event(f"seed -> [b]{escape(seed)}[/b]")
        self._save_settings()
        self._ensure_seed_recipes()
        self._rerender()

    def _refresh_seed_label(self) -> None:
        """Aktualisiert den 'Custom Seed: <seed>'-Eintrag in der Theme-Liste."""
        try:
            seed_item = self.query_one(f"#{self.CUSTOM_SEED_ITEM_ID}", ListItem)
        except Exception:
            return
        label = f"Custom Seed: {self._custom_seed}" if self._custom_seed else "Custom Seed"
        for child in seed_item.query(Static):
            child.update(label)
            break

    def action_copy_slug(self) -> None:
        s = self._selected_suggestion()
        if s is None:
            return
        # copy_to_clipboard reicht den Befehl ans Terminal bzw. den Browser
        # durch - funktioniert lokal, ueber SSH und web-gehostet (textual-web).
        self.copy_to_clipboard(s.slug)
        self.notify(f"Copied slug: {s.slug}", timeout=2)
        self._log_event(f"copied slug [b]{s.slug}[/b]")

    def action_copy_name(self) -> None:
        s = self._selected_suggestion()
        if s is None:
            return
        self.copy_to_clipboard(s.name)
        self.notify(f"Copied name: {s.name}", timeout=2, markup=False)
        self._log_event(f"copied name [b]{escape(s.name)}[/b]")

    def action_bump_mutation(self) -> None:
        is_special = self._favorites_mode or self._seed_mode
        if not is_special and not self._current_theme().mutate:
            self.notify("Mutation is locked for this theme", severity="warning")
            return
        # Bis 100 hoch, danach wieder bei 0 anfangen.
        at_top = self.mutation_percent >= 100
        new_value = 0 if at_top else min(100, self.mutation_percent + self.MUTATION_BUMP)
        self.mutation_percent = new_value
        slider = self.query_one("#mutation-slider", Slider)
        slider.value = new_value
        self._log_event(f"mutation -> [b]{new_value}%[/b]")
        self._save_settings()
        self._rerender()

    def on_slider_changed(self, event: Slider.Changed) -> None:
        new_value = int(event.value)
        # In der Favoriten-Ansicht sind Words/Suggestions gesperrt.
        if self._favorites_mode and event.slider.id != "mutation-slider":
            return
        if event.slider.id == "mutation-slider":
            if new_value == self.mutation_percent:
                return
            self.mutation_percent = new_value
            self._log_event(f"mutation -> [b]{new_value}%[/b]")
        elif event.slider.id == "wordcount-slider":
            if new_value == self.word_count:
                return
            self.word_count = new_value
            self._log_event(f"word count -> [b]{new_value}[/b]")
        elif event.slider.id == "count-slider":
            if new_value == self.suggestion_count:
                return
            self.suggestion_count = new_value
            self._log_event(f"suggestions -> [b]{new_value}[/b]")
            # Recipe-Cache aller Themes verwerfen - die Anzahl hat sich
            # geaendert, vorhandene Recipes passen nicht mehr.
            self._recipes.clear()
            self._ensure_recipes()
            self._ensure_seed_recipes()
            if self._variant_mode:
                self._reroll_variants()
        else:
            return
        self._save_settings()
        self._rerender()

    async def action_cycle_language(self) -> None:
        """Schaltet die Sprache weiter - dasselbe wie das Dropdown im Panel."""
        if len(self.languages) < 2:
            return
        index = self.languages.index(self.content_language)
        await self._apply_language(self.languages[(index + 1) % len(self.languages)])

    async def on_select_changed(self, event: Select.Changed) -> None:
        """Auswahlfelder im Settings-Panel: Sprache, Partner und Position des Seeds."""
        if not isinstance(event.value, str):
            return
        # set_options meldet einen Zwischenstand, der erst ankommt, wenn das Feld
        # schon auf dem endgueltigen Wert steht - den nicht als Auswahl werten.
        if str(event.value) != str(event.select.value):
            return
        if event.select.id == "language-select":
            await self._apply_language(event.value)
        elif event.select.id == "mix-select":
            mix = "" if event.value == MIX_NONE else event.value
            if mix == self._mix_partner or (mix and mix not in self.generator.themes):
                return
            self._mix_partner = mix
            self._apply_view_change(f"mix -> [b]{escape(mix) or 'none'}[/b]")
        elif event.select.id == "seed-partner-select":
            partner = "" if event.value == SEED_PARTNER_MODIFIERS else event.value
            if partner == self._seed_partner or (partner and partner not in self.generator.themes):
                return
            self._seed_partner = partner
            self._apply_seed_change(
                f"seed partner -> [b]{escape(partner) or 'adjectives & verbs'}[/b]"
            )
        elif event.select.id == "seed-position-select":
            position = self._coerce_position(event.value)
            if position == self._seed_position:
                return
            self._seed_position = position
            self._apply_seed_change(f"seed position -> [b]{position.value}[/b]")
        elif event.select.id == "method-select":
            method = self._coerce_method(event.value)
            if method == self._method:
                return
            self._method = method
            self.query_one("#letters-input", BarInput).set_class(method != Method.ACRONYM, "hidden")
            self._apply_view_change(f"method -> [b]{method.value}[/b]")
            if method == Method.ACRONYM and not self._letters:
                self.query_one("#letters-input", BarInput).focus()
        elif event.select.id == "tone-select":
            tone = "" if event.value == TONE_ANY else event.value
            if tone == self._tone or (tone and tone not in TONES):
                return
            self._tone = tone
            # Der Seed zieht Zusaetze - mit neuem Ton neue Recipes.
            self._recipes.pop(CUSTOM_SEED_SLUG, None)
            self._ensure_seed_recipes()
            self._apply_view_change(f"tone -> [b]{tone or 'any'}[/b]")
        elif event.select.id == "field-select":
            name = "" if event.value == FIELD_ANY else event.value
            if name == self._active_field() or (name and name not in self._field_names()):
                return
            self._field = name
            # Der Partner des eigenen Worts hat jetzt andere Woerter.
            self._recipes.pop(CUSTOM_SEED_SLUG, None)
            self._ensure_seed_recipes()
            self._apply_view_change(f"app field -> [b]{escape(name) or 'any'}[/b]")
        elif event.select.id == "syllable-select":
            syllables = self._coerce_syllables(event.value)
            if syllables == self._name_filter.max_syllables:
                return
            self._set_filter(
                dataclasses.replace(self._name_filter, max_syllables=syllables),
                f"max syllables -> [b]{syllables or 'any'}[/b]",
            )

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        """Alliteration und Sortierung in der Methodenleiste."""
        if event.checkbox.id == "alliteration-check":
            if event.value == self._name_filter.alliteration:
                return
            self._set_filter(
                dataclasses.replace(self._name_filter, alliteration=event.value),
                f"alliteration -> [b]{'on' if event.value else 'off'}[/b]",
            )
        elif event.checkbox.id == "sort-check":
            if event.value == self._sort_by_score:
                return
            self._sort_by_score = event.value
            self._log_event(f"sort by sound -> [b]{'on' if event.value else 'off'}[/b]")
            self._save_settings()
            self._rerender()

    def on_input_changed(self, event: Input.Changed) -> None:
        """Akronym-Buchstaben und Anfangsbuchstaben-Filter, bei jedem Tastendruck."""
        if event.input.id == "letters-input":
            letters = normalize_letters(event.value)
            if letters == self._letters:
                return
            self._letters = letters
            if self._method == Method.ACRONYM:
                self._apply_view_change(f"acronym -> [b]{letters.upper() or '-'}[/b]")
            else:
                self._save_settings()
        elif event.input.id == "initial-input":
            initial = self._clean_initial(event.value)
            if initial == self._name_filter.initial:
                return
            self._set_filter(
                dataclasses.replace(self._name_filter, initial=initial),
                f"starts with -> [b]{initial.upper() or 'any'}[/b]",
            )

    def _set_filter(self, name_filter: NameFilter, log_text: str) -> None:
        """Neuer Filter. Aendert sich der Vorrat oder die Alliteration, neue Recipes."""
        old = self._name_filter
        self._name_filter = name_filter
        if (old.active, old.alliteration) != (name_filter.active, name_filter.alliteration):
            self._recipes.pop(CUSTOM_SEED_SLUG, None)
            self._ensure_seed_recipes()
            if self._variant_mode:
                self._reroll_variants()
        self._ensure_recipes()
        self._log_event(log_text)
        self._save_settings()
        self._rerender()

    def _apply_view_change(self, log_text: str) -> None:
        """Methode, Mix, Ton oder Akronym geaendert: Varianten enden, Stapel neu, speichern."""
        if self._variant_mode:
            self._variant_mode = False
            self.sub_title = self.theme_slug
            # Kam die Variante aus dem eigenen Wort, steht die Liste noch dort.
            self.query_one("#theme-list", ListView).index = self._list_index_of_theme()
        self._ensure_recipes()
        self._log_event(log_text)
        self._save_settings()
        self._rerender()

    def _apply_seed_change(self, log_text: str) -> None:
        """Partner oder Position des Seeds geaendert: neue Recipes, speichern, neu zeichnen."""
        self._recipes.pop(CUSTOM_SEED_SLUG, None)
        self._ensure_seed_recipes()
        self._log_event(log_text)
        self._save_settings()
        self._rerender()

    async def _apply_language(self, language: str) -> None:
        """Uebernimmt eine neue Sprache: Liste, Modifier und Vorschlaege ziehen nach."""
        if language == self.content_language or language not in self.languages:
            return
        self.content_language = language
        # Das Dropdown nachziehen, falls der Wechsel von der Taste kam. Ein
        # erneutes Changed-Event laeuft oben in den Frueh-Return.
        self.query_one("#language-select", Select).value = language
        # Die Recipes tragen die Modifier der alten Sprache - alle verwerfen.
        # Varianten haengen an einem Treffer der alten Sprache, sie enden hier.
        self._recipes.clear()
        if self._variant_mode:
            self._variant_mode = False
            self.sub_title = self.theme_slug
        visible = self._visible_theme_slugs()
        if not visible:
            return
        self.query_one("#themes-title", Static).update(self._themes_title())
        list_view = self.query_one("#theme-list", ListView)
        await list_view.clear()
        await list_view.extend(self._theme_items())
        # Faellt das aktive Theme aus der Sprache, uebernimmt das erste sichtbare.
        # Favoriten- und Seed-Ansicht haengen an keinem Theme und bleiben stehen -
        # vorher warf ein Sprachwechsel den Seed zurueck ins Random-Theme.
        in_theme_view = not (self._favorites_mode or self._seed_mode)
        if self.theme_slug not in visible:
            self.theme_slug = visible[0]
            if in_theme_view:
                self.sub_title = self.theme_slug
                self._apply_theme_default_mutation()
        if self._favorites_mode:
            list_view.index = 0
        elif self._seed_mode:
            list_view.index = 1
        else:
            list_view.index = 2 + visible.index(self.theme_slug)
        # Das Partner-Theme muss in der neuen Sprache sichtbar sein, sonst
        # zurueck auf Adjektive und Verben.
        if self._seed_partner and self._seed_partner not in visible:
            self._seed_partner = ""
        partner_select = self.query_one("#seed-partner-select", Select)
        partner_select.set_options(self._partner_options())
        partner_select.value = self._seed_partner or SEED_PARTNER_MODIFIERS
        # Der Mix-Partner bleibt - ein Mix braucht keine gemeinsame Sprache. Nur
        # die Reihenfolge der Auswahl zieht nach.
        mix_select = self.query_one("#mix-select", Select)
        mix_select.set_options(self._mix_options())
        mix_select.value = self._mix_partner or MIX_NONE
        self._ensure_recipes()
        self._ensure_seed_recipes()
        self._log_event(f"language -> [b]{self.content_language}[/b]")
        self._save_settings()
        self._rerender()

    def action_cycle_theme(self) -> None:
        themes = sorted(self.available_themes)
        if not themes:
            return
        try:
            idx = themes.index(self.theme)
        except ValueError:
            idx = -1
        self.theme = themes[(idx + 1) % len(themes)]
        self._log_event(f"theme -> [b]{self.theme}[/b]")
        self._update_info()

    def action_toggle_favorite(self) -> None:
        if self._favorites_mode:
            self._remove_favorite_at_cursor()
            return
        s = self._selected_suggestion()
        if s is None:
            return
        existing = next((f for f in self.favorites if f.slug == s.slug), None)
        if existing is not None:
            self.favorites.remove(existing)
            self.notify(f"Removed favorite: {s.name}", markup=False)
            self._log_event(f"unfav [b]{escape(s.name)}[/b]")
        else:
            self.favorites.append(s)
            self.notify(f"Added favorite: {s.name}", markup=False)
            self._log_event(f"fav [b]{escape(s.name)}[/b]")
        table = self.query_one("#suggestions", DataTable)
        mark = "" if existing is not None else FAVORITE_MARK
        table.update_cell_at(Coordinate(table.cursor_row, FAVORITE_COLUMN), mark)
        self._save_settings()
        self._update_info()

    def _remove_favorite_at_cursor(self) -> None:
        """Entfernt den Favoriten in der Cursor-Zeile (nur Favoriten-Ansicht)."""
        table = self.query_one("#suggestions", DataTable)
        row = table.cursor_row
        if not 0 <= row < len(self.favorites):
            return
        removed = self.favorites.pop(row)
        self.notify(f"Removed favorite: {removed.name}", markup=False)
        self._log_event(f"unfav [b]{escape(removed.name)}[/b]")
        self._save_settings()
        self._rerender()

    def action_open_favorites(self) -> None:
        self.push_screen(FavoritesScreen(self.favorites))

    def action_add_custom_favorite(self) -> None:
        """Oeffnet einen Eingabedialog, um einen eigenen Namen als Favorit zu speichern."""
        self.push_screen(
            TextInputScreen(
                title="Add custom idea",
                prompt="Codename to save as favorite:",
                placeholder="e.g. Sitemap Pioneer",
                validator=self._validate_custom_favorite,
                lang="en",
            ),
            callback=self._on_custom_favorite_entered,
        )

    def _validate_custom_favorite(self, raw: str) -> str | None:
        """Pruefung fuer den Eingabedialog: nicht leer, kein Duplikat."""
        text = raw.strip()
        if not text:
            return "Please enter a name."
        slug = slugify(text)
        if not slug:
            return "Name must contain at least one letter or digit."
        if any(f.slug == slug for f in self.favorites):
            return "A favorite with this name already exists."
        return None

    def _on_custom_favorite_entered(self, raw: str | None) -> None:
        """Fuegt den eingegebenen Namen als Favorit hinzu und persistiert."""
        if raw is None:
            return
        name = raw.strip()
        if not name:
            return
        slug = slugify(name)
        if not slug:
            return
        suggestion = Suggestion(
            name=name,
            slug=slug,
            pattern=Pattern.THEME_ONLY,
            mutated=False,
            source_words=(name,),
        )
        self.favorites.append(suggestion)
        self.notify(f"Added favorite: {name}", markup=False)
        self._log_event(f"fav [b]{escape(name)}[/b]")
        self._save_settings()
        if self._favorites_mode:
            self._rerender()
        else:
            self._update_info()

    @property
    def vim_navigation(self) -> bool:
        """Ob die Vim-Navigation in der Vorschlagstabelle aktiv ist."""
        return self._vim_navigation

    def _apply_keymap(self, settings: dict[str, object]) -> None:
        """Bindet die Tasten der aktiven Belegung (Stil, Vim, eigene Belegungen).

        Class-level BINDINGS scheiden aus: der Stil steht erst fest, wenn die
        Einstellungen geladen sind. Welche Taste welche Aktion ausloest, steht
        in `codename_generator.keymap`, die Mechanik in `textual_widgets.keymap`.
        """
        resolved = keymap.resolve(settings)
        self._keymap_problems = resolved.problems
        self._keymap = dict(resolved.bindings)
        for action, binding in resolved.bindings.items():
            self._bindings.bind(
                ",".join(binding.keys),
                action,
                keymap.LABELS.get(action, action),
                key_display=keymap.key_display(binding.keys[0]),
                show=binding.show,
                priority=binding.priority,
            )
        # BindingsMap.bind() kennt kein tooltip - nachtraeglich per replace.
        for key, bindings in self._bindings.key_to_bindings.items():
            for index, bound in enumerate(bindings):
                tooltip = keymap.TOOLTIPS.get(bound.action)
                if tooltip:
                    self._bindings.key_to_bindings[key][index] = dataclasses.replace(
                        bound, tooltip=tooltip
                    )

    def _key_hint(self, action: str) -> str:
        """Die Taste einer Aktion, so wie sie in einer Meldung stehen soll.

        Meldungen duerfen keine Taste fest eingebaut haben - sie haengt am Stil
        und an den eigenen Belegungen. Leer, wenn die Aktion keine Taste hat.
        """
        binding = self._keymap.get(action)
        return keymap.key_display(binding.keys[0]) if binding else ""

    def _log_settings_problem(self) -> None:
        """Meldet eine defekte settings.json und wo ihr Inhalt jetzt liegt."""
        kept = self._settings_store.set_aside
        if kept is None:
            return
        self._log_event(
            f"[yellow]settings.json was damaged[/yellow] - kept as {escape(str(kept))}, "
            "starting with defaults"
        )
        self.notify(
            f"settings.json was damaged. Your favorites are still in {kept.name}",
            severity="warning",
            timeout=15,
            markup=False,
        )

    def _log_user_themes(self) -> None:
        """Meldet geladene eigene Themes und jede Datei, die nicht geladen werden konnte."""
        own = sum(1 for theme in self.generator.themes.values() if theme.custom)
        if own:
            self._log_event(f"{own} own theme(s) from {escape(str(wordlist.USER_THEMES_DIR))}")
        for problem in self.generator.load_errors:
            self._log_event(f"[yellow]own theme skipped[/yellow] - {escape(problem)}")
        if self.generator.load_errors:
            self.notify(
                f"{len(self.generator.load_errors)} own theme(s) skipped - see the log",
                severity="warning",
            )

    def _log_keymap_problems(self) -> None:
        """Meldet, was beim Zusammenbau der Tastenbelegung auffiel.

        Etwa eine eigene Belegung mit unbekannter Aktion, oder eine Taste, die
        die Vim-Navigation verdeckt - beides waere sonst unsichtbar.
        """
        for problem in self._keymap_problems:
            self._log_event(f"[yellow]keys:[/yellow] {escape(problem.message)}")

    def action_show_about(self) -> None:
        self.push_screen(
            AboutScreen(
                app_name="codename-generator",
                version=__version__,
                author=__author__,
                release=__year__,
                description=(
                    "Project codenames from curated themes,\nyour own word and phonetic mutations"
                ),
                license="Apache-2.0",
                lang="en",
                url="https://github.com/michaelblaess/codename-generator",
            )
        )

    def action_keymap_overview(self) -> None:
        """Zeigt die geltende Belegung - aus derselben Aufloesung wie die Bindung."""
        settings = self._settings_store.load()
        self.push_screen(
            KeymapScreen(
                keymap.resolve(settings),
                keymap.style_from_settings(settings),
                self.vim_navigation,
            )
        )

    def action_show_settings(self) -> None:
        self.push_screen(
            CodenameSettingsScreen(self._settings_store.load(), lang="en"),
            callback=self._on_settings_closed,
        )

    def _on_settings_closed(self, result: dict[str, object] | None) -> None:
        """Uebernimmt den Dialog per vollem Merge - kein Feld kann durchrutschen."""
        if result is None:
            return
        before = self._settings_store.load()
        data = dict(before)
        data.update(result)
        self._store_settings(data)
        changed = any(before.get(key) != data.get(key) for key in ("keymap_style", "keymap_vim"))
        if changed:
            self._log_event("keyboard settings saved - they apply after a restart")
            self.notify("Keyboard settings saved - they apply after a restart")

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Blendet Aktionen im Footer aus, wenn sie im aktuellen Modus keinen Sinn ergeben."""
        # ModalScreen-Isolation: bei offenem Modal alle App-Shortcuts abschalten.
        if len(self.screen_stack) > 1:
            return None
        # "+" gibt es nur in der Favoriten-Ansicht. False blendet aus, None
        # liesse die Taste ausgegraut im Footer stehen.
        return action != "add_custom_favorite" or self._favorites_mode

    def on_suggestions_table_right_clicked(self, event: SuggestionsTable.RightClicked) -> None:
        """Oeffnet das Kontextmenue fuer die rechtsgeklickte Vorschlagszeile."""
        if len(self.screen_stack) > 1:
            return
        if not 0 <= event.row < len(self.suggestions):
            return
        suggestion = self.suggestions[event.row]
        is_fav = self._favorites_mode or any(f.slug == suggestion.slug for f in self.favorites)
        items = [
            ContextMenuItem("copy_slug", "Copy slug", shortcut="c"),
            ContextMenuItem("copy_name", "Copy name", shortcut="n"),
            ContextMenuItem.separator(),
            ContextMenuItem(
                "toggle_favorite",
                "Remove favorite" if is_fav else "Add favorite",
                icon="★" if is_fav else "☆",
                shortcut="f",
            ),
        ]
        if self._favorites_mode:
            # In der Favoriten-Ansicht: manuellen Idea-Eintrag hinzufuegen.
            items.append(ContextMenuItem.separator())
            items.append(ContextMenuItem("add_custom_favorite", "Add custom idea...", shortcut="+"))
        else:
            # "Regenerate" gibt es nur fuer echte Themes/Custom-Seed.
            items.append(ContextMenuItem.separator())
            items.append(ContextMenuItem("regenerate", "Regenerate all", shortcut="r"))
        self.push_screen(
            ContextMenuScreen(items, at=(event.screen_x, event.screen_y)),
            callback=self._on_context_action,
        )

    def _on_context_action(self, action_id: str | None) -> None:
        """Fuehrt die im Kontextmenue gewaehlte Aktion aus."""
        if action_id == "copy_slug":
            self.action_copy_slug()
        elif action_id == "copy_name":
            self.action_copy_name()
        elif action_id == "toggle_favorite":
            self.action_toggle_favorite()
        elif action_id == "regenerate":
            self.action_regenerate()
        elif action_id == "add_custom_favorite":
            self.action_add_custom_favorite()


def _reset_mouse_tracking() -> None:
    """Schaltet Maus-Tracking nach App-Ende explizit ab.

    Unter Windows laesst Textuals Teardown gelegentlich Maus-Tracking-Modi
    aktiv - danach landet bei jeder Mausbewegung Steuerzeichen-Muell
    (z.B. `[555;114;57M`) in der Shell. Dieser Reset ist idempotent: sind
    die Modi bereits aus, bewirken die Sequenzen nichts.
    """
    if not sys.stdout.isatty():
        return
    # ?1000/?1002/?1003 = Maus-Tracking-Modi, ?1006/?1015 = erweitertes Encoding
    sys.stdout.write("\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1006l\x1b[?1015l")
    sys.stdout.flush()


def run_tui() -> None:
    try:
        CodenameApp().run()
    finally:
        _reset_mouse_tracking()


__all__ = ["RANDOM_THEME_SLUG", "CodenameApp", "run_tui"]
