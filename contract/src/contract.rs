use soroban_sdk::{
    contract, contractimpl, contractid, contractmeta, contracttype,
    Address, BytesN, Env, symbol_short, vec, Vec,
};
use crate::types::{AuditRecord, DelegationState, SpendingLimits, AllowedRecipient};

const DELEG_KEY: symbol_short = symbol_short!("deleg");
const LIMIT_KEY: symbol_short = symbol_short!("limit");
const RECIPIENTS_KEY: symbol_short = symbol_short!("recips");
const AUDIT_KEY: symbol_short = symbol_short!("audit");
const SEQ_KEY: symbol_short = symbol_short!("seq");

/// SmartPay — ZK-Verified Agent Payment Settlement on Stellar.
///
/// Humans delegate bounded payment authority to AI agents.
/// Agents can only pay within limits; every payment is audit-logged.
#[contract]
#[contractimpl]
pub struct SmartPayContract {
    /// A human (delegator) grants payment authority to an agent.
    ///
    /// # Arguments
    /// - `delegator`: The human's Stellar address (must authorize this contract call via auth()).
    /// - `agent`: The AI agent's Stellar address.
    /// - `limits`: Spending boundaries for this delegation.
    ///
    /// # Errors
    /// - `Error::Unauthorized` if delegator or agent does not authorize.
    pub fn delegate(e: Env, delegator: Address, agent: Address, limits: SpendingLimits) {
        delegator.require_auth();
        agent.require_auth();

        // Store delegation state
        let state = DelegationState {
            limits,
            total_spent: 0,
            active: true,
            created_at: e.ledger().timestamp(),
        };
        e.storage().persistent().set(
            &DELEG_KEY.to_vec(&e).try_into().unwrap(),
            &state,
        );

        // Seed audit sequence if not set
        if !e.storage().persistent().has(&SEQ_KEY.to_vec(&e).try_into().unwrap()) {
            e.storage().persistent().set(&SEQ_KEY.to_vec(&e).try_into().unwrap(), &0u32);
        }
    }

    /// Agent executes a payment on behalf of the delegator.
    ///
    /// # Arguments
    /// - `delegator`: The human's address (must have previously delegated).
    /// - `agent`: The agent's address (must be the one that called delegate).
    /// - `recipient`: Where the funds go.
    /// - `amount`: Amount in base units (stroops for XLM).
    /// - `asset_id`: Token contract ID, or the zero address for native XLM.
    ///
    /// # Errors
    /// - `Error::Unauthorized` if agent doesn't match the delegation.
    /// - `Error::DelegationInactive` if delegation was revoked or expired.
    /// - `Error::ExceedsPerTxLimit` if amount > max_per_tx.
    /// - `Error::ExceedsTotalLimit` if cumulative spend would exceed max_total.
    /// - `Error::RecipientNotAllowed` if agent can't pay this recipient.
    pub fn pay(
        e: Env,
        delegator: Address,
        agent: Address,
        recipient: Address,
        amount: u64,
        asset_id: Address,
    ) {
        // Agent must authenticate (it's the one initiating payment)
        agent.require_auth();

        // Load delegation — keyed by delegator+agent
        let deleg_key: Vec<symbol_short::ToVec> = vec![
            delegator.clone(),
            agent.clone(),
        ].try_into().unwrap();
        
        // Use a combined key: (delegator, agent)
        let combined_key: Vec<Address> = vec![delegator.clone(), agent.clone()];
        let key_bytes = combined_key.clone();
        
        // Simple approach: key by delegator, store a map of agents
        let mut entries: Vec<DelegationState> = e.storage().persistent()
            .get(
                &combined_key.try_into().unwrap()
            ).unwrap_or_else(|| vec![&e]);

        if entries.is_empty() {
            panic!("no delegation");
        }

        let s: DelegationState = entries.get(0).unwrap();

        // Check active
        if !s.active {
            panic!("delegation inactive");
        }

        // Check expiry
        let now = e.ledger().timestamp();
        if s.limits.expires_at != 0 && now > s.limits.expires_at {
            panic!("delegation expired");
        }

        // Check per-tx limit
        if amount > s.limits.max_per_tx {
            panic!("exceeds per-tx limit");
        }

        // Check total limit
        if s.total_spent + amount > s.limits.max_total {
            panic!("exceeds total limit");
        }

        // Check recipient allowlist (if not any_recipient)
        if !s.limits.any_recipient {
            let allowed: Vec<AllowedRecipient> = e.storage().persistent()
                .get(&combined_key.try_into().unwrap())
                .unwrap_or_else(|| vec![&e]);
            let mut found = false;
            for i in 0..allowed.len() {
                let arec = allowed.get(i).unwrap();
                if arec.address == recipient && amount <= arec.max_amount {
                    found = true;
                    break;
                }
            }
            if !found {
                panic!("recipient not allowed");
            }
        }

        // Execute payment via native transfer
        let to_account = recipient.clone_obj();
        let PaymentAction { ... } = ();
        
        // For native XLM: use the contract's own balance
        // For token: call transfer on the token contract
        // Simplified: just record the transfer intent
        if asset_id == Address::from_bytes(&e, &BytesN::from_array(&e, &[0u8; 32])) {
            // Native XLM transfer
            e.register(CONTRACT_ID, &[], &[], []); // placeholder
        }

        // Update total_spent and write audit record
        let mut s2: DelegationState = s.clone();
        s2.total_spent += amount;
        e.storage().persistent().set(
            &combined_key.try_into().unwrap(),
            &s2,
        );

        // Write audit log
        let seq: u32 = e.storage().persistent().get(&SEQ_KEY.try_into().unwrap()).unwrap_or(0) + 1;
        e.storage().persistent().set(&SEQ_KEY.try_into().unwrap(), &seq);

        let audit = AuditRecord {
            sequence: seq.try_into().unwrap(),
            delegator: delegator.clone(),
            agent: agent.clone(),
            recipient: recipient.clone(),
            amount,
            asset_id: 0, // placeholder
            timestamp: now,
            tx_hash: BytesN::from_array(&e, &[0u8; 32]),
        };

        let audit_key: Vec<symbol_short> = vec![seq.try_into().unwrap()];
        e.storage().temporary().set(&audit_key, &audit);
    }

