# Common Rust development recipes (optional: import 'just/shared/common.just').

# Fast compiler check
check:
    cargo check

# Run all unit tests
test:
    cargo test

# Build optimized release binary
build:
    cargo build --release

# Safely pull latest commits with rebase on the current branch
sync:
    #!/usr/bin/env bash
    set -euo pipefail
    if ! git remote get-url origin >/dev/null 2>&1; then
        echo "ℹ️  No 'origin' remote configured; skipping pull (local-only repo)."
        exit 0
    fi
    git pull --rebase origin "$(git rev-parse --abbrev-ref HEAD)"
