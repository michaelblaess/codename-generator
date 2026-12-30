from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

_DATA_ROOT = Path(__file__).parent / "data"

# Eigene Themes des Benutzers, neben settings.json. Modulattribut statt
# Konstante im Aufruf, damit Tests den Ordner umbiegen koennen.
USER_THEMES_DIR = Path.home() / ".codename-generator" / "themes"

# Sprache, die gilt wenn ein YAML kein `language` setzt. Auch der Fallback,
# wenn eine Sprache keine eigenen Modifier-Pools mitbringt.
DEFAULT_LANGUAGE = "en"

# Themes, deren Woerter Eigennamen sind (Goetter, Rennpferde, Berge),
# gehoeren keiner Sprache an. Sie erscheinen in jeder Sprache und bekommen die
# Modifier der gerade gewaehlten - "Stiller Secretariat" statt "Silent
# Secretariat", wenn Deutsch aktiv ist.
NEUTRAL_LANGUAGE = "neutral"

# Trennzeichen fuer das Genus eines Theme-Worts: "Falke|m". Nur Sprachen mit
# Adjektivflexion (Deutsch) brauchen das, alle anderen lassen es weg.
_GENDER_SEPARATOR = "|"
_VALID_GENDERS = frozenset({"m", "f", "n", "p"})

# Toene, mit denen Modifier markiert werden (`tones:` im YAML). Die Reihenfolge
# ist die Anzeige-Reihenfolge in TUI und Web.
TONES: tuple[str, ...] = ("dark", "bright", "noble", "swift", "calm", "fierce")


@dataclass(frozen=True)
class WordList:
    slug: str
    name: str
    description: str
    words: tuple[str, ...]
    # Optionale Theme-Overrides - leeres Tuple bedeutet "globalen Pool nutzen".
    adjectives: tuple[str, ...] = field(default_factory=tuple)
    verbs: tuple[str, ...] = field(default_factory=tuple)
    patterns: tuple[str, ...] = field(default_factory=tuple)
    # mutate: schaltet phonetische Mutation fuer dieses Theme ab wenn False.
    mutate: bool = True
    # default_mutation: Start-Mutationswert in Prozent beim Wechsel zum Theme.
    default_mutation: int | None = None
    # language: bestimmt die Modifier-Pools und die Flexionsregeln.
    language: str = DEFAULT_LANGUAGE
    # genders: parallel zu `words`, leerer String wenn ein Wort kein Genus hat.
    genders: tuple[str, ...] = field(default_factory=tuple)
    # tones: Ton -> Woerter dieses Tons, als Paare, damit die Klasse hashbar bleibt.
    tones: tuple[tuple[str, tuple[str, ...]], ...] = field(default_factory=tuple)
    # fields: Wortfeld -> seine Woerter ("time" -> Tock, Dial ...). `words` ist die
    # Vereinigung aller Felder, `only_field` schraenkt ein Theme auf eines ein.
    fields: tuple[tuple[str, tuple[str, ...]], ...] = field(default_factory=tuple)
    # suffixes: Namensendungen, die ohne Leerzeichen anschliessen ("Tock" + "well").
    suffixes: tuple[str, ...] = field(default_factory=tuple)
    # overused: abgegriffene Namensteile, vor denen das Theme warnt. "smart" meint
    # ein ganzes Wort, "-ify" ein Wortende, "my-" einen Wortanfang.
    overused: tuple[str, ...] = field(default_factory=tuple)
    # custom: stammt aus dem Benutzerordner, nicht aus dem Paket.
    custom: bool = False

    def words_for_tone(self, tone: str) -> tuple[str, ...]:
        """Woerter mit diesem Ton, in der Reihenfolge von `words` (leer wenn keins)."""
        tagged = next((words for name, words in self.tones if name == tone), ())
        if not tagged:
            return ()
        wanted = set(tagged)
        return tuple(word for word in self.words if word in wanted)

    @property
    def field_names(self) -> tuple[str, ...]:
        """Kennungen der Wortfelder, in der Reihenfolge der Datei."""
        return tuple(name for name, _ in self.fields)

    def gender_of(self, word: str) -> str:
        """Liefert das Genus eines Theme-Worts (leer wenn unbekannt)."""
        if not self.genders:
            return ""
        try:
            index = self.words.index(word)
        except ValueError:
            return ""
        return self.genders[index] if index < len(self.genders) else ""


