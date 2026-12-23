# shared

Shared `just` recipes and reusable GitHub Actions workflows for Rust/GTK/Flatpak apps.

## Adding to an app

```bash
git submodule add https://github.com/irelandqlan/shared shared
```

### `justfile`

```just
mod flatpak 'shared/just/flatpak.just'
mod release 'shared/just/release.just'
mod verify 'shared/just/verify.just'
import 'shared/just/common.just'

default:
    @just --list --list-submodules

run *args:
    cargo run -- {{args}}
```

App-specific modules (e.g. `mod service 'just/service.just'`) and recipes (e.g. `demo`, `clean`) stay in each app's repo.

### `.github/workflows/ci.yml`

```yaml
name: CI

on:
  push:
    branches: ["master", "develop"]
  pull_request:
    branches: ["master", "develop"]

jobs:
  ci:
    uses: irelandqlan/shared/.github/workflows/ci.yml@main
```

### `.github/workflows/flatpak.yml`

```yaml
name: Build and Release Flatpak

on:
  push:
    tags: ["v*"]
  workflow_dispatch:

jobs:
  release:
    uses: irelandqlan/shared/.github/workflows/flatpak-release.yml@main
    permissions:
      contents: write
```

## Auto-detection

- **Flatpak manifest:** `flatpak/*.{yaml,yml,json}` or root `io.github.*.{yaml,yml,json}`
- **Metainfo XML:** `flatpak/*.metainfo.xml` or `data/*.metainfo.xml`
- **GitHub URL:** `<url type="vcs-browser">` or `<url type="homepage">` in `metainfo.xml`, falling back to `git remote get-url origin`
- **Default branch:** `master` (falling back to `main`)

## Metainfo requirement

Install `*.metainfo.xml` directly in your Flatpak manifest (do **not** rewrite `<release version="...">` with `sed`).
