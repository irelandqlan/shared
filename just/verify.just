# Generic repo verification recipes (mounted at shared/).

set working-directory := '../..'

[private]
default:
    @just --list verify

# Run all checks including GitHub Releases parity
all:
    python3 shared/scripts/verify.py all

# Check shared/ submodule, justfile wiring, and Cargo.lock parity
shared:
    python3 shared/scripts/verify.py shared

# Check metainfo XML, release notes, dates, desktop file, and license
metainfo:
    python3 shared/scripts/verify.py metainfo

# Check Flatpak manifest, app-id parity, sed bug, and install assets
flatpak:
    python3 shared/scripts/verify.py flatpak

# Check GitHub Actions shared workflow callers and runtime-version parity
ci:
    python3 shared/scripts/verify.py ci

# Check GitHub Releases parity against metainfo.xml (requires gh CLI)
github:
    python3 shared/scripts/verify.py github