def only_field(theme: WordList, name: str) -> WordList:
    """Das Theme mit den Woertern eines Wortfelds. Kennt es das Feld nicht, bleibt es ganz."""
    words = next((words for key, words in theme.fields if key == name), ())
    if not words:
        return theme
    genders = tuple(theme.gender_of(word) for word in words)
    return replace(theme, words=words, genders=genders if any(genders) else ())


def _load_yaml(path: Path) -> dict[str, object]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"YAML root must be a mapping: {path}")
    return data


def _str_tuple(raw: object) -> tuple[str, ...]:
    """Konvertiert einen YAML-Wert in ein Tuple von Strings (leer wenn keine Liste)."""
    if not isinstance(raw, list):
        return ()
    return tuple(str(item) for item in raw)


@dataclass(frozen=True)
class _ParsedWords:
    words: tuple[str, ...]
    genders: tuple[str, ...]


def _split_gender(entry: str) -> tuple[str, str]:
    """Zerlegt einen Wort-Eintrag in Wort und Genus ("Falke|m" -> Falke, m)."""
    word, separator, gender = entry.partition(_GENDER_SEPARATOR)
    if not separator:
        return entry.strip(), ""
    marker = gender.strip().lower()
    return word.strip(), marker if marker in _VALID_GENDERS else ""


def _parse_words(raw: object, path: Path) -> _ParsedWords:
    """Liest die `words`-Liste inklusive optionaler Genus-Marker."""
    if not isinstance(raw, list):
        raise ValueError(f"'words' must be a list in {path}")
    pairs = [_split_gender(str(item)) for item in raw]
    return _ParsedWords(
        words=tuple(word for word, _ in pairs),
        genders=tuple(gender for _, gender in pairs) if any(g for _, g in pairs) else (),
    )


@dataclass(frozen=True)
class _ParsedFields:
    words: _ParsedWords
    fields: tuple[tuple[str, tuple[str, ...]], ...]


def _parse_fields(raw: object, base: _ParsedWords, path: Path) -> _ParsedFields:
    """Liest `fields` und vereinigt seine Woerter mit `words`, jedes Wort einmal.

    Ein Wort darf in mehreren Feldern stehen, sein Genus kommt vom ersten
    Eintrag, der eines nennt.
    """
    if raw is None:
        return _ParsedFields(words=base, fields=())
    if not isinstance(raw, dict):
        raise ValueError(f"'fields' must be a mapping in {path}")
    genders = dict(zip(base.words, base.genders or ("",) * len(base.words), strict=True))
    fields: list[tuple[str, tuple[str, ...]]] = []
    for name, entries in raw.items():
        parsed = _parse_words(entries, path)
        marks = parsed.genders or ("",) * len(parsed.words)
        for word, gender in zip(parsed.words, marks, strict=True):
            genders[word] = genders.get(word) or gender
        fields.append((str(name), tuple(dict.fromkeys(parsed.words))))
    marks = tuple(genders.values())
    return _ParsedFields(
        words=_ParsedWords(words=tuple(genders), genders=marks if any(marks) else ()),
        fields=tuple(fields),
    )


def _parse_tones(
    raw: object, words: tuple[str, ...], path: Path
) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Liest die `tones`-Abbildung und prueft sie gegen die Wortliste.

    Ein unbekannter Ton oder ein Wort, das nicht in `words` steht, ist ein
    Pflegefehler - der faellt beim Laden auf, nicht erst als leerer Filter.
    """
    if raw is None:
        return ()
    if not isinstance(raw, dict):
        raise ValueError(f"'tones' must be a mapping in {path}")
    known = set(words)
    result: list[tuple[str, tuple[str, ...]]] = []
    for tone in TONES:
        if tone not in raw:
            continue
        tagged = _str_tuple(raw[tone])
        unknown = [word for word in tagged if word not in known]
        if unknown:
            raise ValueError(f"tone '{tone}' in {path} names unknown words: {unknown}")
        result.append((tone, tagged))
    extra = sorted(str(key) for key in raw if key not in TONES)
    if extra:
        raise ValueError(f"unknown tones in {path}: {extra}")
    return tuple(result)


def _wordlist_from_path(path: Path, language: str = DEFAULT_LANGUAGE) -> WordList:
    data = _load_yaml(path)
    fielded = _parse_fields(data.get("fields"), _parse_words(data.get("words", []), path), path)
    parsed = fielded.words
    return WordList(
        slug=path.stem,
        name=str(data.get("name", path.stem)),
        description=str(data.get("description", "")),
        words=parsed.words,
        adjectives=_str_tuple(data.get("adjectives")),
        verbs=_str_tuple(data.get("verbs")),
        patterns=_str_tuple(data.get("patterns")),
        mutate=bool(data.get("mutate", True)),
        default_mutation=_optional_int(data.get("default_mutation")),
        language=str(data.get("language", language)),
        genders=parsed.genders,
        tones=_parse_tones(data.get("tones"), parsed.words, path),
        fields=fielded.fields,
        suffixes=_str_tuple(data.get("suffixes")),
        overused=_str_tuple(data.get("overused")),
    )


def _optional_int(raw: object) -> int | None:
    """Konvertiert einen YAML-Wert in int oder None."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return int(raw)
    return None


