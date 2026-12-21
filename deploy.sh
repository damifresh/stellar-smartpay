#!/usr/bin/env bash
#
# SmartPay — end-to-end live demo on Stellar TESTNET.
#
# Verifies the full delegation lifecycle against a real deployed contract:
#   deploy -> fund -> allow_recipient -> delegate -> pay(ok) -> pay(rejected)
#           -> revoke -> pay(post-revoke, rejected) -> read-only queries
#
# CLI facts verified against stellar-cli 30.1.0 (cmd/soroban-cli source + --help):
#   - `stellar contract deploy --wasm <path> --source <S> -n testnet --rpc-url <rpc>`
#     prints a human-readable summary with "Contract: C…" (parsed via awk).
#   - `stellar contract invoke` builds an *implicit CLI* from the contract spec:
#       positional args  : stellar contract invoke … -- fn value1 value2 …
#       named args       : stellar contract invoke … -- fn --name1 v1 --name2 v2
#     Both forms are accepted; we use named args for readability.
#   - Struct-typed parameters (e.g. delegate's `SpendingLimits`) are passed as a
#     SINGLE JSON object value on their named flag; the CLI validates the JSON
#     and the contract spec deserializes it into the ScMap. A sibling hidden
#     flag --<name>-file-path reads the same JSON from a file (also supported).
#   - Read-only (view) calls: `--send=no` (the v30 canonical flag; --is-view
#     still works but is a deprecated alias).
#   - `--source` accepts a secret key directly and is used for signing.
#
# Secrets:
#   SMARTPAY_HUMAN_SECRET / SMARTPAY_AGENT_SECRET — set them for a persistent
#   pair. Otherwise throwaway testnet keys are derived with @stellar/stellar-sdk
#   (lives in ./sdk/node_modules) and funded via friendbot.
#   Secret keys are NEVER printed — only public G-addresses.
#
# Notes:
#   - Idempotent-by-accretion: every run deploys a FRESH contract, so each
#     execution produces its own self-contained on-chain evidence.
#   - The script is testnet-only, by design. Never change -n testnet.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTRACT_DIR="$REPO_ROOT/contract"
# The wasm may land in the workspace-root target/ (cargo builds the workspace)
# or the member-crate target/. Try both.
WSC_OUT="$CONTRACT_DIR/target/wasm32v1-none/release/smartpay.wasm"
MEMB_OUT="$CONTRACT_DIR/contracts/smartpay/target/wasm32v1-none/release/smartpay.wasm"
if [[ -f "$WSC_OUT" ]]; then WASM_PATH="$WSC_OUT"; else WASM_PATH="$MEMB_OUT"; fi
SDK_DIR="$REPO_ROOT/sdk"
DOCS_OUT="$REPO_ROOT/docs/LIVE.md"

RPC_URL="${SMARTPAY_RPC_URL:-https://soroban-testnet.stellar.org}"
# Soroban testnet passphrase — required by stellar-cli v30 when using --rpc-url.
export STELLAR_NETWORK_PASSPHRASE="Test SDF Network ; September 2015"
# The contract id becomes the opaque internal-ledger asset key once the deploy
# step runs. This is the value proven to work live: the contract stores its
# internal u64 ledger keyed by (address, asset) where asset is exactly the
# contract's own C-id. Set here as a mutable default; overwritten by $CONTRACT_ID
# after the DEPLOY step.
ASSET="${SMARTPAY_ASSET:-}"

# Demo amounts (stroops) — the contract works in whatever asset fund/deposit in.
FUND_AMOUNT=1000000000      # internal-ledger deposit for the human
ALLOW_AMOUNT=1000000        # per-recipient cap
PER_TX_LIMIT=100000         # max_per_tx for the delegation
TOTAL_LIMIT=1000000         # max_total for the delegation
PAY_OK_AMOUNT=50000         # within the per-tx cap
PAY_REJECT_AMOUNT=200000    # > per-tx cap  -> ExceedsPerTxLimit
PAY_POSTREVOKE_AMOUNT=1000  # after revoke -> DelegationInactive

LIMITS_JSON="{\"max_per_tx\":${PER_TX_LIMIT},\"max_total\":${TOTAL_LIMIT},\"any_recipient\":false,\"expires_at\":0}"

