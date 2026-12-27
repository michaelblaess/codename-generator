from __future__ import annotations

from pathlib import Path

import pytest

from codename_generator import settings, wordlist


@pytest.fixture(autouse=True)
def _isolate_user_themes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Kein Test liest die eigenen Themes des echten Benutzers."""
    folder = tmp_path / "user-themes"
    monkeypatch.setattr(wordlist, "USER_THEMES_DIR", folder)
    return folder


@pytest.fixture(autouse=True)
def _isolate_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kein Test liest oder schreibt die echten Einstellungen und Favoriten."""
    monkeypatch.setattr(settings, "_SETTINGS_DIR", tmp_path)
    monkeypatch.setattr(settings, "_SETTINGS_FILE", tmp_path / "settings.json")
