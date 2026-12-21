# DoraHacks Submission — SmartPay

**Project:** SmartPay — Bounded Delegation of Payment Authority for AI Agents
**Hackathon:** Stellar Hacks: Full Orbit
**Repo:** https://github.com/damifresh/stellar-smartpay
**Author:** damifresh (solo)

---

## What it does

SmartPay is a Soroban smart contract + TypeScript SDK that lets a person
**delegate bounded, revocable, audit-logged payment authority** to an AI agent
on Stellar — without handing the agent a hot wallet with a large secret key.

- **Human** signs the policy: how much per tx, how much in total, who can
  receive it, and until when.
- **Agent** signs each payment, and can only pay *within* those bounds.
- **Stellar enforces both.** An over-cap, to-a-non-allowlisted, or post-expiry
  payment fails on-chain. The agent's key cannot be used to widen its own
  authority — only the human's signature can.
- **Every payment** is written to the contract's on-chain audit log.

The blast radius of a compromised agent is the *remaining authorized budget*,
not whatever was sitting in the wallet.

## The 2026 Mixtape connection

- **Agents got wallets** (x402 / MPP). SmartPay is the *policy layer* that
  makes an agent's wallet safe to fund: the agent holds a session key that
  proves only payment intent within bounds, never ownership of the funds.
- **Smart account delegation** (delegated auth). SmartPay applies the same
  "signatory split" principle to *payment authority* on Soroban, not just
  account signers.
- **DeFi / Payments / Stablecoins.** The contract is asset-agnostic; today it
  uses an internal `u64` balance ledger (honest WIP — see below), and the
  follow-up swaps that for a real Soroban `Asset` transfer.

## Who it's for (market fit)

- Individual developers running AI agents that need to pay for APIs, SaaS,
  data, or compute on Stellar.
- Teams deploying autonomous agents who need an audit trail and a hard cap on
  how much an agent can move.
- The "I want my agent to buy things, but I don't trust it with my whole
  wallet" crowd — a large and growing segment in 2026.

## Innovation

Most agent-payment proposals either (a) give the agent a hot wallet (total loss
on exfil) or (b) route every payment through human approval (no autonomy).
SmartPay is the middle path: **the agent's key proves the session, not the
funds.** The funds live under a policy the human set. This two-signatory split
(human = policy, agent = session) enforced *on-chain* with per-tx and lifetime
caps, recipient allow-lists, and expiry, is the novel primitive.

## What actually runs (Working product — 30 pts)

- **Contract:** 423-line Soroban contract (`contract/contracts/smartpay/src/lib.rs`),
  9 public functions, `soroban-sdk = "21"`.
  - `cargo test` → **12/12 integration tests pass** (t01–t12 cover the full
    lifecycle: fund, delegate, pay ok, pay over per-tx, pay over total, pay to
    non-allowlisted, expired, revoked, audit log, balance).
  - `stellar contract build` → `contracts/smartpay/target/wasm32v1-none/release/smartpay.wasm`
- **SDK:** TypeScript, `@stellar/stellar-sdk` v13.3.0, real Soroban transport
  (`contract.Client.fromWasm()` + `assembled.signAndSend()`).
  - `tsc` → clean
  - `npm test` → **9/9 unit tests pass**
  - `npm run demo` → prints full 7-step lifecycle in plan mode; goes live when
    env vars are set.
- **Deploy:** `./deploy.sh` → one command, testnet only, prints contract ID +
  tx hashes.

### Live on Stellar testnet

| Entry | Value |
|---|---|
| Contract ID | `<filled post-deploy>` |
| Explorer | `https://explorer.stellar.org/testnet/contract/<contract_id>` |
| Deploy tx | `<filled post-deploy>` |
| Fund tx | `<filled post-deploy>` |
| Pay-ok tx | `<filled post-deploy>` |
| Pay-rejected tx | `<filled post-deploy>` |
| Revoke tx | `<filled post-deploy>` |

## Honest work-in-progress note

The balance layer is an **internal contract-held `u64` ledger**, not real XLM
transfers. This is a deliberate choice: the point of the demo is the
*delegated-payment-authority model*, not the Stellar transfer mechanics. We
built an explicit, inspectable, auditable internal ledger so the authority
logic is the focus, and we're flagging it here rather than pretending the
asset-transfer path is done. The follow-up (swap the `u64` ledger for a real
Soroban `Asset` `transfer`) is listed in `docs/ARCHITECTURE.md` as the next
step.

## How to run

```bash
# Prereqs
brew install stellar-cli          # v30
rustup target add wasm32v1-none

# Build + test the contract (12 integration tests)
cd contract
cargo test
stellar contract build

# Deploy to testnet (one command; prints Contract ID + tx hashes)
# Requires HUMAN_SECRET + AGENT_SECRET set to throwaway testnet keys
HUMAN_SECRET=... AGENT_SECRET=... ./../deploy.sh

# SDK (no Rust toolchain needed)
cd sdk
npm install
npm test                   # 9/9
npm run demo               # plan mode (no env vars)
# Live mode:
SMARTPAY_CONTRACT_ID=<from deploy.sh> HUMAN_SECRET=... AGENT_SECRET=... npm run demo
```

Full details, failure modes, and the WIP note are in `AGENTS.md` and
`README.md`.

## Links

- Repo: https://github.com/damifresh/stellar-smartpay
- Explorer (post-deploy): https://explorer.stellar.org/testnet/contract/<contract_id>
- Demo (plan mode, no auth): `cd sdk && npm run demo`

---
*All keys used are throwaway testnet accounts funded via friendbot. No secret
keys are committed to the repo.*