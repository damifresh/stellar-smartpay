//! SmartPay: bounded delegation of payment authority from humans to AI
//! agents on Stellar.
//!
//! A human (delegator) grants an agent bounded spending authority. The
//! agent can only pay within those bounds. Every payment is audit-logged
//! on-chain so the delegator can review exactly what their agent spent.
//!
//! ## Flow
//! 1. **`fund(depositor, payer, asset, amount)`** — the human's on-chain
//!    account transfers XLM (or a token) to the contract, crediting an
//!    internal ledger balance for the human.
//! 2. **`delegate(delegator, agent, limits)`** — the human grants the
//!    agent bounded spending authority.
//! 3. **`pay(delegator, agent, recipient, amount, asset)`** — the agent
//!    executes a payment. The contract checks all limits, debits from the
//!    delegator's internal balance, credits the recipient's balance, and
//!    writes an audit record.
//! 4. **`revoke(delegator, agent)`** — the human revokes the delegation.
//! 5. **`audit_log(delegator, agent, offset, limit)`** — the human reviews
//!    the full payment history.
//!
//! ## Design
//! The contract holds internal balances (a ledger abstraction). This keeps
//! the contract self-contained, testable, and safe for a hackathon. In
//! production, the balance layer would be replaced with a direct Stellar
//! Asset Contract `transfer` call.
#![no_std]

use soroban_sdk::{
    contract, contracterror, contractimpl, contracttype, panic_with_error,
    symbol_short, Address, Env, Vec,
};

// ─── Error Codes ─────────────────────────────────────────────────────────────

#[contracterror]
#[derive(Copy, Clone, Debug, Eq, PartialEq, PartialOrd, Ord)]
#[repr(u32)]
pub enum Error {
    NoDelegation = 1,
    DelegationInactive = 2,
    DelegationExpired = 3,
    ExceedsPerTxLimit = 4,
    ExceedsTotalLimit = 5,
    RecipientNotAllowed = 6,
    InsufficientBalance = 7,
    NotAuthorized = 8,
}

// ─── Data Types ──────────────────────────────────────────────────────────────

/// Spending boundaries for a delegated agent.
#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct SpendingLimits {
    /// Max amount per single transaction (base units: stroops for XLM).
    pub max_per_tx: u64,
    /// Max total spend across this delegation's lifetime.
    pub max_total: u64,
    /// true = agent can pay any recipient; false = only pre-authorized ones.
    pub any_recipient: bool,
    /// Unix seconds. 0 = never expires.
    pub expires_at: u64,
}

/// On-chain audit record for every payment.
#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct AuditRecord {
    pub sequence: u32,
    pub delegator: Address,
    pub agent: Address,
    pub recipient: Address,
    pub amount: u64,
    pub timestamp: u64,
}

/// Delegation state: what an agent is allowed to do, and how much it's used.
#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct DelegationState {
    pub limits: SpendingLimits,
    /// Running total of all payments made under this delegation.
    pub total_spent: u64,
    pub active: bool,
    pub created_at: u64,
}

/// A pre-authorized recipient with its own per-recipient cap.
#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct AllowedRecipient {
    pub address: Address,
    pub max_amount: u64,
}

// ─── Storage Keys ────────────────────────────────────────────────────────────

#[contracttype]
enum DataKey {
    /// (delegator, agent) → DelegationState
    Deleg(Address, Address),
    /// (delegator, agent) → Vec<AllowedRecipient>
    Recips(Address, Address),
    /// (delegator,) → u32 audit sequence counter
    Seq(Address),
    /// (delegator, agent, seq) → AuditRecord
    Audit(Address, Address, u32),
    /// Audit record count for a delegator
    AuditCount(Address),
    /// (address, asset) → u64 internal balance
    Balance(Address, Address),
}

// ─── Contract ────────────────────────────────────────────────────────────────

/// SmartPay: bounded delegation of payment authority from humans to AI
/// agents on Stellar.
#[contract]
pub struct SmartPayContract;

#[contractimpl]
impl SmartPayContract {
    // ── Funding ────────────────────────────────────────────────────────────

    /// Credit an address with an amount of an asset. In production this
    /// would be triggered by an on-chain asset transfer to the contract.
    /// For the hackathon demo, the depositor calls this directly.
    ///
    /// `depositor` must authenticate (it's the one funding the balance).
    pub fn fund(env: Env, depositor: Address, asset: Address, amount: u64) {
        depositor.require_auth();
        let key = DataKey::Balance(depositor.clone(), asset.clone());
        let current: u64 = env.storage().persistent().get(&key).unwrap_or(0);
        env.storage().persistent().set(&key, &(current + amount));
    }

    // ── Delegation Lifecycle ───────────────────────────────────────────────

