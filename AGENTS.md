# Shared Repo Conventions (`irelandqlan/shared`)

Read this when setting up, migrating, or releasing any app that uses `shared/`.

## Core Rules

1. **Edit shared tooling in `irelandqlan/shared`, not inside an app's `shared/` submodule.**
   After pushing to `irelandqlan/shared`, update an app with `git submodule update --remote shared`.
2. **Zero config files.**
   Do not create `.shared.toml`. `shared/scripts/verify.py` auto-detects what applies (`rust`, `shared`, `flatpak`, `metainfo`, `ci`, `github`) and prints `ℹ️` notes for missing optional sections.
3. **Keep app-specific recipes local.**
   Keep `demo`, `clean`, and custom modules (e.g. `just/service.just`) in the app repo's `justfile`, alongside the shared imports:
   - `mod release 'shared/just/release.just'`
   - `mod verify 'shared/just/verify.just'`
   - `mod flatpak 'shared/just/flatpak.just'` (Flatpak apps only)
   - `import 'shared/just/common.just'` (Rust apps)
4. **Folders without `.git`:**
   Ask the user before running `git init`, adding remotes, or pushing.

## Metainfo & Release Notes (Flatpak apps)

- `*.metainfo.xml` (in `flatpak/` or `data/`) is the **single source of truth** for release notes.
- Write notes with `just release notes <version>` and commit them **before** running `just release create <version>`.
- GitHub Actions (`flatpak-release.yml`) automatically extracts `<release><description>` into Markdown and attaches it to the GitHub Release.
- Flatpak manifests must install `*.metainfo.xml` directly — **never** rewrite `<release version="...">` with `sed` (it overwrites historical versions).
- When backfilling existing releases, pull notes from GitHub (`gh api repos/<owner>/<repo>/releases`) rather than inventing summaries, and delete any temporary JSON file afterward.
- Use `<p>`, `<ul>`, `<li>`, `<code>`, `&amp;` in AppStream `<description>` blocks (short `<p>` before `<ul>` becomes a `###` heading on GitHub). Include `<url type="details">` pointing to the GitHub release tag.

## GitHub Actions Workflows

- Use thin `workflow_call` callers from `shared/templates/`:
  - `irelandqlan/shared/.github/workflows/ci.yml@main` (pass custom `packages:` if the app needs different Fedora `-devel` libs)
  - `irelandqlan/shared/.github/workflows/flatpak-release.yml@main` (pass `runtime-version:` if not GNOME `50`)
- Remove or replace any duplicate `v*` tag release workflows (e.g. old `release.yml` alongside `flatpak.yml`).

## Branching & Local Testing

- Commit changes on `develop`; `just release merge` merges `develop` into `master` (or `main`).
- Local-only repos (no `origin` remote) are supported: `just sync`, `just release merge`, and `just release create` skip remote fetch/pull/push when `origin` is absent, and `just verify github` reports an `ℹ️` note instead of warning.
- Test Flatpak apps locally with `just flatpak build` (`flatpak-builder --user --install`) rather than standalone `.flatpak` bundles to avoid disabled-remote issues in GNOME Software.

## Verification (Definition of Done)

Run `just verify all` (or `just verify shared|metainfo|flatpak|ci|github` individually) and confirm:
- `0 error(s), 0 warning(s)` for Flatpak apps with `shared/` and CI configured.
- Only `ℹ️` notes (and no errors) for non-Flatpak repos without metainfo/Flatpak/CI.
