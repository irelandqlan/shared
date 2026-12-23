# Generic repo verification recipes (mounted at shared/).

set working-directory := '../..'

# Verify shared setup, Flatpak manifest, metainfo release notes, and CI wiring
[default]
check *args:
    python3 shared/scripts/verify.py {{args}}

# Verify everything, including GitHub Releases parity (requires gh CLI)
github:
    python3 shared/scripts/verify.py --github
