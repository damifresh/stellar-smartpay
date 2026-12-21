#![cfg(test)]

use super::*;
use soroban_sdk::{vec, Address, Env, symbol_short};

/// A dummy asset address used as a stand-in for XLM in tests.
fn dummy_asset(e: &Env) -> Address {
    Address::from_str(&e, "S000000000000000000000000000000000000000000000000000000000XLM0")
}

fn make_addresses(e: &Env) -> (Address, Address, Address, Address) {
    (
        Address::from_str(&e, "S0HUMAN0000000000000000000000000000000000000000000000000HUMAN"),
        Address::from_str(&e, "S0AGENT000000000000000000000000000000000000000000000000AGENT"),
        Address::from_str(&e, "S0RECIPT00000000000000000000000000000000000000000000RCTP01"),
        dummy_asset(e),
    )
}

#[test]
fn test_fund_and_balance() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, _agent, _r, asset) = make_addresses(&e);
    client.fund(&human, &asset, &100_000);
    assert_eq!(client.balance_of(&human, &asset), 100_000);
}

#[test]
fn test_delegate_and_status() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, _r, _asset) = make_addresses(&e);
    let limits = SpendingLimits {
        max_per_tx: 10_000,
        max_total: 50_000,
        any_recipient: true,
        expires_at: 0,
    };
    client.delegate(&human, &agent, &limits);

    let status = client.delegation_status(&human, &agent);
    assert!(status.active);
    assert_eq!(status.limits.max_per_tx, 10_000);
    assert_eq!(status.limits.max_total, 50_000);
    assert_eq!(status.total_spent, 0);
}

#[test]
fn test_delegate_then_pay() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, recipient, asset) = make_addresses(&e);
    client.fund(&human, &asset, &100_000);
    client.delegate(
        &human,
        &agent,
        &SpendingLimits {
            max_per_tx: 10_000,
            max_total: 50_000,
            any_recipient: true,
            expires_at: 0,
        },
    );

    client.pay(&human, &agent, &recipient, &5_000, &asset);

    // Delegation state reflects spend
    let status = client.delegation_status(&human, &agent);
    assert_eq!(status.total_spent, 5_000);

    // Balances moved
    assert_eq!(client.balance_of(&human, &asset), 95_000);
    assert_eq!(client.balance_of(&recipient, &asset), 5_000);

    // Audit log has one record
    let records = client.audit_log(&human, &agent, &0, &10);
    assert_eq!(records.len(), 1);
    let rec = records.get(0).unwrap();
    assert_eq!(rec.amount, 5_000);
    assert_eq!(rec.sequence, 1);
}

#[test]
#[should_panic(expected = "HostError: Error(Contract, #4)")]
fn test_pay_exceeds_per_tx_limit() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, recipient, asset) = make_addresses(&e);
    client.fund(&human, &asset, &100_000);
    client.delegate(
        &human,
        &agent,
        &SpendingLimits {
            max_per_tx: 5_000,
            max_total: 50_000,
            any_recipient: true,
            expires_at: 0,
        },
    );

    // 10_000 > max_per_tx of 5_000
    client.pay(&human, &agent, &recipient, &10_000, &asset);
}

#[test]
#[should_panic(expected = "HostError: Error(Contract, #5)")]
fn test_pay_exceeds_total_limit() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, recipient, asset) = make_addresses(&e);
    client.fund(&human, &asset, &100_000);
    client.delegate(
        &human,
        &agent,
        &SpendingLimits {
            max_per_tx: 20_000,
            max_total: 10_000,
            any_recipient: true,
            expires_at: 0,
        },
    );

    // First payment of 6_000 succeeds
    client.pay(&human, &agent, &recipient, &6_000, &asset);

    // Second payment of 6_000 → total would be 12_000 > 10_000
    client.pay(&human, &agent, &recipient, &6_000, &asset);
}

#[test]
#[should_panic(expected = "HostError: Error(Contract, #2)")]
fn test_revoke_then_pay() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, recipient, asset) = make_addresses(&e);
    client.fund(&human, &asset, &100_000);
    client.delegate(
        &human,
        &agent,
        &SpendingLimits {
            max_per_tx: 10_000,
            max_total: 50_000,
            any_recipient: true,
            expires_at: 0,
        },
    );

    client.revoke(&human, &agent);

    // Pay should fail with DelegationInactive
    client.pay(&human, &agent, &recipient, &1_000, &asset);
}