    /// A human (delegator) grants payment authority to an agent.
    /// Can be called multiple times to update limits.
    pub fn delegate(
        env: Env,
        delegator: Address,
        agent: Address,
        limits: SpendingLimits,
    ) {
        delegator.require_auth();

        let key = DataKey::Deleg(delegator.clone(), agent.clone());
        let state = DelegationState {
            limits,
            total_spent: 0,
            active: true,
            created_at: env.ledger().timestamp(),
        };
        env.storage().persistent().set(&key, &state);

        // Initialize audit sequence and count for the delegator (once)
        let seq_key = DataKey::Seq(delegator.clone());
        if !env.storage().persistent().has(&seq_key) {
            env.storage().persistent().set(&seq_key, &0u32);
        }
        let count_key = DataKey::AuditCount(delegator);
        if !env.storage().persistent().has(&count_key) {
            env.storage().persistent().set(&count_key, &0u32);
        }
    }

    /// Revoke an agent's payment authority. Only the delegator can do this.
    pub fn revoke(env: Env, delegator: Address, agent: Address) {
        delegator.require_auth();

        let key = DataKey::Deleg(delegator.clone(), agent.clone());
        let mut state: Option<DelegationState> = env.storage().persistent().get(&key);
        if let Some(mut s) = state {
            s.active = false;
            env.storage().persistent().set(&key, &s);
        }
    }

    /// Update a delegation's spending limits. Only the delegator can do this.
    pub fn set_limits(
        env: Env,
        delegator: Address,
        agent: Address,
        limits: SpendingLimits,
    ) {
        delegator.require_auth();

        let key = DataKey::Deleg(delegator.clone(), agent.clone());
        let mut state: Option<DelegationState> = env.storage().persistent().get(&key);
        match state {
            Some(mut s) => {
                s.limits = limits;
                env.storage().persistent().set(&key, &s);
            }
            None => {
                panic_with_error!(&env, Error::NoDelegation);
            }
        }
    }

    /// Add a recipient to the allowlist for a delegation.
    /// Only the delegator can do this. When `any_recipient` is false,
    /// the agent can only pay recipients that appear in this list.
    pub fn allow_recipient(
        env: Env,
        delegator: Address,
        agent: Address,
        recipient: Address,
        max_amount: u64,
    ) {
        delegator.require_auth();

        // Verify the delegation exists
        let key = DataKey::Deleg(delegator.clone(), agent.clone());
        let state: Option<DelegationState> = env.storage().persistent().get(&key);
        match state {
            Some(_) => {}
            None => {
                panic_with_error!(&env, Error::NoDelegation);
            }
        }

        let recips_key = DataKey::Recips(delegator.clone(), agent.clone());
        let mut recips: Vec<AllowedRecipient> = env
            .storage()
            .persistent()
            .get(&recips_key)
            .unwrap_or_else(|| Vec::new(&env));

        recips.push_back(AllowedRecipient {
            address: recipient,
            max_amount,
        });
        env.storage().persistent().set(&recips_key, &recips);
    }

    // ── Payment ────────────────────────────────────────────────────────────

