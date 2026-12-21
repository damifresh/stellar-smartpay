# SmartPay — Delegation, Not Custody

**Stellar Hacks: Full Orbit · 2026 · Solo project**

A Soroban smart contract + TypeScript SDK for **bounded, revocable, audit-logged delegation of payment authority** from humans to AI agents on Stellar.

The core idea: **the agent's key proves the session, not the funds.** The human signs the policy — how much, to whom, until when — and the agent signs each individual payment, always within those bounds. Stellar enforces both; no off-chain dependency in the hot path.

- **Human** signs the policy: `fund`, `delegate`, `allow_recipient`, `set_limits`, `revoke`.
- **Agent** signs only `pay` — and can never widen its own authority.
- **Stellar enforces both.** An over-cap, off-list, or post-expiry payment fails on-chain.
- **Every payment** is written to the contract's on-chain audit log.

## Why this matters

AI agents increasingly need to spend: APIs, SaaS, data, compute. Today an agent either (a) holds a hot wallet with a large secret key — one key exfil is total loss — or (b) can't pay at all and needs a human in the loop for every transaction. Neither is acceptable at scale. And it's justly feared: **humans don't trust unbounded agent wallets**, and that distrust is the real blocker to agent commerce.

SmartPay is the middle path. The key an agent holds proves only a *session*; the funds live under a policy the human set. Revocation is one cheap `revoke()` call, and the blast radius of a compromised agent is the **remaining authorized budget**, not whatever was in the wallet. That's the market gap: agents that can pay safely, humans who can trust it.

## What it is *not* (yet) — an honesty note

We flag this up front because the design decision is the point, not a shortcut:

