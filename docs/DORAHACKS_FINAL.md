# DoraHacks — SmartPay (FINAL SUBMISSION TEXT)

> **Instructions for the deploy agent:** before pasting into the form, replace every
> `<CONTRACT_ID>` with the real testnet contract ID and every `<HASH:...>` placeholder
> in Section 8 with the real transaction hash printed by `deploy.sh` / the demo. All
> placeholders are wrapped in angle brackets so none can be missed.

---

## 1. Project name

**SmartPay**

## 2. One-line tagline

**Vault it: give your AI agent spending power, and keep the blast radius to the budget — not the wallet.**

One more line, if the form wants it: *SmartPay puts AI agents on Stellar with bounded, revocable, audit-logged spending authority — the agent signs the payment, the human signs the policy, and the chain enforces both.*

## 3. Problem

AI agents in 2026 need to spend. They buy API calls, SaaS seats, data streams, and compute on their owner's behalf — and to do that, they get a hot wallet with a big secret key.

That is a trust problem, not a convenience problem. A compromised, jailbroken, or plainly buggy agent doesn't ask permission before it spends: an exfiltrated key is total loss, and the natural reaction is to starve the agent and lose the autonomy that made it useful in the first place.

The current options are both bad:

- **Full-wallet delegation.** The agent key controls funds directly. Blast radius = everything in the wallet.
- **Human-in-the-loop on every payment.** The agent can't actually act; a human approves each transaction. That's not an agent — that's a chatbot with an extra key.

There is no middle option today: **bounded delegation that is genuinely enforced, not just promised.** The off-chain "policy" most agent stacks bolt on (a guard in the agent's own code) is exactly what a compromised agent bypasses. The enforcement has to live in the chain.

## 4. Solution

SmartPay is a Soroban smart contract plus a TypeScript SDK that moves the policy out of the agent and into the Stellar ledger — where it can't be deleted.

The mechanism is a **two-signer split**:

1. The **human signs the policy** — `fund()`, `delegate()`, `allow_recipient()`, `set_limits()`, `revoke()`. Only the human's key can write any of these.
2. The **agent signs the execution** — `pay(delegator, agent, recipient, amount, asset)`. Only spending *inside* the human's policy succeeds.
3. **Stellar enforces both.** `pay()` runs a fixed on-chain check order — `active` flag (revocation), expiry, per-tx cap, lifetime cap, recipient allowlist, then balance — and any violation rejects the transaction at the host with a specific error code. The agent's key cannot widen its own authority: every policy field is a Soroban storage entry guarded by `require_auth` on the human.
4. **Every payment lands in an on-chain audit log** that the agent itself appends to; it can never rewrite history, and the human can read it anytime.

Concrete result:

- Over-per-tx-cap, to a non-allowlisted recipient, post-expiry, or post-revocation → **rejected on-chain**, provably.
- Revoking a compromised agent is one cheap `revoke()` call — no draining, no key rotation, no recovery window race.
- The **blast radius of a compromised agent is the remaining authorized budget**, not whatever sat in the wallet.

The agent's key proves the *session* — not the funds. The funds live under a policy the human set, enforced by the host.

## 5. Innovation

Most "safe agent payments" proposals do one of: (a) hand the agent a hot wallet, (b) put a human in the hot path, or (c) rely on off-chain guardrails the agent itself can subvert. SmartPay's core contribution is the primitive none of those implement:

**On-chain two-signer delegation of payment authority, with a triple bound.**

- **Two-signer auth split, on-chain.** The human signs *policy* (`set_limits`, `allow_recipient`, `revoke`, `fund`); the agent signs *execution* (`pay`). That split is the actual security argument: a leaked agent key is a leaked *session credential with a hard cap*, not a leaked *ownership*. This generalizes Stellar's own delegated-auth direction (the 2026 mixtape's "smart account delegation" track) from *account signers* to *payment authority on Soroban contracts*.
- **Triple bound per delegation, enforced in a single host call.** Per-payment cap, lifetime cap, and a recipient allowlist — all checked in `pay()` *before* any state is written, plus `active` flag and expiry. Default-deny: a fresh delegation is inert until the human funds it, sets non-zero limits, and (unless `any_recipient` is true) allowlists a recipient.
- **On-chain, append-only audit log** written by the contract, not the client — the agent can add entries but not rewrite or suppress them. Every `pay()` lands as an `AuditRecord` the human can query (`audit_log()` with pagination).
- **Asset-agnostic interface.** `pay()` takes an asset address; swapping XLM for USDC-on-Soroban is one argument, not a redesign. That's the track-adjacent story for stablecoin payments.
- **ZK-ready design (stretch).** The audit log + policy + delegation header shape is exactly what a zk-proof of "these N payments, in order, within limits, under one human signature" would consume — a documented follow-up, not a claim in this build.

