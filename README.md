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
| Contract ID | `CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B` |
| Explorer | `https://lab.stellar.org/r/testnet/contract/CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B` |
| Testnet RPC | `https://soroban-testnet.stellar.org` |
| Fund tx (1e9 stroops) | `1905e5f9c1ef089b0e3edd202e47d04851fd66d2238657adcdfa955b679dd5cc` |
| Delegate tx (per_tx=100000, total=1000000) | `4932788631e9fd07936d8b2b756624ae416a8a2f5b9a5959cd9b878efc716573` |
| Allow-recipient tx | `72f20b8b46e3a2607b34a40bc9af4a4353c44a58e46f469f59dca5be35908d69` |
| Pay-ok tx (50000, agent-signed) | `04546081a4f80b192e5535c56d3794ae68190f3a82454e287e5214aadc9497cf` |
| Pay-rejected (200000 > per_tx=100000) | `Error(Contract, #4) ExceedsPerTxLimit` — rejected at simulation, no tx hash |
| Revoke tx | `005a22891fc183e27955d824c67b747df78cb5834dfb6fa40f585b42f71e6d94` |
| Pay post-revoke (1000) | `Error(Contract, #2) DelegationInactive` — rejected at simulation, no tx hash |
| Audit log (read-only) | returns the 1 `AuditRecord` written by `pay()` — see `docs/LIVE.md` |

Full run log + all read-only state: [docs/LIVE.md](./docs/LIVE.md)

## How to run

Full details, failure modes, and env-var table: [AGENTS.md](./AGENTS.md) (written for agents *and* humans).

Prereqs: Rust toolchain with `wasm32v1-none` + `stellar-cli` (v30) + Node 18+. 
(Docker is not required — the host Rust toolchain works for the wasm build.)

```bash
# 1. Build the contract wasm (12 integration tests written in src/test.rs;
#    the local cargo test harness is blocked by an upstream soroban-env-host
#    testutils dep conflict — see docs/LIVE.md for the honest caveat)
cd contract
cargo build --target wasm32v1-none --release

# 2. Deploy to testnet (one command; prints Contract ID + all tx hashes)
#    Requires two throwaway testnet keys as env vars:
HUMAN_SECRET=... AGENT_SECRET=... ./deploy.sh

# 3. SDK demo (no Rust toolchain needed)
cd sdk
npm install
npm test                   # 9/9 unit tests
npm run demo               # plan mode (no env vars): prints the full 7-step lifecycle
# Live mode against the deployed contract:
SMARTPAY_CONTRACT_ID=CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B HUMAN_SECRET=... AGENT_SECRET=... npm run demo
```

## Judge verification

Every claim in this README is independently verifiable:

| Claim | How to verify |
|---|---|
| Contract deployed on testnet | Open the Explorer link in the table below → contract source, state, and events are public. |
| Each lifecycle step is a real tx | The tx hashes in the table below each resolve to a transaction at `https://stellar.expert/explorer/testnet/tx/<hash>`. |
| Policy enforcement works on-chain | The two rejected-payment rows in `docs/LIVE.md` — an over-cap payment and a post-revoke payment — both fail at the SimulateTransaction stage with the exact contract error code, proving the host (not the SDK/agent) rejects them. |
| 12 integration tests written (t01–t12) | `src/test.rs` covers the full lifecycle; the local `cargo test` harness is blocked by an upstream soroban-env-host dep conflict — logic is verified by the live on-chain run instead (see `docs/LIVE.md`). |
| SDK builds and tests clean | `cd sdk && npm install && npm run build && npm test` — `tsc` clean, 9/9 vitest, `npm run demo` prints the lifecycle. |
| Source of the deployed wasm | `contract/` in this repo; `cargo build --target wasm32v1-none --release` reproduces the `.wasm` (sha256 in `docs/LIVE.md`). |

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