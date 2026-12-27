from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

_SETTINGS_DIR = Path.home() / ".codename-generator"
_SETTINGS_FILE = _SETTINGS_DIR / "settings.json"


class JsonSettingsStore:
    """Persistiert App-Einstellungen als JSON in ~/.codename-generator/."""

    def __init__(self) -> None:
        # Wohin eine unlesbare settings.json zur Seite gelegt wurde - None, wenn alles gut war.
        self.set_aside: Path | None = None

    def load(self) -> dict[str, object]:
        """Lädt die Einstellungen. Leeres Dict, wenn die Datei fehlt oder defekt ist.

        In der Datei stehen auch die Favoriten, und sie wird von Hand bearbeitet
        (keymap_custom). Eine defekte Datei wird deshalb umbenannt statt beim
        nächsten Speichern überschrieben. `set_aside` nennt dann den neuen Ort.
        """
        if not _SETTINGS_FILE.is_file():
            return {}
        try:
            # utf-8-sig: Windows-Editoren setzen gern ein BOM davor.
            data = json.loads(_SETTINGS_FILE.read_text(encoding="utf-8-sig"))
        except OSError:
            return {}
        except ValueError:
            # JSONDecodeError und UnicodeDecodeError sind beides ValueErrors.
            data = None
        if isinstance(data, dict):
            return data
        self._move_aside()
        return {}

    def _move_aside(self) -> None:
        """Benennt die defekte Datei um, damit ihr Inhalt erhalten bleibt."""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        target = _SETTINGS_FILE.with_name(f"settings.broken-{stamp}.json")
        try:
            _SETTINGS_FILE.replace(target)
        except OSError:
            return
        self.set_aside = target

    def save(self, settings: dict[str, object]) -> bool:
        """Schreibt die Einstellungen in einem Zug. False, wenn es nicht ging."""
        # Erst daneben schreiben, dann tauschen - ein Abbruch mittendrin
        # hinterlaesst sonst eine halbe Datei ohne Favoriten.
        target = _SETTINGS_FILE.resolve()
        temporary = target.with_name(f"{target.name}.{os.getpid()}.tmp")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(
                json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            temporary.replace(target)
        except OSError:
            temporary.unlink(missing_ok=True)
            return False
        return True