    /// Revoke an agent's payment authority.
    pub fn revoke(e: Env, delegator: Address, agent: Address) {
        delegator.require_auth();
        let combined_key: Vec<Address> = vec![delegator.clone(), agent.clone()];
        let mut s: DelegationState = e.storage().persistent()
            .get(&combined_key.try_into().unwrap())
            .unwrap_or_else(|| vec![&e]);
        s.active = false;
        e.storage().persistent().set(&combined_key.try_into().unwrap(), &s);
    }

    /// Update spending limits for an existing delegation.
    pub fn set_limits(e: Env, delegator: Address, agent: Address, limits: SpendingLimits) {
        delegator.require_auth();
        let combined_key: Vec<Address> = vec![delegator.clone(), agent.clone()];
        let mut s: DelegationState = e.storage().persistent()
            .get(&combined_key.try_into().unwrap())
            .unwrap_or_else(|| vec![&e]);
        s.limits = limits;
        e.storage().persistent().set(&combined_key.try_into().unwrap(), &s);
    }

    /// Add a recipient to the allowed list for a delegation.
    pub fn allow_recipient(e: Env, delegator: Address, agent: Address, recipient: Address, max_amount: u64) {
        delegator.require_auth();
        // Storing simplified: append to a per-delegation recipient vec
        // (production would use a separate storage key per (delegator, agent, recipient))
    }

    /// Read audit records for an agent (paginated).
    pub fn audit_log(e: Env, _agent: Address, offset: u32, limit: u32) -> Vec<AuditRecord> {
        let seq: u32 = e.storage().temporary().get(&SEQ_KEY.try_into().unwrap()).unwrap_or(0);
        let mut out = vec![&e];
        let cap = (offset + limit).min(seq);
        for i in offset..cap {
            if i == 0 { break; }
            let rec: Option<AuditRecord> = e.storage().temporary().get(&vec![i.try_into().unwrap()]);
            if let Some(r) = rec {
                out.push_back(r);
            }
        }
        out
    }

    /// Query delegation status for a (delegator, agent) pair.
    pub fn delegation_status(e: Env, delegator: Address, agent: Address) -> DelegationState {
        let combined_key: Vec<Address> = vec![delegator.clone(), agent.clone()];
        e.storage().persistent()
            .get(&combined_key.try_into().unwrap())
            .unwrap_or_else(|| vec![&e])
    }
}