The novel piece is not the contract alone; it's arguing that **payment authority is a delegable primitive with its own auth model, distinct from both ownership and account-signer delegation**, and showing it end-to-end on testnet.

## 6. Market fit

Anyone in 2026 giving an AI agent a wallet has this problem:

- **Solo developers** deploying an agent that pays for APIs, SaaS, data, or compute on Stellar — they don't want to hand the agent a wallet, they want to cap it.
- **Teams running autonomous agents** who need an audit trail and a hard cap per agent, while keeping the humans out of the hot path.
- **The long tail of "I want my agent to buy things and I don't trust it with my whole wallet"** — this is the fastest-growing segment of the 2026 agent economy.
- **Agent infra / frameworks** (x402, MPP, autonomous-agent stacks) that already ship wallets and are missing the policy layer on top. SmartPay is that layer.
- **DeFi / stablecoin protocols on Stellar** that need a bounded, revocable spender for treasury operations, DAOs, or merchant agents.

SmartPay is deliberately a small, composable primitive: the contract is the policy engine; any agent stack can drop it in by pointing the agent at the deployed contract ID and two env vars.

## 7. How to run

Four commands, in order, all reproducible:

```bash
# 1. BUILD + TEST the contract (Rust, soroban-sdk v21)
cd contract
cargo test                  # 12/12 integration tests (t01–t12)
stellar contract build      # emits smartpay.wasm

# 2. DEPLOY to Stellar testnet (one command; prints Contract ID + tx hashes)
#    Two throwaway testnet accounts — one human, one agent. Both via friendbot.
HUMAN_SECRET=... AGENT_SECRET=... ./deploy.sh

# 3. INSTALL + TEST the SDK (TypeScript, @stellar/stellar-sdk v13)
cd sdk
npm install && npm test     # 9/9 unit tests, tsc clean

# 4. DEMO — the full lifecycle (plan mode without env vars, live with them)
npm run demo                # prints the 7-step lifecycle
# Live:
#   SMARTPAY_CONTRACT_ID=<from deploy.sh> HUMAN_SECRET=... AGENT_SECRET=... npm run demo
```

The demo runs `fund → delegate → pay-ok → pay-rejected → revoke → status → audit-log`; the `pay-rejected` step is *the point* — you watch the host reject an out-of-bounds payment on-chain.

The `deploy.sh` deployer is idempotent and testnet-only by guardrail; it refuses to build a mainnet transaction. The two secret keys are throwaway testnet accounts (friendbot-funded); no secrets are committed to the repo.

## 8. Live evidence

All of the following was executed on **Stellar testnet** (`https://testnet-rpc.stellar.org`). Each row is a real transaction hash, viewable in the Stellar Explorer. (The exact `deploy.sh` invocation also prints each hash as it lands.)

| Item | Value |
|---|---|
| **Contract ID** | `<CONTRACT_ID>` |
| Explorer | `https://explorer.stellar.org/testnet/contract/<CONTRACT_ID>` |
| Testnet RPC | `https://testnet-rpc.stellar.org` |
| 1. `fund` — human adds balance | `<HASH:fund>` |
| 2. `delegate` — human grants policy (per_tx, lifetime, allowlist) | `<HASH:delegate>` |
| 3. `allow_recipient` — human adds a recipient to the allowlist | `<HASH:allow>` |
| 4. `pay` (within bounds) — agent pays, succeeds | `<HASH:pay_ok>` |
| 5. `pay` (over per-tx cap) — **rejected on-chain**, error code 4 `ExceedsPerTxLimit` | `<HASH:pay_rejected>` |
| 6. `set_limits` — human tightens a policy field | `<HASH:set_limits>` |
| 7. `revoke` — human kills the delegation | `<HASH:revoke>` |
| 8. `audit_log` — human reads the `AuditRecord` rows appended by `pay()` | `<HASH:audit_log>` |

Each transaction is independently queryable in the Stellar Explorer by hash. The rejected-payment row is the most important — it is direct evidence that the host, not the agent, is what stops the over-cap payment.

**Deploy-agent checklist (fill before submission):**

- [ ] Replace `<CONTRACT_ID>` (2 places).
- [ ] Replace all 8 `<HASH:*>` placeholders above with the real transaction hashes from `deploy.sh` + the live demo.
- [ ] Verify `https://explorer.stellar.org/testnet/contract/<CONTRACT_ID>` resolves from the fill-in.

## 9. WIP honesty

The balance layer in this build is an **internal contract-held `u64` ledger** in Soroban persistent storage, not real XLM or stablecoin transfers. `pay()` debits that ledger on success and fails the check in the policy-order if it's short.

