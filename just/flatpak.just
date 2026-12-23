# Generic drop-in Flatpak packaging & bundle recipes (mounted at just/shared/).
# Auto-detects Flatpak manifests in flatpak/*.{yaml,yml} or root io.github.*.{yaml,yml,json}.

set working-directory := '../..'

[private]
default:
    @just --list flatpak

[private]
_meta field:
    #!/usr/bin/env bash
    set -euo pipefail
    python3 - "{{field}}" <<'EOF'
    import glob, os, sys

    field = sys.argv[1]
    patterns = (
        "flatpak/*.yaml",
        "flatpak/*.yml",
        "flatpak/*.json",
        "io.github.*.yaml",
        "io.github.*.yml",
        "io.github.*.json",
    )
    candidates = []
    for pattern in patterns:
        candidates = sorted(glob.glob(pattern))
        if candidates:
            break
    if len(candidates) != 1:
        print(f"❌ Error: Expected 1 Flatpak manifest, found: {candidates}", file=sys.stderr)
        sys.exit(1)
    manifest = candidates[0]
    app_id = os.path.splitext(os.path.basename(manifest))[0]
    if field == "manifest":
        print(manifest)
    elif field == "app_id":
        print(app_id)
    elif field == "bundle":
        print(f"{app_id}.flatpak")
    else:
        sys.exit(1)
    EOF

# Build and install Flatpak package locally
build:
    #!/usr/bin/env bash
    set -euo pipefail
    manifest=$(just flatpak _meta manifest)
    flatpak-builder --user --install --force-clean build-dir "$manifest"

# Bundle standalone offline Flatpak (.flatpak)
bundle:
    #!/usr/bin/env bash
    set -euo pipefail
    manifest=$(just flatpak _meta manifest)
    app_id=$(just flatpak _meta app_id)
    bundle_file=$(just flatpak _meta bundle)
    flatpak-builder --repo=repo --force-clean build-dir "$manifest"
    flatpak build-bundle repo "$bundle_file" "$app_id"

# Run the installed Flatpak package
run *args:
    #!/usr/bin/env bash
    set -euo pipefail
    app_id=$(just flatpak _meta app_id)
    flatpak run "$app_id" {{args}}