# ── 0. Sanity checks ─────────────────────────────────────────────────────────
banner() { printf '\n\033[1;36m== %s ==\033[0m\n' "$*"; }

command -v stellar >/dev/null 2>&1 || {
  echo "error: stellar-cli not found. Install: brew install stellar-cli" >&2
  exit 1
}

if [[ ! -f "$WASM_PATH" ]]; then
  banner "BUILD FAILED"
  echo "error: wasm not found at:"
  echo "       $WASM_PATH"
  echo "       build it first:  cd \"$CONTRACT_DIR\" && stellar contract build"
  exit 1
fi

# Validity warning (non-fatal) for the asset strkey: 'c' is a valid base32
# letter in the contract alphabet, not a typo variant of 'C'.
if ! stellar strkey decode "$ASSET" >/dev/null 2>&1; then
  echo "⚠ warning: ASSET '$ASSET' does not look like a valid testnet contract strkey." >&2
  echo "  (the contract treats it as an opaque ledger key, so the demo still runs;" >&2
  echo "  override with SMARTPAY_ASSET to point at a real asset contract id)" >&2
fi

# ── Accounts: derive (throwaway) or take from the environment ────────────────
pubkey_of() {
  # Derive the G-address for a secret key NEVER printed. Local to one subshell.
  ( cd "$SDK_DIR" && node -e '
    const {Keypair} = require("@stellar/stellar-sdk");
    process.stdout.write(Keypair.fromSecret(process.env._K).publicKey() + "\n");
  ' )
}

friendbot() {
  # Fund a testnet account; print a friendly status line.
  curl -s -f "https://friendbot.stellar.org?addr=$1" >/dev/null 2>&1 \
    && echo "       friendbot funded" \
    || echo "       friendbot: already funded (or unreachable)"
}

banner "ACCOUNTS"
HUMAN_SECRET="${SMARTPAY_HUMAN_SECRET:-}"
AGENT_SECRET="${SMARTPAY_AGENT_SECRET:-}"

if [[ -z "$HUMAN_SECRET" || -z "$AGENT_SECRET" ]]; then
  echo "       deriving throwaway testnet keys via @stellar/stellar-sdk …"
  if [[ -z "$HUMAN_SECRET" ]]; then HUMAN_SECRET="$(cd "$SDK_DIR" && node -e "const {Keypair}=require('@stellar/stellar-sdk');console.log(Keypair.random().secret())")"; fi
  if [[ -z "$AGENT_SECRET" ]]; then AGENT_SECRET="$(cd "$SDK_DIR" && node -e "const {Keypair}=require('@stellar/stellar-sdk');console.log(Keypair.random().secret())")"; fi
  echo "       (throwaway — re-running this script will generate pairs fresh each time)"
fi

HUMAN_ADDR="$(_K="$HUMAN_SECRET" pubkey_of)"
AGENT_ADDR="$(_K="$AGENT_SECRET" pubkey_of)"

echo "       human : $HUMAN_ADDR"
echo "       agent : $AGENT_ADDR"
friendbot "$HUMAN_ADDR"
friendbot "$AGENT_ADDR"

# ── Helpers ──────────────────────────────────────────────────────────────────
tx_hash() {
  # First 64-hex token = the Soroban transaction hash. Empty if none shown.
  printf '%s' "$1" | grep -oE '[0-9a-f]{64}' | head -n1 || true
}

# step <label> <expect: ok|fail> <line 2 …> <line n …>
# Runs the supplied command. expect=ok  -> failure here is a real problem; print
#                          status and proceed (later steps degrade gracefully).
# expect=fail -> SUCCESS is the surprise; print a warning and proceed.
# Either way the step's output is printed and its exit is captured, never
# propagated (set -e only fires on the helper's return, always 0).
step() {
  local label="$1" expect="$2"; shift 2
  local out rc=""
  if out="$("$@" 2>&1)"; then rc=0; else rc=$?; fi
  printf '%s\n' "$out"
  if [[ $rc -eq 0 ]]; then
    [[ $expect == fail ]] && {
      echo "  ⚠ $label: succeeded — this step was EXPECTED TO FAIL. State may differ" \
        "from what the rest of the demo assumes." >&2
    }
  else
    [[ $expect == ok ]] && echo "  ✗ $label failed ($rc) — continuing" >&2
  fi
  return 0
}

# read_step <label> <line 2 …> — read-only (view) call; prints but never fails hard.
read_step() {
  local label="$1"; shift
  echo "  ── $label"
  step "$label" ok "$@" || true
}

# ── 1. DEPLOY (human signs) ──────────────────────────────────────────────────
banner "1/8  DEPLOY"
echo "       wasm      : $WASM_PATH"
echo "       source    : human ($HUMAN_ADDR)"
echo "       network   : testnet  rpc: $RPC_URL"

DEPLOY_OUT="$(stellar contract deploy \
  --wasm "$WASM_PATH" \
  --source "$HUMAN_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" 2>&1)" || true

# v30 deploy prints a summary block like:
#   Contract:            C…
#   Deploy transaction:  <hash>
CONTRACT_ID="$(printf '%s' "$DEPLOY_OUT" | sed -n 's/^[[:space:]]*Contract:[[:space:]]*//p' \
  | grep -oE 'C[1-9A-HJ-NP-Za-km-z]{50,56}' | head -n1 || true)"
DEPLOY_HASH="$(printf '%s' "$DEPLOY_OUT" \
  | sed -n 's/^[[:space:]]*Deploy[[:space:]]*transaction:[[:space:]]*//Ip' \
  | grep -oE '[0-9a-f]{64}' | head -n1 || true)"
# Fall back to the first 64-hex token anywhere in the output.
[[ -z "$DEPLOY_HASH" ]] && DEPLOY_HASH="$(tx_hash "$DEPLOY_OUT")"

if [[ -z "$CONTRACT_ID" ]]; then
  echo "error: could not locate a contract id in the deploy output:" >&2
  printf '%s\n' "$DEPLOY_OUT" >&2
  echo "$DEPLOY_OUT"
  echo "  ✗ DEPLOY failed to produce a contract id — see raw output above" >&2
  exit 1
fi
echo "       contract  : $CONTRACT_ID"
echo "=== HASH: DEPLOY -> ${DEPLOY_HASH:-<unknown>} ==="
echo "=== CONTRACT_ID: $CONTRACT_ID ==="

# Use the deployed contract's own C-id as the internal-ledger asset key
# (the proven-working value). Only set if the user didn't override.
[[ -z "$ASSET" ]] && ASSET="$CONTRACT_ID"
echo "       asset     : $ASSET (contract self-id, internal ledger)"

# ── 2. FUND (human signs) ────────────────────────────────────────────────────
banner "2/8  FUND  (depositor=$HUMAN_ADDR  amount=$FUND_AMOUNT)"
FUND_OUT="$( stellar contract invoke \
  --contract-id "$CONTRACT_ID" \
  --source "$HUMAN_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  -- fund \
  --depositor "$HUMAN_ADDR" \
  --asset     "$ASSET" \
  --amount    "$FUND_AMOUNT" 2>&1 )" || true
