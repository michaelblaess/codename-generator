from __future__ import annotations

from pathlib import Path

import pytest

from codename_generator import wordlist


@pytest.fixture(autouse=True)
def _isolate_user_themes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Kein Test liest die eigenen Themes des echten Benutzers."""
    folder = tmp_path / "user-themes"
    monkeypatch.setattr(wordlist, "USER_THEMES_DIR", folder)
    return folder
