# SmartPay: Bounded Delegation of Stellar Payment Authority for AI Agents

**Stellar Hacks: Full Orbit — 2026** | Solo project

SmartPay is a Soroban smart contract + TypeScript SDK that lets a person delegate **bounded, revocable, auditable payment authority** to an AI agent on Stellar. The agent can initiate payments under limits set by the human (per-payload caps, per-recipient allowlists, lifetime delegation budget); the human can revoke at any time; every account/delegation/payment is emitted to the Stellar ledger as an event.

This project deliberately exercises the intersection of several Full Orbit "mixtape tracks": **CAP-71 delegated authorization**, **agent payment rails**, and **stablecoin settlement on Stellar (Soroban)**.

> **Hackathon status / honesty note.** The balance layer in this WIP is an *internal ledger abstraction*: `pay()` moves value recorded inside the contract (the human first `fund`s the contract), and `authorize()` records authorization. The intended production architecture — where the human signs a single CAP-71-style delegation header, the agent submits a real `ContractClient` invocation with that header, and the Stellar Network verifiers reconstruct the full auth tree so every hop is independently verified on-chain — is the explicit next step and is documented in [ARCHITECTURE.md](docs/ARCHITECTURE.md). We are explicit about where abstraction ends and on-chain trust starts, because misleading the Stack about the permission model would be worse than shipping sooner.

## Why this matters

AI agents increasingly need to pay for things — API calls, SaaS seats, stablecoin settlement for data or compute. Today an agent either (a) holds a hot wallet with a large private key (any prompt-injection or exfil of the key = total loss), or (b) cannot pay at all. Both are bad.

SmartPay gives you the middle path: **the key the agent holds only proves the *session*, not the funds.** The funds live in the contract under a policy the human set, and revoking is one cheap `revoke()` call. If the agent is compromised, the blast radius is the remaining authorized budget, not whatever was in the wallet — and the window is bounded by the expiry.

## Architecture at a glance

```
                on Stellar testnet/mainnet
┌──────────────────────────────────────────────────────────┐
│  Soroban contract `SmartPay`                             │
│                                                          │
│  fund(Asset,T) -> human puts value on-books              │
│  allow_recipient(id) / set_limits(...) / fund_authorize()│
│                  -> policy set by the human              │
│  pay(Asset,S,T,amount) -> moves balance, appends audit,  │
│      emits `delegation_pay` event, revokes if lifetime   │
│      or per-recipient exhausted                          │
│  delegation_status(id)/audit_log(id) -> transparency     │
│  revoke(id) -> full-key revocation                       │
└──────────────────────────────────────────────────────────┘
            ▲                            ▲
            │ SDK                        │ future: CAP-71 delegated auth
            │  @smartpay/sdk             │  (agent submits real ledger entry
            │  (TypeScript, in repo)     │   as part of the authorized flow)
       human's signer             agent's signer
       (only signs fund,         (only signs pay calls, within limits)
        allow_recipient, revoke)
```

## Why this project hits the mixtape

| Mixtape track | How SmartPay touches it |
|---|---|
| **CAP-71 (delegated auth)** | The whole architecture is one: an agent executes `pay()` under limits a human set; revocation and per-recipient allowlists are the *policy half* of delegated auth. |
| **Agent payments** | `pay()` is the canonical "agent spends on the human's behalf" primitive. |
| **Stablecoins** | `pay()` accepts any `Asset` (native or stablecoin); works identically for XLM and for USDC-on-Soroban when you pass the asset id. |
| **ZK** (stretch goal, documented) | The audit-log design is the foundation on top of which ZK proofs ("these N payments, in this order, under this policy, within these budgets") become the next step. |

## Live on testnet

This project runs on Stellar **testnet**. After deployment:

- Contract ID: `<filled by deploy step>`
- `authorize` tx hash: `<filled by deploy step>`
- `pay` (within limits) tx hash: `<filled by deploy step>`
- `pay` (over limit — rejected) tx hash: `<filled by deploy step>`
- `revoke` tx hash: `<filled by deploy step>`

Everything is visible on https://explorer.stellar.org (testnet), selectable by the contract ID above.

## Repo layout

```
stellar-smartpay/
├── contract/                    # Soroban contract (Rust, soroban-sdk v30)
│   ├── Cargo.toml               # workspace
│   └── contracts/smartpay/
│       ├── Cargo.toml
│       ├── src/lib.rs           # 9-delegation-authority contract
│       └── src/test.rs          # 10 Rust integration tests
├── sdk/                         # TypeScript SDK (@smartpay/sdk)
│   ├── src/index.ts             # public API surface
│   ├── src/client.ts            # SmartPayClient (human + agent paths)
│   ├── src/types.ts             # SmartPaySpec, DelegationStatus, PayResult...
│   ├── src/demo.ts              # end-to-end lifecycle demo
│   ├── src/client.test.ts       # unit tests for SDK layering
│   ├── package.json
│   └── tsconfig.json
├── deploy.sh                    # one-command testnet deploy
├── docker-compose.yaml          # deterministic dev environment
├── AGENTS.md                    # agent-facing run instructions
├── docs/
│   └── ARCHITECTURE.md          # trust boundaries + CAP-71 path
└── README.md
```

## Quick start (human)

See [AGENTS.md](AGENTS.md) for the full "How to run this project" (for humans *and* AI agents, as the Stack asks).

Short version:

```bash
# 1. Prereqs
brew install stellar-cli rust curl   # or: cargo install stellar-cli
rustup target add wasm32v1-none

export HORIZON_BASE="https://horizon-testnet.stellar.org"
export CORE_BASE="https://rpc.testnet.stellar.org:443"

# 2. Build + test the contract
cd contract
cargo test                          # runs the 10 integration tests

# 3. Deploy to testnet
source ../deploy.sh                # or: ../deploy.sh
# prints contract ID

# 4. Configure
export SMARTPAY_CONTRACT_ID="<printed above>"
export SMARTPAY_HUMAN_SECRET="<your testnet key>"
export SMARTPAY_AGENT_SECRET="<agent's testnet key>"

cd ../sdk
npm install

# 5. Run the end-to-end lifecycle
npm run demo
```

## Quick start (AI agent / coding agent)

Open [AGENTS.md](AGENTS.md) at the root of this repo and follow the "How to run this project" section — it is formatted so that an agent with Read + Terminal access can run it without re-asking you questions.

## Tests

**Contract**: 10 Rust integration tests in `contract/contracts/smartpay/src/test.rs` covering fund, fund-double, set/allow, pay-success, pay-over-per-payload, pay-over-lifetime, pay-recipient-not-allowed, pay-revoked, delegation_status, audit_log.

**SDK**: `npm test` (vitest) covers spec-shape validation and the client's authorizer separation.

## Responsible disclosure

If SmartPay is ever deployed to mainnet, vulnerabilities should be reported to the repo owner before public disclosure. Nothing is deployed to mainnet as of this submission.