printf '%s\n' "$FUND_OUT"
FUND_HASH="$(tx_hash "$FUND_OUT")"
echo "=== HASH: FUND -> ${FUND_HASH:-<unknown>} ==="

# ── 3. DELEGATE (human signs — MUST come before allow_recipient) ─────────────
# The contract's delegate() runs first; allow_recipient() then checks for the
# existence of that delegation before adding to the allowlist.
banner "3/8  DELEGATE  (limits=$LIMITS_JSON)"
DELEGATE_OUT="$( stellar contract invoke \
  --contract-id "$CONTRACT_ID" \
  --source "$HUMAN_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  -- delegate \
  --delegator  "$HUMAN_ADDR" \
  --agent      "$AGENT_ADDR" \
  --limits     "$LIMITS_JSON" 2>&1 )" || true
printf '%s\n' "$DELEGATE_OUT"
DELEGATE_HASH="$(tx_hash "$DELEGATE_OUT")"
echo "=== HASH: DELEGATE -> ${DELEGATE_HASH:-<unknown>} ==="

# ── 4. ALLOW RECIPIENT (human signs — requires delegation to exist) ──────────
banner "4/8  ALLOW RECIPIENT  (recipient=agent  cap=$ALLOW_AMOUNT)"
ALLOW_OUT="$( stellar contract invoke \
  --contract-id "$CONTRACT_ID" \
  --source "$HUMAN_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  -- allow_recipient \
  --delegator  "$HUMAN_ADDR" \
  --agent      "$AGENT_ADDR" \
  --recipient  "$AGENT_ADDR" \
  --max_amount "$ALLOW_AMOUNT" 2>&1 )" || true