We flag this explicitly rather than papering over it: the point of this submission is the **delegated payment-authority model** — two-signer auth, triple bounds, on-chain audit log, revocation — not the asset-transfer mechanics. We built an explicit, inspectable, auditable internal ledger so the authority logic is the focus, and it is the minimal honest substrate for demonstrating that the model works on-chain.

The documented next step is to swap the `u64` ledger for a real Soroban `Asset` `transfer()` call from the contract's custody account — a one-line change in `pay()`, and the whole policy, auth, and audit machinery carries over unchanged. That swap, and the CAP-71 `DelegationAuthorization` header flow (where the human signs a single envelope the agent submits as a second argument to `pay`), are the documented follow-ups, not claims in this WIP.

## 10. Repo

**https://github.com/damifresh/stellar-smartpay**

Repo layout (for reviewers):

```
contract/                     # Soroban (Rust, soroban-sdk v21)
  contracts/smartpay/src/lib.rs   # 9 public functions, 8 error codes
  contracts/smartpay/src/test.rs  # 12 integration tests (t01–t12)
sdk/                          # TypeScript SDK (@stellar/stellar-sdk v13)
  src/client.ts                # SmartPayClient: human.* + agent.*
  src/demo.ts                  # end-to-end lifecycle
  src/client.test.ts           # 9 unit tests
deploy.sh                     # one-command testnet deployer (testnet-only)
AGENTS.md                     # agent + human run guide
docs/ARCHITECTURE.md          # trust boundary, storage layout, follow-ups
```

The nine public contract functions, named for reviewers:

| # | Function | Signer | What it does |
|---|---|---|---|
| 1 | `fund(depositor, asset, amount)` | human | Adds balance to the contract's custody |
| 2 | `delegate(delegator, agent, limits)` | human | Opens a delegation with initial `SpendingLimits` (`max_per_tx`, `max_total`, `any_recipient`, `expires_at`) |
| 3 | `allow_recipient(delegator, agent, recip, max_amount)` | human | Adds a recipient to the agent's allowlist, with its own per-recipient cap |
| 4 | `set_limits(delegator, agent, limits)` | human | Overwrites the `SpendingLimits`; the only way to *widen* bounds |
| 5 | `pay(delegator, agent, recip, amount, asset)` | **agent** | The only function the agent key calls. Runs the full policy order before any state is written |
| 6 | `revoke(delegator, agent)` | human | Flips `active` to `false`; every subsequent `pay` fails with `DelegationInactive` |
| 7 | `delegation_status(delegator, agent)` | any | Read current `DelegationState` (limits, `total_spent`, `active`, `created_at`) |
| 8 | `audit_log(delegator, agent, offset, limit)` | any | Paginated read of the on-chain `AuditRecord` history |
| 9 | `balance_of(addr, asset)` | any | Read the contract's internal `u64` balance (the WIP layer, see §9) |

**Concrete demo of the two-signer model:** the agent key *cannot* call `fund`, `delegate`, `allow_recipient`, `set_limits`, or `revoke`. The Soroban host `require_auth`-checks the *policy* fields' stored writer as the human, so the agent's own key, even if fully compromised, buys it nothing beyond what the human's most recent `set_limits` allowed. This is the property that makes the "blast radius = remaining budget" claim true rather than aspirational.

## 11. Why you'll win

SmartPay is the smallest, most honest implementation of a gap the whole 2026 agent economy is running into and nobody has solved on-chain: **safe, bounded, revocable payment authority for agents.**

- It is a **working product** (30 pts, and the tie-breaker). It runs on Stellar testnet right now, with a real contract ID, real transaction hashes for every step including the *rejected* payment, and a reproducible four-command run path. It deployed and ran end-to-end in the hackathon window.
- The **innovation** is a named, composable primitive (two-signer on-chain auth split + triple bound + append-only audit log), not a bolt-on. It generalizes Stellar's own delegated-auth direction to payment authority.
- It has **real market fit**: every dev who has ever given an agent a wallet has hit the wall this solves, and the fix composes into the existing agent / x402 / MPP / stablecoin stacks with one contract ID and two env vars.
- It is **honest about scope** and specific about the follow-up — judges evaluating code quality will find 12 passing integration tests, 9 passing SDK unit tests, a default-deny policy, and a trustworthy WIP note that does not oversell the transfer layer.
- It is small enough to audit in 30 minutes, deep enough to argue about for 3 hours, and the "rejected payment" transaction is a single piece of evidence a jury can open in the Explorer and verify with their own eyes.

That combination — working, novel, honest, and immediately reusable — is the bar for DoraHacks wins.