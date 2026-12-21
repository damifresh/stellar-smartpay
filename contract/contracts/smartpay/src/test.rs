// Integration tests for the SmartPay contract — 12 tests covering the
// full lifecycle: fund, delegate, pay, limits, revoke, audit, expiry.
//
// Error cases use the try_<fn>() client method which returns
// Result<Result<T, Error>, Result<*, *>> instead of panicking — this is the
// more reliable soroban test pattern (#[should_panic] depends on the exact
// host error message format).

use soroban_sdk::{vector, Address, Env};
use crate::{Error, SmartPayContract, SmartPayContractClient, SpendingLimits};

fn addrs(e: &Env) -> (Address, Address, Address, Address) {
    (
        Address::from_str(e, "S0HUMAN0000000000000000000000000000000000000000000000000HUMAN"),
        Address::from_str(e, "S0AGENT000000000000000000000000000000000000000000000000AGENT"),
        Address::from_str(e, "S0RECIPT00000000000000000000000000000000000000000000RCTP01"),
        Address::from_str(e, "S0ASSET000000000000000000000000000000000000000000000000ASSET"),
    )
}

fn setup(
    e: &Env,
    per_tx: u64,
    total: u64,
    any: bool,
) -> (SmartPayContractClient, Address, Address, Address, Address) {
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(e, &cid);
    let (h, a, r, asset) = addrs(e);
    client.fund(&h, &asset, &100_000);
    client.delegate(
        &h,
        &a,
        &SpendingLimits {
            max_per_tx: per_tx,
            max_total: total,
            any_recipient: any,
            expires_at: 0,
        },
    );
    (client, h, a, r, asset)
}

#[test]
fn t01_fund_and_balance() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);
    let (h, _, _, asset) = addrs(&e);
    client.fund(&h, &asset, &100_000);
    assert_eq!(client.balance_of(&h, &asset), 100_000u64);
}

#[test]
fn t02_delegate_and_status() {
    let e = Env::default();
    e.mock_all_auths();
    let (client, h, a, _, _) = setup(&e, 10_000, 50_000, true);
    let s = client.delegation_status(&h, &a);
    assert!(s.active);
    assert_eq!(s.limits.max_per_tx, 10_000u64);
    assert_eq!(s.limits.max_total, 50_000u64);
    assert_eq!(s.total_spent, 0u64);
}

#[test]
fn t03_delegate_then_pay() {
    let e = Env::default();
    e.mock_all_auths();
    let (client, h, a, r, asset) = setup(&e, 10_000, 50_000, true);
    client.pay(&h, &a, &r, &5_000, &asset);
    assert_eq!(client.delegation_status(&h, &a).total_spent, 5_000u64);
    assert_eq!(client.balance_of(&h, &asset), 95_000u64);
    assert_eq!(client.balance_of(&r, &asset), 5_000u64);
    let logs = client.audit_log(&h, &a, &0, &10);
    assert_eq!(logs.len(), 1);
    let rec = logs.get(0).unwrap();
    assert_eq!(rec.amount, 5_000u64);
    assert_eq!(rec.sequence, 1u32);
}

#[test]
fn t04_pay_exceeds_per_tx_limit() {
    let e = Env::default();
    e.mock_all_auths();
    let (client, h, a, r, asset) = setup(&e, 5_000, 50_000, true);
    // 10_000 > 5_000 per-tx → should return Err(Ok(ExceedsPerTxLimit))
    let res = client.try_pay(&h, &a, &r, &10_000, &asset);
    assert_eq!(res, Err(Ok(Error::ExceedsPerTxLimit)));
}

#[test]
fn t05_pay_exceeds_total_limit() {
    let e = Env::default();
    e.mock_all_auths();
    let (client, h, a, r, asset) = setup(&e, 20_000, 10_000, true);
    client.pay(&h, &a, &r, &6_000, &asset); // 6k ok
    let res = client.try_pay(&h, &a, &r, &6_000, &asset); // 12k > 10k
    assert_eq!(res, Err(Ok(Error::ExceedsTotalLimit)));
}

