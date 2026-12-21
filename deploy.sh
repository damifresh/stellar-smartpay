#!/usr/bin/env bash
#
# Deploy SmartPay contract to Stellar TESTNET.
# Testnet only by design — do not change -n to mainnet.
#
# v30 CLI flags verified against stellar-cli 30.1.0.
#
# Requires:
#   stellar-cli     (v30, brew install stellar-cli)
#   HUMAN_SECRET    (testnet secret key — only signs the deploy + human ops)
#   AGENT_SECRET    (testnet secret key — agent only, used for the live pay demo)
#
# Produces:
#   Contract ID on stdout + in .env for the SDK
#   Sample invoke output (fund + pay)

set -o errtrace
set -o nounset

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
CONTRACT_DIR="$REPO_ROOT/contract"
WASM_PATH="$CONTRACT_DIR/contracts/smartpay/target/wasm32v1-none/release/smartpay.wasm"
RPC_URL="https://rpc.testnet.stellar.org:443"

# ── 0. Sanity checks ────────────────────────────────────────────────────────
if ! command -v stellar >/dev/null 2>&1; then
  echo "error: stellar-cli not found. Install: brew install stellar-cli" >&2
  exit 1
fi

: "${HUMAN_SECRET:?error: HUMAN_SECRET not set (testnet secret key)}"
: "${AGENT_SECRET:?error: AGENT_SECRET not set (testnet secret key)}"

# ── 1. Build ────────────────────────────────────────────────────────────────
echo "[1/4] building contract (wasm32v1-none)..."
cd "$CONTRACT_DIR"
stellar contract build 2>&1 | tail -5

if [[ ! -f "$WASM_PATH" ]]; then
  echo "error: wasm not produced at $WASM_PATH" >&2
  exit 1
fi
echo "       wasm: $WASM_PATH ($(du -sh "$WASM_PATH" | cut -f1))"

# ── 2. Deploy ───────────────────────────────────────────────────────────────
echo "[2/4] deploying to testnet..."
DEPLOY_OUT="$(stellar contract deploy \
  --wasm "$WASM_PATH" \
  --source "$HUMAN_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  2>&1)"
echo "$DEPLOY_OUT"

# Contract ID appears in the "Deploy transaction" response
CONTRACT_ID="$(echo "$DEPLOY_OUT" | grep -oE 'C[1-9A-HJ-NP-Za-km-z]{52,55}' | head -n 1 || true)"
if [[ -z "${CONTRACT_ID:-}" ]]; then
  # Try JSON output if CLI wrote to config instead
  CONTRACT_ID="$(stellar contract list 2>/dev/null | grep -oE 'C[1-9A-HJ-NP-Za-km-z]{52,55}' | tail -n 1 || true)"
fi
if [[ -z "${CONTRACT_ID:-}" ]]; then
  echo "warning: could not parse contract ID automatically. Full output:" >&2
  echo "$DEPLOY_OUT" >&2
fi

# Persist for SDK
{
  echo "SMARTPAY_CONTRACT_ID=$CONTRACT_ID"
  echo "CORE_BASE=$RPC_URL"
  echo "# HUMAN_SECRET and AGENT_SECRET left in your shell env — not committed to the repo"
} > "$REPO_ROOT/.env.tmp"
echo "       contract id: $CONTRACT_ID"
echo "       config:      $REPO_ROOT/.env.tmp"

# ── 3. Fund the contract internal ledger (human signs) ──────────────────────
echo "[3/4] funding contract internal ledger (1 000 000 000 stroops = 1000 XLM)..."
# Note: fund() is an on-contract write to an internal u64 ledger.
# This does NOT move real XLM between accounts — it credits the delegator's
# balance inside the contract. See docs/ARCHITECTURE.md for the honesty note.
if [[ -n "${CONTRACT_ID:-}" ]]; then
  stellar contract invoke \
    --contract-id "$CONTRACT_ID" \
    --source "$HUMAN_SECRET" \
    -n testnet \
    --rpc-url "$RPC_URL" \
    -- \
    fund \
    --depositor  "$HUMAN_SECRET" \
    --asset       "Cqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq" \
    --amount      1000000000 \
    2>&1 | tail -20
fi

# ── 4. Delegate demo (agent) ────────────────────────────────────────────────
echo "[4/4] delegating 10 000 stroops per tx to AGENT account..."
if [[ -n "${CONTRACT_ID:-}" ]]; then
  stellar contract invoke \
    --contract-id "$CONTRACT_ID" \
    --source "$HUMAN_SECRET" \
    -n testnet \
    --rpc-url "$RPC_URL" \
    -- \
    delegate \
    --delegator  "$HUMAN_SECRET" \
    --agent      "$AGENT_SECRET" \
    --limits     '{"max_per_tx":10000,"max_total":100000,"any_recipient":true,"expires_at":0}' \
    2>&1 | tail -20
fi

echo
echo "========================================"
echo "  Deploy complete (testnet)"
echo "========================================"
echo "  Contract ID:   ${CONTRACT_ID:-<parse from log>}"
echo "  Explorer:      https://explorer.stellar.org/testnet/contract/${CONTRACT_ID:-}"
echo "  Test with:     cd sdk && HUMAN_SECRET=... AGENT_SECRET=... npm run demo"
echo "========================================"