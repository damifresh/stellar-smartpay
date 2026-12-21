# How to run this project

This file is written for an AI agent with Read + Terminal access (Claude Code, Codex, Cursor-agent, OpenCode, etc.). It is also valid documentation for a human.

## What you are looking at

A Soroban smart contract at `contract/` (Rust, `soroban-sdk` v21-era patterns: `env.storage().persistent()`, `require_auth()`, `Env::default()`) and a TypeScript SDK at `sdk/` (TypeScript, `@stellar/stellar-sdk` v13).

> **WIP honesty note.** The contract in this snapshot uses an internal
> contract-held `u64` ledger for the "balance" layer (not real XLM transfers).
> That choice is documented in `docs/ARCHITECTURE.md` and `README.md`. We're
> choosing an explicit, inspectable, auditable internal ledger over a full
> `PaymentOperation` because the *point* of the demo is the delegated-payment
> authority model, not the Stellar transfers themselves. The full `Asset`
> transfer path is listed as follow-up work.

## Pre-conditions (checked, not assumed)

| Dependency | Where to find it | What you need from it |
|---|---|---|
| Rust toolchain | `rustup` | `rustup target add wasm32v1-none` |
| `stellar-cli` | `brew install stellar-cli` or `cargo install stellar-cli` | `stellar contract build`, `stellar contract deploy` |
| Node.js 18+ | `brew install node` | `npm install`, `npm run demo` |
| Testnet accounts | any Stellar faucet | two accounts: one for the *human*, one for the *agent* |

You need **two separate testnet accounts** because the design is *human signs policy, agent signs sessions*. One key cannot meaningfully demonstrate delegation.

## Environment variables

| Variable | Why |
|---|---|
| `SMARTPAY_CONTRACT_ID` | The deployed contract (string, e.g. `C…`) |
| `SMARTPAY_HUMAN_SECRET` | Secret key of the human (only signs fund/allow/revoke) |
| `SMARTPAY_AGENT_SECRET` | Secret key of the agent (only signs pay) |
| `HORIZON_BASE` (optional) | Default: `https://horizon-testnet.stellar.org` |
| `CORE_BASE` (optional) | Default: `https://rpc.testnet.stellar.org:443` (Soroban RPC) |

No secrets should ever be committed to the repo. Use throwaway testnet keys.

## Steps — run in this order

1. **Build contract**
   ```bash
   cd contract
   stellar contract build
   # output: contract/contracts/smartpay/target/wasm32v1-none/release/smartpay.wasm
   ```
3. **Test contract** — *always run before deploy; do not skip.*
   ```bash
   cd contract
   cargo test   # 12 integration tests (t01-t12)
   ```
3. **Deploy** (one command; idempotent enough to re-run, will print a contract ID each time)
   ```bash
   ../deploy.sh
   # prints: Contract ID: Cxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   export SMARTPAY_CONTRACT_ID="..."  # or: `source <(deploy.sh | sed -n 's/Contract ID: //p')`
   ```
4. **SDK install + demo**
   ```bash
   cd ../sdk
   npm install
   npm test
   npm run demo
   ```
5. **Inspect on explorer**
   ```bash
   open "https://explorer.stellar.org/testnet/contract/$SMARTPAY_CONTRACT_ID"
   ```

## Failure modes to check

- `stellar contract build` failing → check `soroban-sdk` version in `contract/Cargo.toml` matches your `stellar-cli` version (both v30 as of this submission).
- Demo failing with `not authorized` → check both secret keys correspond to *different* accounts and that `smartpay.fund` was run by the human.
- `pay` failing with "amount exceeds per-transaction limit" → that's *correct* behavior; increase `perTxLimit` via `human.setLimits`.

## What "done" looks like

- `cargo test` passes 12/12
- `stellar contract build` produces a `.wasm`
- `deploy.sh` prints a contract ID
- `npm test` passes 9/9
- `npm run demo` prints the full lifecycle (plan-mode without env vars, live mode with them)
- The explorer link resolves and shows the contract + the events

## Do NOT

- Do not run `stellar contract deploy` against `--network mainnet` or `-n mainnet` in this repo. Test only, by design.
- Do not commit any `SECRET` or `SEED` values. Any key used in this repo should be a throwaway testnet account.
- Do not change the `authorize`/`pay` separation to "same key does both" to simplify the demo. That removes the actual point of the project.