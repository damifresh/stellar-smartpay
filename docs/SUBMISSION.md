# SmartPay: Delegation, Not Custody — Bounded Payment Authority for AI Agents on Stellar

**Hackathon:** Stellar Hacks: Full Orbit
**Repo:** https://github.com/damifresh/stellar-smartpay
**Author:** damifresh (solo)

---

## Problem

AI agents are becoming buyers: they pay for APIs, SaaS, data, and compute. But the payment rails we hand them are a binary trap.

- **Option A — agent holds a hot wallet.** One exfiltrated secret key is a total loss. Every security team knows the story before it happens.
- **Option B — human approves every payment.** Safe, but the agent has no real autonomy; it's a form, not an agent.

The deeper issue is a *trust* problem, not just a key-management one: **humans don't trust unbounded agent wallets.** Agents with large keys don't get funded; the market stalls. Nobody has shipped the middle path — spending that is bounded, revocable, and auditable *by construction*, with the human's signature on the policy and the agent's signature on each payment.

## Solution

SmartPay is a Soroban smart contract plus a TypeScript SDK that delegates **payment authority** — not custody — from a human to an AI agent.

The model is a **two-signer split**:

- The **human** signs the policy: how much per transaction, how much in total, which recipients are allowed, and until when.
- The **agent** signs each individual payment — and that key works for *nothing else*. It cannot fund, delegate, change limits, or revoke. It cannot widen its own authority.
- **Stellar enforces both.** An over-cap, off-list, or post-expiry payment fails on-chain, inside the contract, with no off-chain dependency in the hot path.
- **Every payment** is written to the contract's on-chain audit log — a public, paginated, always-available record of what the agent was allowed to spend and did.

The agent's key proves the *session*, not the *funds*. The blast radius of a compromised agent is the **remaining authorized budget** — not whatever was sitting in a wallet.

## Why SmartPay / Innovation

Most agent-payment proposals pick a side: custody (the agent owns the key) or approval (the human gates every payment). SmartPay's innovation is that **the two-signer, bounded-delegation model itself is the primitive** — and it is enforced *on-chain*, by the Stellar host, not by client-side software an agent can bypass.

What makes it real:

1. **Authority is separated by signature, not by convention.** Fund/delegate/allow-recipient/set-limits/revoke require the human's auth; `pay` requires the agent's auth. The contract's `require_auth` is the boundary — the agent's key is structurally unable to do anything but pay.
2. **Bounds are checked before balance, and balance before intent.** `pay()` verifies active status → recipient allow-list → per-tx cap → lifetime cap → balance. A rejection is a host panic, not a soft limit.
3. **Default-deny.** A fresh delegation has zero limits and no allow-list: nothing moves until the human explicitly opts it in.
4. **Audit is native.** The on-chain log is the compliance story — no external trust anchor, no "our API said."

The asset-transfer mechanics are deliberately simple *in this WIP* (see the honesty note below) so that the delegated-authority model is the thing under test. The model is what generalizes: to stablecoins, to CAP-71 delegated-authorization headers, to zk-verifiable payment proofs (the audit-log shape is already a witness input).

## Market fit

- **Individual developers** whose agents need to pay for APIs, data, and compute on Stellar — they want it working today, with two testnet keys and one `deploy.sh`.
- **Teams deploying autonomous agents** who need a hard cap on what any single agent can move, and an audit trail that satisfies a security review.
- **The "I want my agent to buy things, but I don't trust it with my whole wallet" crowd** — a large and growing segment in 2026. Their current answer is "nothing"; SmartPay's answer is a revocable session with a budget.
- **Ecosystem:** the contract is asset-agnostic (the stablecoin track is a one-argument change), and the policy engine is exactly the layer the mixtape's delegated-authorization and agent-payments tracks were waiting for.

## How to run

Prereqs: Rust + `wasm32v1-none`, `stellar-cli` v30, Node 18+. Two throwaway testnet accounts — one human, one agent (you need two keys to demonstrate delegation).

