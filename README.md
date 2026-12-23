# shared

Shared `just` recipes, reusable GitHub Actions workflows, verification checks, and minimal starter templates. See [AGENTS.md](AGENTS.md) for conventions and migration steps.

## Adding to an app

```bash
git submodule add https://github.com/irelandqlan/shared shared
```

Copy a starter from `templates/` into the repo:
- `templates/rust-gtk-flatpak/` — Rust + GTK4/Libadwaita desktop app with Flatpak packaging
- `templates/rust-cli/` — plain Rust CLI or library (no Flatpak)

App-specific modules (e.g. `mod service 'just/service.just'`) and recipes (e.g. `demo`, `clean`) stay in each app's repo.

## Verification

```bash
just verify           # list verify subcommands
just verify all       # run all checks (including GitHub Releases parity)
just verify shared    # submodule freshness, justfile wiring, Cargo.lock parity
just verify metainfo  # XML validation, release notes, dates, desktop file, license
just verify flatpak   # manifest, app-id parity, sed bug, install assets
just verify ci        # reusable workflow callers, runtime-version parity
just verify github    # GitHub Releases parity via gh CLI
```

`verify.py` auto-detects what applies to each repo with zero config files. If a repo isn't packaged as Flatpak (or has no `metainfo.xml` / CI workflows), it prints a short `ℹ️` note and skips those checks without failing.

## Auto-detection

- **Flatpak manifest:** `flatpak/*.{yaml,yml,json}` or root `io.github.*.{yaml,yml,json}`
- **Metainfo XML:** `flatpak/*.metainfo.xml` or `data/*.metainfo.xml`
- **GitHub URL:** `<url type="vcs-browser">` or `<url type="homepage">` in `metainfo.xml`, falling back to `git remote get-url origin`
- **Default branch:** `master` (falling back to `main`)

## Metainfo requirement

Install `*.metainfo.xml` directly in your Flatpak manifest (do **not** rewrite `<release version="...">` with `sed`).
