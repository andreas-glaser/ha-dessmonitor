"""The contributor grids are generated, so the generator is what gets tested.

Nothing here reaches GitHub. The two things that can silently go wrong are
the credit parsing - a changelog handle that is really an email address, or a
reporter listed twice under different cases - and the failure behaviour,
where a transient API error must leave the README alone rather than rewrite
it with an empty grid.
"""

from __future__ import annotations

import importlib.util
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "contributors", ROOT / "tools" / "contributors.py"
)
assert SPEC and SPEC.loader
contributors = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(contributors)


def test_the_readme_has_a_block_to_fill() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert text.count(contributors.START) == 1
    assert text.count(contributors.END) == 1
    assert text.index(contributors.START) < text.index(contributors.END)


def test_the_maintainer_and_the_bots_are_not_thanked() -> None:
    logins = contributors.credited_reporters(set())
    assert "andreas-glaser" not in logins
    assert not [login for login in logins if login.endswith("]")]


def test_a_code_contributor_is_not_listed_twice() -> None:
    """The comparison is case-insensitive: GitHub handles are."""
    logins = contributors.credited_reporters({"dennisappelman"})
    assert "DennisAppelman" not in logins


def test_every_credited_handle_is_a_plausible_github_login() -> None:
    for login in contributors.credited_reporters(set()):
        assert 1 <= len(login) <= 39, login
        assert not login.startswith("-"), login
        assert login.replace("-", "").isalnum(), login


def test_the_grid_renders_one_cell_per_person() -> None:
    grid = contributors._grid(["alice", "bob"])
    assert grid.count("<td") == 2
    assert "https://github.com/alice.png" in grid
    assert "<sub>bob</sub>" in grid


def test_the_grid_wraps_rather_than_running_off_the_page() -> None:
    grid = contributors._grid(
        [f"user{index}" for index in range(contributors.PER_ROW * 2)]
    )
    assert grid.count("<tr>") == 2
    assert grid.count("</tr>") == 2


def test_an_empty_list_is_a_comment_rather_than_a_broken_table() -> None:
    assert "<table>" not in contributors._grid([])


def test_a_github_failure_leaves_the_readme_alone(monkeypatch, capsys) -> None:
    """An empty grid written over a good one would be worse than no update."""
    before = (ROOT / "README.md").read_text(encoding="utf-8")

    def refuse(_path: str) -> list[dict]:
        raise urllib.error.URLError("no route to host")

    monkeypatch.setattr(contributors, "_api", refuse)
    assert contributors.main() == 3
    assert (ROOT / "README.md").read_text(encoding="utf-8") == before
    assert "could not reach GitHub" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["--check"], []])
def test_a_current_block_is_reported_as_current(monkeypatch, argv) -> None:
    """Whatever the README holds now must be what the generator produces."""
    monkeypatch.setattr(contributors.sys, "argv", ["contributors.py", *argv])
    monkeypatch.setattr(
        contributors,
        "render",
        lambda: (ROOT / "README.md")
        .read_text(encoding="utf-8")
        .partition(contributors.START)[2]
        .partition(contributors.END)[0]
        .join((contributors.START, contributors.END)),
    )
    assert contributors.main() == 0
