# SmartPay architecture notes

## Trust boundary

```
┌─────────────── Stellar ledger (testnet) ──────────────────────────────┐
│                                                                        │
│   human signer ──sign──▶ fund(A,T) / allow_recipient(id) /             │
│                ──sign──▶ set_limits / revoke                           │
│                                                                        │
│   agent signer ──sign──▶ pay(A,S,T,amount)                             │
│                                                                        │
│   Soroban verifier (host) executes in a WASM sandbox, applying:                 │
│     - auth() against the *signed* caller (agent) for pay                │
│     - policy checks against the human-stored entries (limits, allowlist,│
│       maxLifetime, active), all of which only the human can write        │
└──────────────────────────────────────────────────────────────────────────┘
```

The human and agent sign different transaction envelopes. The contract never sees the human's private key performing `pay`, and the agent's key cannot call `fund`/`allow_recipient`/`set_limits`/`revoke` — those are just other functions and the verifier will reject the auth.

## Policy ordering matters

`pay()` checks, in order:

1. **Active?** `delegation.active == true` (the human can `revoke()` at any time).
2. **Recipient allowlisted?** `recipient_allowed.get(id).unwrap_or(false)`.
3. **Per-payload cap?** `amount <= per_tx_limit`.
4. **Lifetime cap?** `spent lifetime + amount <= max_lifetime`.
5. **Balance enough?** `contract_balance >= amount` — *this is the honesty line*: in this WIP the balance is an internal ledger entry, not a Stellar asset contract transfer.

## What this is NOT (yet)

Not a real CAP-71 "delegated authorization" header yet. The natural next step is:

- human signs a `DelegationAuthorization { delegation_id, recipient, per_tx_limit, max_lifetime, expires_at, signature }`
- agent sends that header to the contract as a *second* argument
- contract verifies the human's signature on the header against a stored `address` (a Stellar key, or a threshold scheme in a later release)
- the header becomes the *source of trust* for any `pay` calls the agent makes, and is emitted as an on-ledger event

That last thing is where ZK enters: we can publish a *range of such delegation headers* + the audit log + the policy, and prove ("these N payments, in order, within limits, under the human's one signature") withoutrevealing which buyer/payer pair. That is the documented ZK stretch goal for a follow-up.

## Storage layout

| Map | Key | Value | Who writes |
|---|---|---|---|
| `balances` | asset | u128 | only `fund()` / `pay()` |
| `delegations` | asset -> (allow list, per-tx, lifetime) | Delegation | only human-signer calls |
| `audit_log` | id -> Vec<log entry> | LogEntry | only `pay()` |

## Limits by default

- per-transaction: 0 (nothing sets it) — human must call `set_limits` first
- max-lifetime: 0
- allow-list: empty (all `pay` calls rejected by allow-list check)

This bias-toward-default-deny is intentional. A new delegation cannot transact until the human explicitly opts it in.