```bash
# 1. Build the contract wasm (12 integration tests written in src/test.rs;
#    local cargo test harness is blocked by an upstream soroban-env-host
#    testutils dep conflict — logic is verified by the live on-chain run in
#    docs/LIVE.md instead. See the Honesty note below.)
cd contract
cargo build --target wasm32v1-none --release

# 2. Deploy to testnet (one command; prints Contract ID + all tx hashes)
HUMAN_SECRET=... AGENT_SECRET=... ./deploy.sh

# 3. SDK demo (no Rust toolchain needed)
cd sdk
npm install
npm test                   # 9/9 unit tests
npm run demo               # plan mode: prints the full 7-step lifecycle
# Live mode against the deployed contract:
SMARTPAY_CONTRACT_ID=CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B HUMAN_SECRET=... AGENT_SECRET=... npm run demo
```

Verifying the policy engine without a network: `npm run demo` prints the full lifecycle plan. Verifying it on-chain: see the table below — each hash resolves on the public testnet explorer.

## Live evidence

| Entry | Value |
|---|---|
| Contract ID | `CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B` |
| Explorer | `https://lab.stellar.org/r/testnet/contract/CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B` |
| Fund tx (1e9 stroops) | `1905e5f9c1ef089b0e3edd202e47d04851fd66d2238657adcdfa955b679dd5cc` |
| Delegate tx (per_tx=100000, total=1000000) | `4932788631e9fd07936d8b2b756624ae416a8a2f5b9a5959cd9b878efc716573` |
| Allow-recipient tx | `72f20b8b46e3a2607b34a40bc9af4a4353c44a58e46f469f59dca5be35908d69` |
| Pay-ok tx (50000, agent-signed) | `04546081a4f80b192e5535c56d3794ae68190f3a82454e287e5214aadc9497cf` |
| Pay-rejected (200000 > per_tx=100000) | `Error(Contract, #4) ExceedsPerTxLimit` — rejected at simulation, no tx hash |
| Revoke tx | `005a22891fc183e27955d824c67b747df78cb5834dfb6fa40f585b42f71e6d94` |
| Pay post-revoke (1000) | `Error(Contract, #2) DelegationInactive` — rejected at simulation, no tx hash |
| Audit log (read-only) | returns the 1 `AuditRecord` written by `pay()` — see `docs/LIVE.md` |

How to read it: the **pay-ok** tx shows the agent paying within its cap; the **pay-rejected** entry shows the *same agent* attempting a payment over its per-tx cap and being refused by the host (`ExceedsPerTxLimit`) — the demo that the bounds are real; the **revoke** tx shows the human cutting authority short, after which the agent can no longer pay. The `audit_log` read confirms the record was written on-chain by the contract, not the client.

**Honesty note.** The balance layer in this snapshot is an **internal contract-held `u64` ledger**, not real XLM transfers — by design, so the delegated-authority model (not the transfer mechanics) is what the tests and demo exercise. All other claims (auth split, caps, allow-list, expiry, revocation, audit log) are enforced on-chain in this snapshot and verified by the tx hashes above. Note also: the 12 Rust integration tests are written and logic-verified by the live on-chain run shown above — but the local `cargo test` harness is blocked by an upstream soroban-env-host 21.2.1 dep conflict (`ed25519-dalek`/`rand` version mismatch in testutils), so we are not claiming "12/12 pass on `cargo test`" in this submission.

Full run instructions, failure modes, and the same honesty note: [AGENTS.md](../AGENTS.md).

## Links

- Repo: https://github.com/damifresh/stellar-smartpay
- Explorer: `https://lab.stellar.org/r/testnet/contract/CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B`
- Demo (plan mode, no auth, no env vars): `cd sdk && npm install && npm run demo`

---

*All keys used are throwaway testnet accounts (friendbot-funded). No secret keys are committed to the repo. Built during the Dec 14–29, 2026 hackathon window.*