from __future__ import annotations

import os
import subprocess
import sys

from codename_generator.cli import DEFAULT_MUTATION_CHANCE, _mutation_chance
from codename_generator.generator import Generator


def test_explicit_value_wins() -> None:
    assert _mutation_chance(0, 0.9) == 0.9


def test_theme_default_beats_global_default() -> None:
    assert _mutation_chance(0, None) == 0.0
    assert _mutation_chance(25, None) == 0.25


def test_falls_back_to_global_default() -> None:
    assert _mutation_chance(None, None) == DEFAULT_MUTATION_CHANCE


def _run_cli(*args: str) -> str:
    """Startet die CLI als eigenen Prozess mit Pipe, ohne UTF-8-Modus von aussen."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    result = subprocess.run(
        [sys.executable, "-m", "codename_generator.cli", *args],
        capture_output=True,
        env=env,
        check=True,
    )
    return result.stdout.decode("utf-8")


def test_pipe_output_is_utf8() -> None:
    """Unter Windows schrieb die Pipe cp1252 - "Stürzender" kam kaputt an."""
    out = _run_cli("-t", "tierwelt", "-n", "40", "--seed", "3")
    assert any(ch in out for ch in "äöüß"), out


def test_word_with_partner_theme_in_front() -> None:
    out = _run_cli("-w", "Sitemap", "-t", "constellations", "--position", "front", "-n", "5")
    # Zeile: " 1. * Sitemap Alkaid   sitemap-alkaid" - Nummer und Mutationsstern ab.
    names = [line.split(".", 1)[1].lstrip(" *").split()[0] for line in out.splitlines() if line]
    assert names == ["Sitemap"] * 5, out


def test_mix_kreuzt_zwei_themen() -> None:
    out = _run_cli(
        "-t", "mountains", "--mix", "constellations", "-n", "5", "--mutation-chance", "0"
    )
    zeilen = [line for line in out.splitlines() if line]
    assert len(zeilen) == 5
    sterne = Generator.load().themes["constellations"].words
    # Ohne --mix kaemen reine Berg-Namen - jede Zeile muss ein Sternbild tragen.
    assert all(any(stern in line for stern in sterne) for line in zeilen), out


def test_field_limits_the_theme() -> None:
    first = _run_cli("-t", "app-names", "--field", "time", "-n", "5", "--seed", "1")
    assert len(first.strip().splitlines()) == 5


def test_unknown_field_is_an_error() -> None:
    for theme, hint in (("app-names", "time, data"), ("animals", "has no fields")):
        result = subprocess.run(
            [sys.executable, "-m", "codename_generator.cli", "-t", theme, "--field", "cooking"],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=60,
            check=False,
        )
        assert result.returncode == 2
        assert hint in result.stderr.decode("utf-8")


def test_worn_word_is_named() -> None:
    out = _run_cli("-w", "Smart", "-t", "app-names", "-n", "3", "--seed", "1")
    assert out.count("(worn: smart)") == 3
