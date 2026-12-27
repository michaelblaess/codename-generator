# Prüfanleitung codename-generator

- **Schranken:** `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src tests`, `uv run pytest -q`.
  Die TUI-Tests (`tests/test_tui_*`) sind der langsame Teil, sie laufen gut parallel zum Rest.
- **Start:** `run.ps1` (TUI), mit Argumenten die Kommandozeile, z.B. `run.ps1 -t animals -n 5`.
- **Nie die echten Daten anfassen:** Favoriten und Einstellungen liegen in `~/.codename-generator/`.
  Vor dem Start `USERPROFILE` (Linux: `HOME`) auf einen Wegwerfordner setzen, in Tests
  `settings._SETTINGS_DIR` und `_SETTINGS_FILE` umbiegen.
- **Bildschirm ansehen:** `app.run_test(size=(150, 45))`, dann `app.export_screenshot()`. Zusätzlich
  90x30 prüfen, dort wird die linke Spalte eng.
- **Falle CrashGuard:** Er fängt Ausnahmen ab und zeigt einen Dialog. Ein Test ohne Absturz beweist
  daher wenig. `tests/test_tui_robustness.py` schaltet ihn per `monkeypatch.delattr` ab.
- **Falle Markup:** Eigenes Wort, eigene Themen und Favoriten sind fremder Text. In Static und Select
  über `Content`, in Tabelle und Log über `escape`, bei `notify` mit `markup=False`.
- **Web-Port:** `generator.py`, `grammar.py`, `phonetic.py`, `scoring.py` und `coinage.py` sind in
  `codename-generator.de` nachgebaut. Ändern sich Wortlisten oder `tests/vectors/`, dort
  `npm run daten` nachziehen, sonst wird die Web-CI rot.
