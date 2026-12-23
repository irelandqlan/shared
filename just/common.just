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
    git pull --rebase origin $(git rev-parse --abbrev-ref HEAD)
