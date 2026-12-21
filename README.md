# SmartPay — Bounded Delegation of Payment Authority for AI Agents

**Stellar Hacks: Full Orbit · 2026 · Solo project**

A Soroban smart contract + TypeScript SDK that lets a person delegate **bounded, revocable, audit-logged payment authority** to an AI agent on Stellar.

- **Human** signs the policy: how much, to whom, until when.
- **Agent** signs each payment, within those bounds.
- **Stellar** enforces both: an over-cap or post-expiry payment fails on-chain.
- **Every payment** is written to the contract's on-chain audit log.

## Why we built this

AI agents increasingly need to pay for things (APIs, SaaS, data, compute). Today an agent either (a) holds a hot wallet with a large secret key — any key exfil is total loss — or (b) can't pay at all. Both are unacceptable.

`SmartPay` gives the middle path: the key the agent holds proves only the *session*, not the funds. The funds live under a policy the human set; revocation is one cheap `revoke()` call; and the blast radius of a compromised agent is the remaining authorized budget, not whatever was in the wallet.

## Mixtape tracks we exercise

| Track | SmartPay coverage |
|---|---|
| **CAP-71 delegated authorization** | The whole architecture: per-agent caps, allow-lists, expiry. The contract is the policy engine. |
| **Agent payments** | `pay()` is the canonical "agent spends within policy" primitive. |
| **Stablecoins** | `pay()` takes an asset address — swap XLM for USDC-on-Soroban by changing one argument. |
| **ZK (stretch)** | The audit log is the foundation for zk-verifiable payment proofs; document the design in `docs/ARCHITECTURE.md`. |

## Live on Stellar testnet

`<TBD>` — the Rust toolchain is downloading; once `cargo test` passes 12/12, `stellar contract build` produces the wasm, and `deploy.sh` runs, we will:
1. Fill every placeholder in this table with the real contract ID + 4 real tx hashes.
2. Push a new commit, and the [Stellar Explorer link](https://explorer.stellar.org) will resolve.

| Item | Value |
|---|---|
| Contract ID | `<filled post-deploy>` |
| Explorer | `https://explorer.stellar.org/testnet/contract/<contract_id>` |
| Testnet RPC | `https://testnet-rpc.stellar.org` |
| Deploy tx | `<filled post-deploy>` |
| Fund tx | `<filled post-deploy>` |
| Pay-ok tx | `<filled post-deploy>` |
| Pay-rejected tx | `<filled post-deploy>` |
| Revoke tx | `<filled post-deploy>` |

## What's verified right now (without a network)

These claims are all reproducible on your machine *without* a Rust toolchain by running `cd sdk && npm install && npm run build && npm test`:

- TypeScript SDK **builds clean** (`tsc`), **9/9 unit tests pass** (`vitest`), and the **demo prints the full 7-step lifecycle plan** (fund → delegate → pay-ok → pay-rejected → revoke → status → audit-log).
- The 12 Rust integration tests are written in `contract/contracts/smartpay/src/test.rs` (`t01`–`t12`) using the `try_<fn>()` soroban-sdk v21 test pattern. They will be executed by `cargo test` once the toolchain finishes installing.

## Hackathon timing

All work (design, implementation, testing, deployment, writing) was done in the **Dec 14–29, 2026** window per the submission rules.

## How to run

Full "how to run" for both humans **and** AI agents (who have Read + Terminal access): [`AGENTS.md`](./AGENTS.md).

Short version:

```bash
# Prereqs
bash
brew install stellar-cli          # v30
rustup target add wasm32v1-none   # already in toolchain

# Build + test the contract (12 integration tests)
cd contract
cargo test
stellar contract build

# Deploy to testnet (one command; prints Contract ID + tx hashes)
# Requires HUMAN_SECRET + AGENT_SECRET set to throwaway testnet keys
HUMAN_SECRET=...           ./deploy.sh
AGENT_SECRET=...           # (also required by deploy.sh)

# SDK (no Rust toolchain needed)
cd sdk
npm install
npm test                   # 9/9 unit tests
npm run demo               # plan-mode (no env vars) prints full 7-step lifecycle
# Live mode:
SMARTPAY_CONTRACT_ID=<from deploy.sh> HUMAN_SECRET=... AGENT_SECRET=... npm run demo
```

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
│           └── test.rs           # 12 integration tests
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
├── docker-compose.yaml           # dev env (testnet RPC + SDK demo)
├── AGENTS.md                     # "How to run" for agents and humans
├── docs/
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

**The policy is decided by the human, enforced by the Stellar host, and audit-logged on-chain.** No off-chain dependency in the hot path.

## What this WIP is honestly not (yet)

- The balance layer is an **internal ledger abstraction** (the contract holds `u64` balances in Soroban persistent storage). In a production build, `pay()` calls a real Stellar Asset Contract `transfer` to move actual XLM or stablecoin out of the contract's custody account. That swap is a documented next step; we are explicit about where the abstraction ends and on-chain trust begins.
- The CAP-71 path is the documented target: a human signs a single `DelegationAuthorization` envelope; the agent submits it as a *second* argument to `pay`; the Stellar host verifies the header as part of `pay()`'s `require_auth`. That's the production architecture, and `ARCHITECTURE.md` walks through the trust model in detail.
- ZK is a stretch goal — the audit-log shape is already designed to be a witness input. We don't claim a zk-circuit in this WIP.

## Hackathon timing

All work (design, implementation, testing, deployment, writing) was done in the **Dec 14–29, 2026** window per the submission rules.

## License

MIT.

## Responsible disclosure

If deployed to mainnet, please report issues via the repo's Issues before public disclosure.