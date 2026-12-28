default:
    @just --list

# Type check, lint and test
check:
    blood pkg fetch
    blood check
    blood lint . --dead
    blood test

test:
    blood test

# Build the release executable
build:
    blood build --release --lto thin -o codex-usage

run *args: build
    ./codex-usage {{args}}
