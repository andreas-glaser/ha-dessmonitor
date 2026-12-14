# Release Guide

## Pre-Release Steps

0. **Sync local `dev` with remote**
  ```bash
  git fetch origin
  git checkout dev
  git rebase origin/dev  # or `git pull --rebase`
  ```

1. **Ensure on `dev` branch**
  ```bash
  git checkout dev
  ```

2. **Run the project's checks**
   ```bash
   make format
   make test
   make check
   ```
   `make check` covers Black, isort, flake8, mypy and the changelog, failing
   when a section for an already-released version no longer matches its tag.

2b. **Prove the release moves no existing entity**

   The test suite says the code is consistent; it does not say that an
   installation still publishes what it published. Build every sensor the
   integration would create for every device under `docs/evidence/` on the
   last tag and on `dev`, and diff the two:

   ```bash
   last_tag=$(git describe --tags --abbrev=0)
   git worktree add /tmp/${last_tag} ${last_tag}
   .venv/bin/python tools/entity_inventory.py /tmp/${last_tag} > /tmp/before.txt
   .venv/bin/python tools/entity_inventory.py . > /tmp/after.txt
   diff /tmp/before.txt /tmp/after.txt
   git worktree remove /tmp/${last_tag}
   ```

   An added line is a new sensor and belongs in the changelog under Added. A
   removed or changed line is an entity that moved: its unique id, name, unit,
   device class, state class or category is not what it was, which needs its
   own entry, its own upgrade note, and a release candidate first. The figures
   quoted in a release's own changelog entry come from this diff.

   Two things to know before reading the output:

   * **Pass `--evidence` when the release adds a devcode.** Each side
     otherwise builds from its own `docs/evidence/`, so a devcode whose first
     download lands in this release is compared against nothing at all - and
     a devcode gaining a profile is exactly when its owners' existing
     sensors get re-keyed. Point both sides at this checkout's downloads:

     ```bash
     .venv/bin/python tools/entity_inventory.py /tmp/${last_tag} \
         --evidence docs/evidence > /tmp/before.txt
     ```

   * **A changed unique id is not always a moved entity.** The tool builds
     entities, not registry records, so it cannot see
     `summary_history.migrate_replaced_summary_sensors`, which hands the old
     record to the new key where name, unit, device class and state class all
     match. Check each changed unique id against that rule: where it holds,
     the owner keeps the entity id and the history and the line is not an
     upgrade note. Where it does not - a different unit, say - it is a real
     move and needs one.

3. **Update version files**
  - `custom_components/dessmonitor/manifest.json` → `"version": "X.Y.Z"`
  - `custom_components/dessmonitor/const.py` → `VERSION = "X.Y.Z"`
  - `VERSION` → `X.Y.Z`

4. **Update CHANGELOG.md**
   - Add section `## [X.Y.Z] - YYYY-MM-DD`
   - List changes under: Added/Changed/Fixed/Removed
   - A released section is closed: new entries belong to the version being
     prepared, never to one that is already tagged. Inserting the new heading
     above the `[Unreleased]` entries leaves the published section where `dev`
     appends, so check what landed where before committing
   - Set the date with `date +%F` (ISO, YYYY-MM-DD)
   - Use git logs to gather changes since the last tag:
     ```bash
     # Determine last release tag
     last_tag=$(git describe --tags --abbrev=0)

     # Quick overview (oldest → newest)
     git log --reverse --oneline "${last_tag}..HEAD"

     # Detailed subject list to paste/categorize in the changelog
     git log --reverse --pretty=format:"- %s (%h) by %an" "${last_tag}..HEAD"

     # If you use conventional commits, triage by type
     git log --reverse --pretty=format:"%s" "${last_tag}..HEAD" \
       | grep -E '^(feat|fix|docs|refactor|chore|test|style):'
     ```
   - Optionally include a GitHub compare link in the changelog: `https://github.com/andreas-glaser/ha-dessmonitor/compare/${last_tag}...vX.Y.Z`
   - Update reference links at the bottom of `CHANGELOG.md`:
     - Change `[Unreleased]` to compare from the new tag: `.../compare/vX.Y.Z...HEAD`
     - Add a new reference for `[X.Y.Z]` comparing `${last_tag}...vX.Y.Z`

5. **Commit changes**
   ```bash
   git add -A
   git commit -m "chore: prepare release vX.Y.Z"
   ```

## Release Process

6. **Merge to main**
  ```bash
  git checkout main
  git merge dev --no-ff -m "Merge dev for vX.Y.Z release"
  ```

7. **Create & push tag with changelog message**
   ```bash
   # Create annotated tag with changelog excerpt
   # Use git log to copy the relevant items for the tag message as well
   git tag -a vX.Y.Z -m "Release vX.Y.Z

   ## Added
   - Feature 1
   - Feature 2
   
   ## Fixed  
   - Bug fix 1
   
   ## Changed
   - Improvement 1"
   
   git push origin main --tags
   ```

8. **GitHub Actions auto-creates release**
  - Workflow triggers on tag push
  - Creates the ZIP package the Marketplace and HACS download
  - Publishes GitHub release

9. **Update GitHub release notes**
  ```bash
  gh release edit vX.Y.Z --notes "<copy of changelog entry>"
  ```
  - Ensure the release body includes highlights; the Marketplace and HACS both surface this text from the GitHub release.
  - If editing via the web UI, copy the `CHANGELOG.md` section so users see the summary.

10. **Verify GitHub Actions**
  ```bash
  # Check workflow status via CLI
  gh workflow view "Release"
  gh run list --workflow="Release" --limit 3
  ```
  - Or manually: https://github.com/andreas-glaser/ha-dessmonitor/actions
  - Only proceed to tagging once the release-prep commit on `main` passes all required checks.

## Post-Release

11. **Sync dev with main**
  ```bash
  git checkout dev
  git merge main
  git push origin dev
  ```

## Version Bumping Rules
- **Patch (X.Y.Z+1)**: Bug fixes only
- **Minor (X.Y+1.0)**: New features, backwards compatible
- **Major (X+1.0.0)**: Breaking changes

## Files Modified Per Release
- `custom_components/dessmonitor/manifest.json`
- `custom_components/dessmonitor/const.py`
- `VERSION`
- `CHANGELOG.md`
- `README.md`
