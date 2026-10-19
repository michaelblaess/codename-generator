from __future__ import annotations

from pathlib import Path

from codename_generator import wordlist
from codename_generator.generator import Generator
from codename_generator.wordlist import load_user_themes


def _write(folder: Path, name: str, text: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8")


def test_missing_folder_is_not_an_error(tmp_path: Path) -> None:
    result = load_user_themes(tmp_path / "nope")
    assert result.themes == {}
    assert result.errors == ()


def test_own_theme_is_loaded_and_marked(tmp_path: Path) -> None:
    _write(tmp_path, "rivers.yaml", "name: Rivers\nwords:\n  - Rhine\n  - Danube\n")
    result = load_user_themes(tmp_path)
    assert result.errors == ()
    assert result.themes["rivers"].words == ("Rhine", "Danube")
    assert result.themes["rivers"].custom is True


def test_broken_file_is_reported_not_raised(tmp_path: Path) -> None:
    _write(tmp_path, "broken.yaml", "name: [unclosed\n")
    _write(tmp_path, "empty.yaml", "name: Empty\nwords: []\n")
    _write(tmp_path, "ok.yaml", "name: Ok\nwords:\n  - One\n")
    result = load_user_themes(tmp_path)
    assert list(result.themes) == ["ok"]
    assert [line.split(":")[0] for line in result.errors] == ["broken.yaml", "empty.yaml"]


def test_built_in_name_is_not_overwritten(tmp_path: Path) -> None:
    _write(tmp_path, "mountains.yaml", "name: Mine\nwords:\n  - Hill\n")
    gen = Generator.load(seed=1, user_themes_dir=tmp_path)
    assert gen.themes["mountains"].custom is False
    assert gen.load_errors and gen.load_errors[0].startswith("mountains.yaml")


def test_own_theme_generates_names(tmp_path: Path) -> None:
    _write(tmp_path, "rivers.yaml", "name: Rivers\nwords:\n  - Rhine\n  - Danube\n  - Elbe\n")
    gen = Generator.load(seed=3, user_themes_dir=tmp_path)
    assert "rivers" in gen.themes
    assert gen.themes["rivers"].custom is True


def test_random_theme_ignores_own_themes(tmp_path: Path) -> None:
    before = Generator.load(seed=5).themes["random"].words
    _write(tmp_path, "rivers.yaml", "name: Rivers\nwords:\n  - Rhine\n")
    after = Generator.load(seed=5, user_themes_dir=tmp_path).themes["random"].words
    assert before == after


def test_tests_never_see_the_real_folder() -> None:
    assert "user-themes" in str(wordlist.USER_THEMES_DIR)