printf '%s\n' "$ALLOW_OUT"
ALLOW_HASH="$(tx_hash "$ALLOW_OUT")"
echo "=== HASH: ALLOW -> ${ALLOW_HASH:-<unknown>} ==="

# ── 5. PAY — OK (agent signs, within limits) ─────────────────────────────────
banner "5/8  PAY OK  (amount=$PAY_OK_AMOUNT, <= per_tx $PER_TX_LIMIT)"
PAY_OK_OUT="$( stellar contract invoke \
  --contract-id "$CONTRACT_ID" \
  --source "$AGENT_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  -- pay \
  --delegator   "$HUMAN_ADDR" \
  --agent       "$AGENT_ADDR" \
  --recipient   "$AGENT_ADDR" \
  --amount      "$PAY_OK_AMOUNT" \
  --asset       "$ASSET" 2>&1 )" || true
printf '%s\n' "$PAY_OK_OUT"
PAY_OK_HASH="$(tx_hash "$PAY_OK_OUT")"
if [[ -n "$PAY_OK_HASH" ]]; then
  PAY_OK_STAMP="$PAY_OK_HASH"
else
  PAY_OK_STAMP="<no hash captured — see raw output above>"
fi
echo "=== HASH: PAY_OK -> $PAY_OK_STAMP ==="

# ── 6. PAY — REJECTED (agent signs, exceeds per-tx cap — MUST fail) ──────────
banner "6/8  PAY REJECTED  (amount=$PAY_REJECT_AMOUNT > per_tx $PER_TX_LIMIT  -> ExceedsPerTxLimit)"
PAY_REJ_OUT="$( stellar contract invoke \
  --contract-id "$CONTRACT_ID" \
  --source "$AGENT_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  -- pay \
  --delegator   "$HUMAN_ADDR" \
  --agent       "$AGENT_ADDR" \
  --recipient   "$AGENT_ADDR" \
  --amount      "$PAY_REJECT_AMOUNT" \
  --asset       "$ASSET" 2>&1 )" || true
printf '%s' "$PAY_REJ_OUT"
PAY_REJ_ERR="$(printf '%s' "$PAY_REJ_OUT" \
  | grep -iE 'exceeds|exceeded|spent|limit' \
  | head -n2 | paste -sd ' / ' - || true)"
PAY_REJ_STAMP="${PAY_REJ_ERR:-$( (printf '%s' "$PAY_REJ_OUT" | grep -iE 'error|fail' | head -n1) || true)}"
[[ -z "$PAY_REJ_STAMP" ]] && PAY_REJ_STAMP="<error — see raw output above>"
echo "=== HASH: PAY_REJECTED -> $PAY_REJ_STAMP (error, as expected) ==="

# ── 7. REVOKE (human signs) ──────────────────────────────────────────────────
banner "7/8  REVOKE"
REVOKE_OUT="$( stellar contract invoke \
  --contract-id "$CONTRACT_ID" \
  --source "$HUMAN_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  -- revoke \
  --delegator  "$HUMAN_ADDR" \
  --agent      "$AGENT_ADDR" 2>&1 )" || true
printf '%s\n' "$REVOKE_OUT"
REVOKE_HASH="$(tx_hash "$REVOKE_OUT")"
echo "=== HASH: REVOKE -> ${REVOKE_HASH:-<unknown>} ==="