def load_themes() -> dict[str, WordList]:
    """Lade alle Theme-Wortlisten aus data/themes/.

    Die Sprache steht im YAML (`language`), nicht im Pfad - Themes liegen
    weiterhin flach nebeneinander.
    """
    root = _DATA_ROOT / "themes"
    return {p.stem: _wordlist_from_path(p) for p in sorted(root.glob("*.yaml"))}


@dataclass(frozen=True)
class UserThemes:
    """Ergebnis beim Laden des Benutzerordners: geladene Themes und Fehler je Datei."""

    themes: dict[str, WordList]
    errors: tuple[str, ...]


def load_user_themes(root: Path, taken: frozenset[str] = frozenset()) -> UserThemes:
    """Lade eigene Themes aus einem Ordner des Benutzers.

    Eine kaputte Datei bricht nicht das Programm ab, sie landet mit Grund in
    `errors`. Ein Slug, den das Paket schon belegt (`taken`), wird nicht
    ueberschrieben, sondern ebenfalls gemeldet. Fehlt der Ordner, ist das
    kein Fehler - die meisten Benutzer haben keinen.
    """
    if not root.is_dir():
        return UserThemes(themes={}, errors=())
    themes: dict[str, WordList] = {}
    errors: list[str] = []
    languages = (*available_languages(), NEUTRAL_LANGUAGE)
    for path in sorted(root.glob("*.yaml")):
        if path.stem in taken:
            errors.append(f"{path.name}: the name '{path.stem}' is taken by a built-in theme")
            continue
        try:
            theme = _wordlist_from_path(path)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            errors.append(f"{path.name}: {exc}")
            continue
        if not any(theme.words):
            errors.append(f"{path.name}: no words")
            continue
        if not all(theme.words):
            errors.append(f"{path.name}: 'words' has an empty entry")
            continue
        if theme.language not in languages:
            # Sonst laedt das Theme, taucht aber in keiner Sprache der Liste auf.
            errors.append(
                f"{path.name}: unknown language '{theme.language}' (use {', '.join(languages)})"
            )
            continue
        themes[path.stem] = replace(theme, custom=True)
    return UserThemes(themes=themes, errors=tuple(errors))


def available_languages() -> tuple[str, ...]:
    """Sprachen, fuer die eigene Modifier-Pools existieren (data/modifiers/<lang>/)."""
    root = _DATA_ROOT / "modifiers"
    return tuple(sorted(p.name for p in root.iterdir() if p.is_dir()))


def load_modifiers(language: str = DEFAULT_LANGUAGE) -> dict[str, WordList]:
    """Lade die Modifier-Wortlisten einer Sprache aus data/modifiers/<lang>/.

    Fehlt der Sprachordner, kommen die Pools der Default-Sprache zurueck.
    """
    root = _DATA_ROOT / "modifiers" / language
    if not root.is_dir():
        root = _DATA_ROOT / "modifiers" / DEFAULT_LANGUAGE
        language = DEFAULT_LANGUAGE
    return {p.stem: _wordlist_from_path(p, language) for p in sorted(root.glob("*.yaml"))}


def load_all_modifiers() -> dict[str, dict[str, WordList]]:
    """Lade die Modifier-Pools aller Sprachen, gebuendelt als Sprache -> Rolle."""
    return {language: load_modifiers(language) for language in available_languages()}
