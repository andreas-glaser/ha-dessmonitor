#!/usr/bin/env python3
"""Render the README's contributor grids from GitHub and the changelog.

Two kinds of people move this project and only one of them shows up in
`git log`. The code contributors are in the repository's own contributor
list; the reporters are the people who ran a probe against their own
inverter, or took a diagnostics download during a vendor outage at six in
the morning, and most releases here rest on one of those. Both are rendered,
from sources that are already maintained:

* code, from the GitHub contributors API;
* reports, from the ``@handle`` credits already written into
  ``CHANGELOG.md``, minus anyone already in the first list.

Avatars are served from GitHub's own CDN, so a reader's browser contacts
nobody this repository has not already asked them to trust - which is why
this exists rather than a one-line third-party image service.

Run it with no arguments to rewrite the block in place:

    GITHUB_TOKEN=... .venv/bin/python tools/contributors.py

``--check`` exits 1 when the block is out of date and writes nothing, which
is what the workflow uses to decide whether to commit.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPOSITORY = "andreas-glaser/ha-dessmonitor"
README = Path(__file__).resolve().parent.parent / "README.md"
CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"

START = "<!-- contributors:start -->"
END = "<!-- contributors:end -->"

AVATAR_SIZE = 64
PER_ROW = 10

# Accounts that are not people, and the maintainer, who is not thanked for
# their own repository.
EXCLUDED = {
    "andreas-glaser",
    "github-actions[bot]",
    "dependabot[bot]",
    # The account the release workflow commits as. Its type is User, so the
    # bot filter below does not catch it.
    "actions-user",
}


def _api(path: str) -> list[dict]:
    """Return one GitHub API collection, following nothing and failing loudly."""
    request = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ha-dessmonitor-contributors",
        },
    )
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if not isinstance(payload, list):
        raise SystemExit(f"GitHub returned no collection for {path}")
    return payload


def code_contributors() -> list[str]:
    """Return the people whose code is in this repository.

    Two sources, because neither is complete on its own. The contributors API
    counts commits as GitHub attributed them, and a pull request that was
    rebased or squashed under the maintainer's name leaves its author out of
    it - four of this repository's contributors are missing from that list.
    The merged pull requests name the author whatever happened to the
    commits, and the merge is the thing being credited anyway.
    """
    logins: dict[str, None] = {}
    for entry in _api(f"/repos/{REPOSITORY}/contributors?per_page=100"):
        login = entry.get("login")
        if login and entry.get("type") != "Bot" and login not in EXCLUDED:
            logins.setdefault(login, None)
    for entry in _api(
        f"/repos/{REPOSITORY}/pulls?state=closed&per_page=100&sort=created"
    ):
        if not entry.get("merged_at"):
            continue
        author = entry.get("user") or {}
        login = author.get("login")
        if login and author.get("type") != "Bot" and login not in EXCLUDED:
            logins.setdefault(login, None)
    return list(logins)


def credited_reporters(already_listed: set[str]) -> list[str]:
    """Return the handles the changelog thanks, in order of first mention."""
    text = CHANGELOG.read_text(encoding="utf-8")
    seen: dict[str, None] = {}
    for match in re.finditer(r"@([A-Za-z0-9][A-Za-z0-9-]{0,38})\b", text):
        login = match.group(1)
        if login in EXCLUDED or login.casefold() in already_listed:
            continue
        seen.setdefault(login, None)
    return list(seen)


def _grid(logins: list[str]) -> str:
    """Render one avatar grid as the HTML table GitHub will actually show."""
    if not logins:
        return "<!-- none -->"
    rows: list[str] = ["<table>", "  <tr>"]
    for index, login in enumerate(logins):
        if index and index % PER_ROW == 0:
            rows.extend(["  </tr>", "  <tr>"])
        rows.append(
            f'    <td align="center"><a href="https://github.com/{login}">'
            f'<img src="https://github.com/{login}.png?size={AVATAR_SIZE}" '
            f'width="{AVATAR_SIZE}" height="{AVATAR_SIZE}" alt="{login}" '
            f"/><br /><sub>{login}</sub></a></td>"
        )
    rows.extend(["  </tr>", "</table>"])
    return "\n".join(rows)


def render() -> str:
    """Return the block the README should contain."""
    code = code_contributors()
    reporters = credited_reporters({login.casefold() for login in code})
    return "\n".join(
        (
            START,
            "",
            "### Code",
            "",
            _grid(code),
            "",
            "### Reports, measurements and evidence",
            "",
            "Everyone the changelog credits for a report, a diagnostics",
            "download, a probe run against their own inverter, or a",
            "measurement that settled a question.",
            "",
            _grid(reporters),
            "",
            END,
        )
    )


def main() -> int:
    """Rewrite the README block, or check whether it is current."""
    check = "--check" in sys.argv[1:]
    text = README.read_text(encoding="utf-8")
    if START not in text or END not in text:
        print(f"{README.name} has no contributors block to fill", file=sys.stderr)
        return 2
    before, _, rest = text.partition(START)
    _, _, after = rest.partition(END)

    try:
        block = render()
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as err:
        # A transient GitHub failure must not rewrite the README with an
        # empty grid, which is what any fallback here would amount to.
        print(f"could not reach GitHub: {err}", file=sys.stderr)
        return 3

    updated = before + block + after
    if updated == text:
        print("contributors are up to date")
        return 0
    if check:
        print("the contributors block is out of date")
        return 1
    README.write_text(updated, encoding="utf-8")
    print("contributors updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
