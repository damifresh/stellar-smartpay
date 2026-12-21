use soroban_sdk::{contracttype, Address, BytesN, vec, symbol_short, Vec};

/// Spending limits for a delegated agent.
#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct SpendingLimits {
    /// Maximum amount per transaction (in stroops for native, base units for tokens).
    pub max_per_tx: u64,
    /// Maximum total spend across all transactions (lifetime cap).
    pub max_total: u64,
    /// Whether the agent can pay any recipient (true) or only pre-authorized ones (false).
    pub any_recipient: bool,
    /// Expiry timestamp (unix seconds). 0 = never expires.
    pub expires_at: u64,
}

/// On-chain audit record for each payment.
#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct AuditRecord {
    pub sequence: u32,
    pub delegator: Address,
    pub agent: Address,
    pub recipient: Address,
    pub amount: u64,
    pub asset: u32, // 0 = native XLM, otherwise token contract ID (lower 32 bits, full ID stored separately)
    pub timestamp: u64,
    pub tx_hash: BytesN<32>,
}

/// Delegation state stored per (delegator, agent) pair.
#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct DelegationState {
    pub limits: SpendingLimits,
    pub total_spent: u64,
    pub active: bool,
    pub created_at: u64,
}

/// Per-agent allowed recipient list entry.
#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct AllowedRecipient {
    pub address: Address,
    pub max_amount: u64,
}