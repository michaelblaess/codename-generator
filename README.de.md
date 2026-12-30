# codename-generator

<p align="center">
  <img src="docs/flags/gb.svg" height="13" alt=""> <a href="README.md">English</a> ·
  <img src="docs/flags/de.svg" height="13" alt=""> <b>Deutsch</b>
</p>

---

<p align="center">
  <img src="docs/banner.jpg" alt="codename-generator - sieben Karten mit je einem Symbol und einem eigenen Decknamen" width="100%">
</p>

[![Stars](https://img.shields.io/github/stars/michaelblaess/codename-generator?logo=github&logoColor=white&color=yellow)](https://github.com/michaelblaess/codename-generator/stargazers)
[![Forks](https://img.shields.io/github/forks/michaelblaess/codename-generator?logo=github&logoColor=white&color=brightgreen)](https://github.com/michaelblaess/codename-generator/network/members)
[![Issues](https://img.shields.io/github/issues/michaelblaess/codename-generator?logo=github&logoColor=white&color=red)](https://github.com/michaelblaess/codename-generator/issues)
[![Pull Requests](https://img.shields.io/github/issues-pr/michaelblaess/codename-generator?logo=github&logoColor=white&color=blueviolet)](https://github.com/michaelblaess/codename-generator/pulls)
[![Last Commit](https://img.shields.io/github/last-commit/michaelblaess/codename-generator?logo=git&logoColor=white)](https://github.com/michaelblaess/codename-generator/commits/main)
[![CI](https://github.com/michaelblaess/codename-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/michaelblaess/codename-generator/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.13-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Themes](https://img.shields.io/badge/themes-27-yellow)](src/codename_generator/data/themes)

Ein Codename-Generator für das Terminal. Wähle ein Thema (griechische Götter, Rennpferde, Edelsteine, Sternbilder, ...) und erhalte einen Stapel einzigartiger Vorschläge (10 bis 40, frei wählbar), kombiniert mit Adjektiv- oder Verb-Modifikatoren und optionalen phonetischen Mutationen.

## Themen

Griechische Götter · Ägyptische Götter · Nordische Götter · Sternbilder · Tierkreiszeichen · Tiere · Gefährliche Tiere · Rennpferde · Blumen · Edelsteine · Berge · Pilze · Historische Schiffe · Wahrzeichen · Dev · Flugsicherung · Game titles · App names · Random (gepoolt)

Deutsche Themen (`language: de`): Tierwelt · Sagenwesen · Wetter und Landschaft · Spieletitel · App-Namen · Random (DE)

Themen, deren Wörter Eigennamen sind (griechische/ägyptische/nordische Götter,
Rennpferde, Berge, Wahrzeichen, historische Schiffe), stehen auf
`language: neutral`. Sie erscheinen in jeder Sprache
und übernehmen die Modifikatoren der gewählten - `Silent Secretariat` auf
Englisch, `Stiller Secretariat` auf Deutsch.

Mehrere Themen nutzen ihre eigenen kuratierten Wort-Pools:

- **Game titles** - Namen für Spiele, ein Substantiv mit typischer zweiter Hälfte oder ein
  Adjektiv davor (`Star Rally`, `Comet Gambit`, `Lucky Hedgehog`). Startet ohne Mutation.
- **App names** und **App-Namen** - Namen für Apps und Werkzeuge. Über der Liste wählst Du
  unter *App is about*, worum es geht: Zeit, Daten, Web, Medien oder Bauen. Kurze Wörter
  bekommen eine Namensendung (`Tockwell`, `Stempelmeier`), sonst folgt ein zweites Wort oder
  ein Adjektiv steht davor (`Copper Dial`, `Emsiger Gong`). Steckt ein abgegriffener Teil im
  Namen (`smart`, `track`, `-ify`), steht er in der Spalte *Worn*. Das kommt vor allem beim
  eigenen Wort vor. Ob ein Name als Marke frei ist, prüft das Programm nicht.
- **Spieletitel** - das deutsche Gegenstück, zusammengesetzte Wörter allein oder mit Adjektiv
  (`Sternensprung`, `Kniffliger Sternenhafen`).
- **Evocative** - ein markantes Adjektiv + ein emotional aufgeladenes Substantiv
  (`Cold Ember`, `Iron Hour`, `Sacred Tide`). Wird nie mutiert.
- **Power words** - einzelne, kraftvolle, eigenständige Wörter, keine Modifikatoren
  (`Mythos`, `Skyline`, `Oracle`, `Aegis`).

Ein Theme-YAML kann die globalen Modifikator-Pools (`adjectives`, `verbs`)
überschreiben, die Namens-`patterns` einschränken, die Mutation deaktivieren
(`mutate: false`) oder den Start-Mutationswert setzen (`default_mutation`).

## Einrichtung

```
setup.bat        # Windows
./setup.sh       # macOS/Linux
```

Benötigt [uv](https://docs.astral.sh/uv/).

### Ohne Installation starten (uv)

Auf PyPI heißt das Paket **codename-factory** (der Name `codename-generator` ist dort einem
bestehenden Projekt zu ähnlich). Es braucht Python 3.13:

```bash
uvx --python 3.13 --from codename-factory codename
```

Oder installieren mit `pip install codename-factory`, das bringt die Befehle `codename` und
`codename-generator` mit.

## Verwendung

### TUI (Standard)

```
run.bat          # Windows
./run.sh         # macOS/Linux
uv run codename  # jede Plattform
```

Tasten: `r` neu generieren · `n` Name kopieren · `f` Favorit · `+` eigene Idee · `o` eigenes Wort · `w` neue Zusätze · `m` neues Wort · `l` Sprache · `s` Einstellungen · `i` Info · `q` beenden. Ohne Eintrag in der Fußzeile: `c` Slug kopieren, `v` Favoriten, `u` Mutation +25%, `t` Farbthema, `?` alle Tasten.

Die Belegung folgt der gemeinsamen Konvention aller meiner TUIs ([SHORTCUTS.md](https://github.com/michaelblaess/textual-widgets/blob/main/SHORTCUTS.md)). Unter `s` -> *Keyboard* lässt sie sich auf F-Tasten umstellen (F1 Info, F2 Einstellungen, F5 neu generieren, F7 eigenes Wort, F8 neue Zusätze, F9 neues Wort, F10 Sprache - die Buchstaben bleiben daneben), dazu gibt es eine Vim-Navigation für die Tabelle. Eigene Belegungen stehen in `settings.json` unter `keymap_custom`, `?` zeigt, was gerade gilt.

**Eigenes Wort** (`o`, Eintrag *Custom Seed*): Dein Wort wird mit Adjektiven und Verben
kombiniert oder, über *Seed partner* im Einstellungspanel, mit den Wörtern eines
Themas (`Sitemap Orion`, `Pegasus Sitemap`). *Seed position* legt fest, ob dein Wort
vorn oder hinten steht. Mit einem Partner-Thema mutiert nur dessen Wort, deins bleibt
unverändert. Eine feste Position oder ein Partner-Thema legen zwei Wörter fest.

**Themen-Mix** (*Mix with* im Einstellungspanel): Das aktive Thema wird mit einem
zweiten gekreuzt, jeder Name besteht aus je einem Wort beider Themen (`Matterhorn Monoceros`,
`Snowdon Aries`). Jedes Wort kommt pro Stapel höchstens einmal vor. Themen der anderen
Sprache gehen auch, sie tragen in der Liste ihr Sprachkürzel (`Constellations (EN)`).

**Variieren:** `w` hält das Wort des markierten Treffers und würfelt neue Zusätze
(`Starke Viper` -> `Viper Wächter`), `m` hält den Zusatz und wechselt das Wort
(`Starke Viper` -> `Starker Aal`, `Starkes Murmeltier`, richtig gebeugt). Aus einer Variante
heraus geht es mit `w`/`m` weiter, `r` würfelt neu, ein Eintrag in der Themenliste führt
zurück.

**Methoden** (Leiste über der Liste): *Theme words* ist das bisherige Verfahren. *Coined
words* erfindet neue Wörter im Klang des Themas (`Athelion`, `Leidon`), ein Mix-Partner
bringt seinen Klang dazu. *Blends* verschmelzen zwei Themenwörter an einem gemeinsamen
Buchstaben (`Orion` + `Andromeda` = `Oromeda`), mit Mix-Partner kommt die hintere Hälfte aus
dem zweiten Thema. *Acronym* nimmt bis zu drei Buchstaben, jedes Wort des Namens beginnt
mit seinem (`SM` -> `Silent Marten`). Kunst- und Kofferwörter bekommen Zusätze wie jedes
Themenwort.

**Ton** beschränkt die Zusätze auf eine Stimmung: düster, hell, edel, schnell, ruhig oder
wild (*Dark*, *Bright*, *Noble*, *Swift*, *Calm*, *Fierce*). **Filter:** *Starts with*,
eine Silbengrenze und *Alliteration* - die Zusätze werden dann gleich mit dem
Anfangsbuchstaben des Themenworts gezogen, nicht nur ausgesiebt. *Sort by sound* stellt die
am besten klingenden Namen nach vorn, die Spalte *Sound* zeigt den Wert (0-100: kurz, gut
sprechbar, leicht zu buchstabieren). Mit Filter wird ein größerer Vorrat gezogen, die
Infozeile sagt, wenn weniger Namen durchkommen. `Esc` in einem Textfeld führt zurück zur
Liste.

Das linke Einstellungspanel hat drei Schieberegler - **Mutationswahrscheinlichkeit**
(0-100%), **Wortanzahl** (1, 2 oder 3 sichtbare Wörter pro Name) und
**Vorschläge** (10/20/30/40 Namen pro Stapel) - dazu eine Auswahlliste für die
**Sprache** (siehe [Sprachen](#sprachen)). Das Verschieben eines Reglers
rendert den *aktuellen* Satz von Namen direkt neu, sodass du den Effekt sofort
siehst — nur `r` zieht einen frischen Stapel. Jedes Thema behält seinen
eigenen Satz, sodass das Hin- und Herwechseln zwischen Themen nie verliert, was
du hattest. Bewege den Mauszeiger über ein Thema in der Liste für einen
Tooltip mit Beschreibung. Rechtsklick auf einen Vorschlag öffnet ein
Kontextmenü (Slug/Name kopieren, Favorit, neu generieren). Die Theme-Liste
beginnt mit einem **Favorites**-Eintrag — wählst du ihn, erscheinen rechts
deine gespeicherten Favoriten, wo nur der Mutations-Regler wirkt und sie live
neu mutiert. Wird mit 35+ Farb-Themes ausgeliefert (Textual-Builtins plus
Retro-Paletten) — wechseln mit `t` oder dem Ctrl+P-Theme-Picker. Gewähltes
Farb-Theme, Mutationswahrscheinlichkeit, Wortanzahl, Vorschlagsanzahl, Methode,
Ton, Filter und Favoriten werden in `~/.codename-generator/settings.json` über Neustarts
hinweg gespeichert.

### CLI

```
uv run codename --list-themes
uv run codename -t greek-gods           # 30 suggestions (default)
uv run codename -t flowers -n 5 --mutation-chance 0.6 --seed 42
uv run codename -t random -n 20         # pulls from every theme
uv run codename -t mountains --words 3  # exactly 3 components per name
uv run codename --list-themes --lang de  # deutsche plus neutrale Themen
uv run codename -t tierwelt -n 10       # deutsche Namen, korrekt gebeugt
uv run codename -t racehorses --lang de  # Eigennamen, deutsche Modifikatoren
uv run codename -w Sitemap              # eigenes Wort mit Zusätzen
uv run codename -w Sitemap -t constellations --position front   # Sitemap Orion ...
uv run codename -t mountains --mix constellations   # Matterhorn Monoceros ...
uv run codename -t animals --tone dark                     # nur düstere Zusätze
uv run codename -t greek-gods --method coined --words 1    # Athelion, Leidon ...
uv run codename -t greek-gods --mix constellations --method blend --words 1
uv run codename -t animals --method acronym --letters SM   # Silent Marten ...
uv run codename -t animals --initial s --max-syllables 3 --alliteration --sort
uv run codename -t app-names --field time                  # Tockwell, Punchwright ...
uv run codename -w Smart -t app-names                      # nennt abgegriffene Teile
uv run codename --export-favorites favoriten.json          # für die Webfassung
uv run codename --import-favorites favoriten.json          # Web-Export oder settings.json
```

**Favoriten zwischen TUI und Web:** Beide nutzen dasselbe Format. `--export-favorites`
schreibt eine Datei, die die Webfassung importiert (*Importieren* in ihrer Merkliste), ihr
*Exportieren* kommt mit `--import-favorites` zurück. Auch eine `settings.json` taugt als
Importdatei. Bekannte Namen werden übersprungen.

Ein `*` in der Spalte `Mutated` bedeutet, dass eine phonetische Mutation angewendet wurde
(`Pegasus -> Pegasos`, `Carnation -> Carnatiyn`, `Frankel -> Frankil`). Ein Stern in der
Spalte `Fav` markiert Namen, die Du als Favorit gemerkt hast. Die App startet mit dem
zuletzt benutzten Thema.

## Themen hinzufügen

Eigene Themen gehören nach `~/.codename-generator/themes/` (unter Windows
`%USERPROFILE%\.codename-generator\themes\`), je Thema eine YAML-Datei. TUI und Kommandozeile
lesen sie beim Start, ohne Neuinstallation, auch beim Start über `uvx`:

```yaml
name: Flüsse
description: Große Flüsse der Welt
language: de
words:
  - Rhein|m
  - Donau|f
  - Elbe|f
```

Statt `words` oder zusätzlich dazu kann ein Thema Wortfelder haben, dazu Namensendungen und
eine Warnliste, so wie *App names*:

```yaml
name: Cafés
language: de
patterns: [theme-suffix, adj-theme]
suffixes: [stube, hof]         # Mokka + stube = Mokkastube, nur bei Wörtern bis 7 Buchstaben
overused: [coffee, -ino, my-]  # ganzes Wort, Wortende, Wortanfang
fields:
  hot: [Mokka|m, Tee|m]
  cold: [Saft|m, Eis|n]
```

Der Dateiname ist die Kennung des Themas (`fluesse.yaml` -> `--theme fluesse`), die Liste
markiert es als *own*. Alle Schlüssel der mitgelieferten Themen gelten auch hier (`language`,
`adjectives`, `verbs`, `patterns`, `mutate`, `default_mutation`, `fields`, `suffixes`,
`overused`). Eine Datei, die sich nicht
lesen lässt, keine Wörter hat, eine unbekannte `language` nennt oder die Kennung eines
mitgelieferten Themas trägt, wird
übersprungen - die TUI meldet das im Protokoll, die Kommandozeile auf stderr. Eigene Themen
bleiben aus *Random* heraus.

Die mitgelieferten Themen liegen in `src/codename_generator/data/themes/`.

Die Zusatzlisten unter `data/modifiers/<sprache>/` tragen eine `tones:`-Abbildung (Ton ->
Wörter). Ein Wort darf mehrere Töne haben oder keinen, jedes Wort dort muss auch in `words`
stehen - der Loader lehnt alles andere ab.

## Sprachen

Ein Thema gibt seine Sprache an, und die Sprache entscheidet, aus welchen
Modifikator-Pools es zieht, wie der Name zusammengesetzt wird und ob der
Modifikator gebeugt wird. Themen ohne `language`-Schlüssel sind englisch. Ein
Thema aus Eigennamen bekommt `language: neutral` - es bleibt in jeder Sprache
sichtbar und borgt sich die Modifikatoren der gerade aktiven.

```yaml
name: Tierwelt
description: Heimische Tiere
language: de
words:
  - Falke|m
  - Eule|f
  - Wiesel|n
```

Der Marker `|m` / `|f` / `|n` / `|p` ist das Genus des Substantivs. Deutsch
beugt den vorangestellten Modifikator danach - aus `still` wird
`Stiller Falke`, `Stille Eule`, `Stilles Wiesel`. Ohne Marker gilt das
Maskulinum. Sprachen ohne Flexion (Englisch) ignorieren ihn.

Die Modifikator-Pools liegen je Sprache in
`src/codename_generator/data/modifiers/<lang>/` - `adjectives.yaml`,
`verbs.yaml` und `agents.yaml`. Eine Sprache ohne eigenen Ordner fällt auf die
englischen Pools zurück. Die deutschen Verben sind Partizipien I (`jagend`,
`lauernd`), weil das Deutsche genau die vor das Substantiv stellt.

Auch die Wortstellung unterscheidet sich: Deutsch stellt kein Partizip nach,
deshalb entfällt `theme-verb` ("Falke Jagend") und dreiteilige Namen nutzen
`adj-verb-theme` ("Stiller Jagender Falke") statt `adj-theme-verb`.

Jede Sprache bekommt ihr eigenes **Random**-Thema (`random`, `random-de`, ...),
damit ein gepoolter Zug nie ein deutsches Substantiv mit einem englischen
Adjektiv kombiniert - die neutralen Themen fließen in alle ein.

Die Sprache wählst du im Einstellungspanel (unterste Auswahlliste) oder
schaltest sie mit `l` weiter. Die Themenliste zeigt dann diese Sprache plus
die neutralen Themen, und jeder Name wird mit deren Modifikatoren erzeugt. Auf
der CLI macht `--lang` dasselbe, für `--list-themes` wie für die Generierung.
Die Einstellung wird wie die Schieberegler gespeichert. Slugs bleiben ASCII:
Umlaute werden ausgeschrieben (`Grüner Blitz -> gruener-blitz`), Akzente
fallen weg (`Volupté -> volupte`).

## Danksagung

Die Einstellungs-Schieberegler nutzen [textual-slider](https://github.com/TomJGooding/textual-slider)
von [Tom J Gooding](https://github.com/TomJGooding) - danke für das Widget.

## Lizenz

Apache License 2.0 - siehe [LICENSE](LICENSE).