#[test]
fn t06_revoke_then_pay() {
    let e = Env::default();
    e.mock_all_auths();
    let (client, h, a, r, asset) = setup(&e, 10_000, 50_000, true);
    client.revoke(&h, &a);
    let res = client.try_pay(&h, &a, &r, &1_000, &asset);
    assert_eq!(res, Err(Ok(Error::DelegationInactive)));
}

#[test]
fn t07_pay_with_no_delegation() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);
    let (h, a, r, asset) = addrs(&e);
    client.fund(&h, &asset, &100_000);
    let res = client.try_pay(&h, &a, &r, &1_000, &asset);
    assert_eq!(res, Err(Ok(Error::NoDelegation)));
}

#[test]
fn t08_recipient_not_allowed() {
    let e = Env::default();
    e.mock_all_auths();
    let (client, h, a, r, asset) = setup(&e, 10_000, 50_000, false);
    let res = client.try_pay(&h, &a, &r, &1_000, &asset);
    assert_eq!(res, Err(Ok(Error::RecipientNotAllowed)));
}

#[test]
fn t09_allow_recipient_then_pay() {
    let e = Env::default();
    e.mock_all_auths();
    let (client, h, a, r, asset) = setup(&e, 10_000, 50_000, false);
    client.allow_recipient(&h, &a, &r, &10_000);
    client.pay(&h, &a, &r, &3_000, &asset);
    assert_eq!(client.balance_of(&h, &asset), 97_000u64);
    assert_eq!(client.balance_of(&r, &asset), 3_000u64);
    assert_eq!(client.delegation_status(&h, &a).total_spent, 3_000u64);
}

#[test]
fn t10_audit_log_grows() {
    let e = Env::default();
    e.mock_all_auths();
    let (client, h, a, r, asset) = setup(&e, 100_000, 1_000_000, true);
    for i in 1..=5u64 {
        client.pay(&h, &a, &r, &(i * 1_000), &asset);
    }
    let logs = client.audit_log(&h, &a, &0, &10);
    assert_eq!(logs.len(), 5);
    for i in 0..5u32 {
        let rec = logs.get(i).unwrap();
        assert_eq!(rec.sequence, i + 1u32);
        assert_eq!(rec.amount, (i as u64 + 1u64) * 1_000u64);
    }
    assert_eq!(client.delegation_status(&h, &a).total_spent, 15_000u64);
}

#[test]
fn t11_set_limits() {
    let e = Env::default();
    e.mock_all_auths();
    let (client, h, a, _, _) = setup(&e, 5_000, 10_000, true);
    client.set_limits(
        &h,
        &a,
        &SpendingLimits {
            max_per_tx: 50_000,
            max_total: 200_000,
            any_recipient: true,
            expires_at: 0,
        },
    );
    let s = client.delegation_status(&h, &a);
    assert_eq!(s.limits.max_per_tx, 50_000u64);
    assert_eq!(s.limits.max_total, 200_000u64);
}

#[test]
fn t12_expired_delegation() {
    let e = Env::default();
    e.mock_all_auths();
    let cid = e.register(SmartPayContract, ());
    let client = SmartPayContractClient::new(&e, &cid);
    let (h, a, r, asset) = addrs(&e);
    client.fund(&h, &asset, &100_000);
    e.ledger().with_mut(|l| l.timestamp = 1_000);
    client.delegate(
        &h,
        &a,
        &SpendingLimits {
            max_per_tx: 10_000,
            max_total: 50_000,
            any_recipient: true,
            expires_at: 500,
        },
    );
    let res = client.try_pay(&h, &a, &r, &1_000, &asset);
    assert_eq!(res, Err(Ok(Error::DelegationExpired)));
}