#[test]
#[should_panic(expected = "HostError: Error(Contract, #1)")]
fn test_pay_with_no_delegation() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, recipient, asset) = make_addresses(&e);
    client.fund(&human, &asset, &100_000);

    // No delegation was created
    client.pay(&human, &agent, &recipient, &1_000, &asset);
}

#[test]
#[should_panic(expected = "HostError: Error(Contract, #6)")]
fn test_recipient_not_allowed() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, recipient, asset) = make_addresses(&e);
    client.fund(&human, &asset, &100_000);
    client.delegate(
        &human,
        &agent,
        &SpendingLimits {
            max_per_tx: 10_000,
            max_total: 50_000,
            any_recipient: false, // allowlist only
            expires_at: 0,
        },
    );

    // Recipient NOT in allowlist
    client.pay(&human, &agent, &recipient, &1_000, &asset);
}

#[test]
fn test_recipient_allowed_then_pay() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, recipient, asset) = make_addresses(&e);
    client.fund(&human, &asset, &100_000);
    client.delegate(
        &human,
        &agent,
        &SpendingLimits {
            max_per_tx: 10_000,
            max_total: 50_000,
            any_recipient: false,
            expires_at: 0,
        },
    );

    // Add recipient to allowlist
    client.allow_recipient(&human, &agent, &recipient, &10_000);

    // Pay 3_000 (within per-tx limit AND per-recipient cap)
    client.pay(&human, &agent, &recipient, &3_000, &asset);

    assert_eq!(client.balance_of(&human, &asset), 97_000);
    assert_eq!(client.balance_of(&recipient, &asset), 3_000);
    let status = client.delegation_status(&human, &agent);
    assert_eq!(status.total_spent, 3_000);
}

#[test]
fn test_multiple_payments_audit_log() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, recipient, asset) = make_addresses(&e);
    client.fund(&human, &asset, &1_000_000);
    client.delegate(
        &human,
        &agent,
        &SpendingLimits {
            max_per_tx: 100_000,
            max_total: 1_000_000,
            any_recipient: true,
            expires_at: 0,
        },
    );

    // Make 5 payments
    for i in 1..=5 {
        client.pay(&human, &agent, &recipient, &(i * 1_000), &asset);
    }

    let records = client.audit_log(&human, &agent, &0, &10);
    assert_eq!(records.len(), 5);

    // Verify each record
    for i in 0..5 {
        let rec = records.get(i).unwrap();
        assert_eq!(rec.sequence, (i + 1) as u32);
        assert_eq!(rec.amount, (i as u64 + 1) * 1_000);
    }

    // Total spent = 1+2+3+4+5 = 15,000
    let status = client.delegation_status(&human, &agent);
    assert_eq!(status.total_spent, 15_000);
}

#[test]
fn test_set_limits() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, _r, _a) = make_addresses(&e);
    client.delegate(
        &human,
        &agent,
        &SpendingLimits {
            max_per_tx: 5_000,
            max_total: 10_000,
            any_recipient: true,
            expires_at: 0,
        },
    );

    // Raise limits
    client.set_limits(
        &human,
        &agent,
        &SpendingLimits {
            max_per_tx: 50_000,
            max_total: 200_000,
            any_recipient: true,
            expires_at: 0,
        },
    );

    let status = client.delegation_status(&human, &agent);
    assert_eq!(status.limits.max_per_tx, 50_000);
    assert_eq!(status.limits.max_total, 200_000);
}

#[test]
fn test_expired_delegation() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);

    let (human, agent, recipient, asset) = make_addresses(&e);
    client.fund(&human, &asset, &100_000);

    // Expiration in the past (timestamp 1, ledger at 0 by default → set ledger time)
    e.ledger().with_mut(|l| {
        l.timestamp = 1_000;
    });

    client.delegate(
        &human,
        &agent,
        &SpendingLimits {
            max_per_tx: 10_000,
            max_total: 50_000,
            any_recipient: true,
            expires_at: 500, // expired at timestamp 500, we're at 1000
        },
    );

    let result = client.try_pay(&human, &agent, &recipient, &1_000, &asset);
    assert_eq!(result, Err(Ok(Error::DelegationExpired)));
}