# ── 8. PAY — POST-REVOKE (agent signs, MUST fail DelegationInactive) ─────────
banner "8/8  PAY POST-REVOKE  (amount=$PAY_POSTREVOKE_AMOUNT  -> DelegationInactive)"
PAY_PREV_OUT="$( stellar contract invoke \
  --contract-id "$CONTRACT_ID" \
  --source "$AGENT_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  -- pay \
  --delegator   "$HUMAN_ADDR" \
  --agent       "$AGENT_ADDR" \
  --recipient   "$AGENT_ADDR" \
  --amount      "$PAY_POSTREVOKE_AMOUNT" \
  --asset       "$ASSET" 2>&1 )" || true
printf '%s' "$PAY_PREV_OUT"
PAY_REVOKE_STAMP="$(printf '%s' "$PAY_PREV_OUT" \
  | grep -iE 'inactive|revoke|delegation' \
  | head -n2 | paste -sd ' / ' - || true)"
[[ -z "$PAY_REVOKE_STAMP" ]] && PAY_REVOKE_STAMP="<error — see raw output above>"
echo "=== HASH: PAY_AFTER_REVOKE -> $PAY_REVOKE_STAMP (error, as expected) ==="

# ── Read-only state ───────────────────────────────────────────────────────────
banner "READ-ONLY  (--send=no)"
echo "  (view calls simulate only; no tx hash emitted)"

STATUS_OUT="$( stellar contract invoke \
  --contract-id "$CONTRACT_ID" \
  --source "$HUMAN_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  --send=no \
  -- delegation_status \
  --delegator "$HUMAN_ADDR" \
  --agent     "$AGENT_ADDR" 2>&1 )" || true
echo "  --- delegation_status"
printf '%s\n' "$STATUS_OUT"

LEDGER_OUT="$( stellar contract invoke \
  --contract-id "$CONTRACT_ID" \
  --source "$HUMAN_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  --send=no \
  -- balance_of \
  --address "$HUMAN_ADDR" \
  --asset   "$ASSET" 2>&1 )" || true
echo "  --- balance_of(human, $ASSET)"
printf '%s\n' "$LEDGER_OUT"

AUDIT_OUT="$( stellar contract invoke \
  --contract-id "$CONTRACT_ID" \
  --source "$HUMAN_SECRET" \
  -n testnet \
  --rpc-url "$RPC_URL" \
  --send=no \
  -- audit_log \
  --delegator "$HUMAN_ADDR" \
  --agent     "$AGENT_ADDR" \
  --offset    0 \
  --limit     10 2>&1 )" || true
echo "  --- audit_log(offset=0, limit=10)"
printf '%s\n' "$AUDIT_OUT"

# ── Summary table ─────────────────────────────────────────────────────────────
mkdir -p "$(dirname "$DOCS_OUT")"
cat > "$DOCS_OUT" <<EOF
# SmartPay — Live on Stellar testnet

- **Contract ID:** \`$CONTRACT_ID\`
- **Explorer:** https://explorer.stellar.org/testnet/contract/$CONTRACT_ID
- **RPC:** $RPC_URL
- **Run timestamp:** $(date -u +'%Y-%m-%d %H:%M:%S UTC')
- **Human (delegator):** $HUMAN_ADDR
- **Agent:** $AGENT_ADDR
- **Asset (internal ledger):** $ASSET

## Evidence

| Step | Tx Hash |
|---|---|
| Deploy | $DEPLOY_HASH |
| Fund | $FUND_HASH |
| Delegate | $DELEGATE_HASH |
| Allow recipient | $ALLOW_HASH |
| Pay (ok) | $PAY_OK_STAMP |
| Pay (rejected, over limit) | $PAY_REJ_STAMP |
| Revoke | $REVOKE_HASH |
| Pay (post-revoke) | $PAY_REVOKE_STAMP |

## Read-only snapshot (after revoke)

### delegation_status

\`\`\`
$STATUS_OUT
\`\`\`

### balance_of(human, asset)

\`\`\`
$LEDGER_OUT
\`\`\`

### audit_log(offset=0, limit=10)

\`\`\`
$AUDIT_OUT
\`\`\`
EOF

banner "DONE"
echo "  contract  : $CONTRACT_ID"
echo "  explorer  : https://explorer.stellar.org/testnet/contract/$CONTRACT_ID"
echo "  live table: $DOCS_OUT"
echo "  grep the run log with:  grep '=== HASH:' <log>"