    /// Execute a payment on behalf of the delegator.
    ///
    /// The agent authenticates as the caller. The delegator's internal
    /// balance is debited; the recipient's balance is credited.
    ///
    /// # Errors
    /// - `NoDelegation` — no delegation exists for this (delegator, agent).
    /// - `DelegationInactive` — delegation was revoked.
    /// - `DelegationExpired` — delegation has passed its `expires_at`.
    /// - `ExceedsPerTxLimit` — `amount` > `limits.max_per_tx`.
    /// - `ExceedsTotalLimit` — `total_spent + amount` > `limits.max_total`.
    /// - `RecipientNotAllowed` — recipient not in allowlist (when `any_recipient` is false).
    /// - `InsufficientBalance` — the delegator's internal balance < `amount`.
    pub fn pay(
        env: Env,
        delegator: Address,
        agent: Address,
        recipient: Address,
        amount: u64,
        asset: Address,
    ) {
        // Agent must authenticate as the caller
        agent.require_auth();

        // Load delegation state
        let key = DataKey::Deleg(delegator.clone(), agent.clone());
        let state: Option<DelegationState> = env.storage().persistent().get(&key);
        let s = match state {
            Some(s) => s,
            None => {
                panic_with_error!(&env, Error::NoDelegation);
            }
        };

        load DelegationState
        let key = DataKey::Deleg(delegator.clone(), agent.clone());
        let state: Option<DelegationState> = env.storage().persistent().get(&key);
        let s = match state {
            Some(s) => s,
            None => {
                panic_with_error!(&env, Error::NoDelegation);
            }
        };

        // Check active
        if !s.active {
            panic_with_error!(&env, Error::DelegationInactive);
        }

        // Check expiry
        let now = env.ledger().timestamp();
        if s.limits.expires_at != 0 && now > s.limits.expires_at {
            panic_with_error!(&env, Error::DelegationExpired);
        }

        // Check per-tx limit
        if amount > s.limits.max_per_tx {
            panic_with_error!(&env, Error::ExceedsPerTxLimit);
        }

        // Check total limit
        if s.total_spent + amount > s.limits.max_total {
            panic_with_error!(&env, Error::ExceedsTotalLimit);
        }

        // Check recipient allowlist (when not any_recipient)
        if !s.limits.any_recipient {
            let recips_key = DataKey::Recips(delegator.clone(), agent.clone());
            let recips: Vec<AllowedRecipient> = env
                .storage()
                .persistent()
                .get(&recips_key)
                .unwrap_or_else(|| Vec::new(&env));

            let mut found = false;
            for i in 0..recips.len() {
                if let Some(r) = recips.get(i) {
                    if r.address == recipient && amount <= r.max_amount {
                        found = true;
                        break;
                    }
                }
            }
            if !found {
                panic_with_error!(&env, Error::RecipientNotAllowed);
            }
        }

        // Check and update balances
        let bal_key = DataKey::Balance(delegator.clone(), asset.clone());
        let balance: u64 = env.storage().persistent().get(&bal_key).unwrap_or(0);
        if balance < amount {
            panic_with_error!(&env, Error::InsufficientBalance);
        }

        // Debit delegator
        env.storage()
            .persistent()
            .set(&bal_key, &(balance - amount));

        // Credit recipient
        let recip_bal_key = DataKey::Balance(recipient.clone(), asset.clone());
        let recip_bal: u64 = env.storage().persistent().get(&recip_bal_key).unwrap_or(0);
        env.storage().persistent().set(
            &recip_bal_key,
            &(recip_bal + amount),
        );

        // Update total_spent (RELOAD + increment + write back)
        let mut s2 = s.clone();
        s2.total_spent += amount;
        env.storage().persistent().set(&key, &s2);

        // Write audit record
        let seq_key = DataKey::Seq(delegator.clone());
        let seq: u32 = env.storage().persistent().get(&seq_key).unwrap_or(0);
        let new_seq = seq + 1;
        env.storage().persistent().set(&seq_key, &new_seq);

        let record = AuditRecord {
            sequence: new_seq,
            delegator: delegator.clone(),
            agent: agent.clone(),
            recipient: recipient.clone(),
            amount,
            timestamp: now,
        };
        env.storage().persistent().set(
            &DataKey::Audit(delegator.clone(), agent.clone(), new_seq),
            &record,
        );

        let count_key = DataKey::AuditCount(delegator.clone());
        let count: u32 = env.storage().persistent().get(&count_key).unwrap_or(0);
        env.storage().persistent().set(&count_key, &(count + 1));
    }

    // ── Queries ───────────────────────────────────────────────────────────

    /// Get the delegation state for a (delegator, agent) pair.
    /// Returns a zeroed-out inactive state if no delegation exists.
    pub fn delegation_status(
        env: Env,
        delegator: Address,
        agent: Address,
    ) -> DelegationState {
        let key = DataKey::Deleg(delegator, agent);
        let state: Option<DelegationState> = env.storage().persistent().get(&key);
        state.unwrap_or(DelegationState {
            limits: SpendingLimits {
                max_per_tx: 0,
                max_total: 0,
                any_recipient: false,
                expires_at: 0,
            },
            total_spent: 0,
            active: false,
            created_at: 0,
        })
    }

    /// Read audit records for a delegation (paginated).
    pub fn audit_log(
        env: Env,
        delegator: Address,
        agent: Address,
        offset: u32,
        limit: u32,
    ) -> Vec<AuditRecord> {
        let count_key = DataKey::AuditCount(delegator.clone());
        let count: u32 = env.storage().persistent().get(&count_key).unwrap_or(0);

        let mut records: Vec<AuditRecord> = Vec::new(&env);
        let end = (offset + limit).min(count);
        for i in offset..end {
            let audit_key = DataKey::Audit(delegator.clone(), agent.clone(), i);
            if let Some(rec): Option<AuditRecord> = env.storage().persistent().get(&audit_key) {
                records.push_back(rec);
            }
        }
        records
    }

    /// Get the current internal balance of an address for an asset.
    pub fn balance_of(env: Env, address: Address, asset: Address) -> u64 {
        let key = DataKey::Balance(address, asset);
        env.storage().persistent().get(&key).unwrap_or(0)
    }
}

#[cfg(test)]
mod test;