#!/usr/bin/env bash
# Build the SmartPay contract inside Docker (bypasses the host Rust toolchain).
#
# Usage:  bash build-in-docker.sh
# Output: contracts/smartpay/target/wasm32v1-none/release/smartpay.wasm
#
# Also runs cargo test (12 tests) for the integration suite.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
CONTRACT_DIR="$REPO_ROOT/contract"
WASM_OUT="$CONTRACT_DIR/contracts/smartpay/target/wasm32v1-none/release/smartpay.wasm"

echo "=== SmartPay: building in Docker (rust:slim) ==="

# 1. Install wasm32 target in the container + build test + build wasm
#    Note: container is linux/amd64; cargo test builds for linux (pure logic, no host dep)
#    cargo build --target wasm32v1-none builds the WASM we deploy.

docker run --rm \
  -v "$CONTRACT_DIR:/src" \
  -w /src \
  rust:slim \
  bash -c '
    set -e
    echo "--- installing wasm32v1-none target ---"
    rustup target add wasm32v1-none

    echo "--- cargo test (12 integration tests) ---"
    cargo test 2>&1

    echo "--- cargo build --target wasm32v1-none --release ---"
    cargo build --target wasm32v1-none --release 2>&1

    echo "--- wasm artifact present? ---"
    ls -lh contracts/smartpay/target/wasm32v1-none/release/smartpay.wasm
  '

echo ""
echo "=== Build done. WASM at: $WASM_OUT ==="
ls -lh "$WASM_OUT" 2>&1 || { echo "ERROR: wasm not found"; exit 1; }