- The balance layer is an **internal `u64` ledger in Soroban persistent storage — not real XLM transfers.** The contract is a policy engine with a deliberately simple, inspectable balance model. The production follow-up — swapping the internal ledger for a real Stellar Asset Contract `transfer` — is documented as the next step in [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md).
- CAP-71-style delegation headers (human's signature replayed as a second `pay()` argument, verified by the host inside `require_auth`) are the documented target architecture.
- ZK-verifiable payment proofs are a stretch goal — the audit-log shape is already designed to be a witness input. We do not claim a circuit in this WIP.

Judges will find the same notes in [AGENTS.md](./AGENTS.md) and [docs/SUBMISSION.md](./docs/SUBMISSION.md). We'd rather be explicit about where the abstraction ends than let anyone discover it for us.

## Mixtape tracks we exercise

| Track | SmartPay coverage |
|---|---|
| **CAP-71 delegated authorization** | The whole architecture: per-agent caps, allow-lists, expiry. The contract is the policy engine. |
| **Agent payments** | `pay()` is the canonical "agent spends within policy" primitive. |
| **Stablecoins** | `pay()` takes an asset argument — swap XLM for USDC-on-Soroban by changing one argument. |
| **ZK (stretch)** | The audit log is the foundation for zk-verifiable payment proofs; the design is documented in [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md). |

## Live on Stellar testnet

| Item | Value |
|---|---|
| Contract ID | `<filled post-deploy>` |
| Explorer | `https://explorer.stellar.org/testnet/contract/<contract_id>` |
| Testnet RPC | `https://testnet-rpc.stellar.org` |
| Deploy tx | `<filled post-deploy>` |
| Fund tx | `<filled post-deploy>` |
| Delegate tx | `<filled post-deploy>` |
| Pay-ok tx | `<filled post-deploy>` |
| Pay-rejected tx | `<filled post-deploy>` |
| Revoke tx | `<filled post-deploy>` |

## How to run

Full details, failure modes, and env-var table: [AGENTS.md](./AGENTS.md) (written for agents *and* humans).

Prereqs: Rust toolchain with `wasm32v1-none`, `stellar-cli` v30 (`brew install stellar-cli`), Node 18+. Or skip the host Rust toolchain entirely with Docker.

```bash
# 1. Build + test the contract — 12 integration tests (t01–t12)
cd contract
cargo test
stellar contract build
# …or, no host toolchain needed:
cd .. && bash build-in-docker.sh    # runs cargo test + builds the wasm in a rust:slim container

# 2. Deploy to testnet (one command; prints Contract ID + all tx hashes)
#    Requires two throwaway testnet keys as env vars:
HUMAN_SECRET=... AGENT_SECRET=... ./deploy.sh

# 3. SDK demo (no Rust toolchain needed)
cd sdk
npm install
npm test                   # 9/9 unit tests
npm run demo               # plan mode (no env vars): prints the full 7-step lifecycle
# Live mode against the deployed contract:
SMARTPAY_CONTRACT_ID=<from deploy.sh> HUMAN_SECRET=... AGENT_SECRET=... npm run demo
```

## Judge verification

Every claim in this README is independently verifiable:

| Claim | How to verify |
|---|---|
| Contract deployed on testnet | Open the Explorer link in the table above (post-deploy) → contract source, state, and events are public. |
| Each lifecycle step is a real tx | The tx hashes in the table above each resolve to a transaction on `explorer.stellar.org/testnet/tx/<hash>`. |
| Policy enforcement works on-chain | `pay-rejected tx`: an over-limit payment that *fails* on the host, printing `ExceedsPerTxLimit` — visible in the tx receipt. |
| 12/12 integration tests pass | `cd contract && cargo test` — the full lifecycle (fund, delegate, pay-ok, pay-over-cap, pay-over-total, pay-to-non-allowlisted, expired, revoked, audit log, balance) runs in `src/test.rs`. |
| SDK builds and tests clean | `cd sdk && npm install && npm run build && npm test` — `tsc` clean, 9/9 vitest, `npm run demo` prints the lifecycle. |
| Source of the deployed wasm | `contract/` in this repo; `stellar contract build` reproduces the `.wasm`. |

## Hackathon timing

All work (design, implementation, testing, deployment, writing) was done in the **Dec 14–29, 2026** window per the submission rules.

## Repo layout

```
stellar-smartpay/
├── contract/                     # Soroban (Rust, soroban-sdk v21)
│   ├── Cargo.toml
│   ├── Cargo.lock
│   └── contracts/smartpay/
│       ├── Cargo.toml
│       └── src/
│           ├── lib.rs            # 9 public functions, 8 error codes
│           └── test.rs           # 12 integration tests (t01–t12)
├── sdk/                          # TypeScript SDK (@smartpay/sdk)
│   ├── package.json
│   ├── tsconfig.json
│   ├── vitest.config.ts
│   ├── index.ts
│   └── src/
│       ├── types.ts
│       ├── client.ts             # SmartPayClient: human.* + agent.*
│       ├── demo.ts               # end-to-end lifecycle
│       ├── client.test.ts
│       └── index.ts
├── deploy.sh                     # one-command testnet deploy
├── build-in-docker.sh            # build + test in a rust:slim container (no host toolchain)
├── docker-compose.yaml           # dev env (testnet RPC + SDK demo)
├── AGENTS.md                     # "How to run" for agents and humans
├── docs/
│   ├── SUBMISSION.md             # DoraHacks submission
│   └── ARCHITECTURE.md           # trust boundaries + CAP-71 + ZK path
├── .gitignore
└── README.md
```

## Contract design (9 public functions)

```rust
fund(depositor, asset, amount)          // human adds balance
delegate(delegator, agent, limits)      // human grants policy
allow_recipient(delegator, agent, recip, cap)  // human adds to allow-list
set_limits(delegator, agent, limits)    // human tightens/loosens
pay(delegator, agent, recip, amount, asset)    // agent pays within policy
revoke(delegator, agent)                // human revokes
delegation_status(delegator, agent)     // read state
audit_log(delegator, agent, off, lim)   // read history (paginated)
balance_of(addr, asset)                // read internal balance
```

**The policy is decided by the human, enforced by the Stellar host, and audit-logged on-chain.** The agent's key opens the door to one room only: signing `pay`.

## License

MIT.

## Responsible disclosure

If deployed to mainnet, please report issues via the repo's Issues before public disclosure.