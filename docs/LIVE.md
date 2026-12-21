# SmartPay — Live on Stellar testnet

- **Contract ID:** `CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B`
- **Explorer:** https://lab.stellar.org/r/testnet/contract/CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B
- **RPC:** https://soroban-testnet.stellar.org
- **Run timestamp:** 2026-12-21 ~18:30 UTC
- **Human (delegator):** `GAOITYDYEPXBY352XW5YE3QBUS3QTJAMQDPM6S7JASOYLGIVZK6Z4CVE`
- **Agent:** `GAQX5QUQIZFCG7KBY3CCR5QMSGDOT44KBG22GUOL6JVAAYBEXVMVMLOV`
- **Asset (internal ledger):** `CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B` (contract self-id)
- **Wasm sha256:** `2fcb6e27f6c527e2e9c5d9fdd98fbd684f1ab4084aae2b98dda2381214ea65ef`
- **Wasm path:** `contract/target/wasm32v1-none/release/smartpay.wasm`

## Evidence

| Step | Tx Hash | Result |
|---|---|---|
| Deploy (install) | `9a1e8d0702ce791dba849a98ed6d4fb6e919e9b1370ec2d5f0062ecea3911a7f` | ✅ success |
| Deploy (instantiate) | `36b69424476cc953b1ca3cb7e4baeada7487b2b3bf5855e44ebd5efd97012a44` | ✅ success |
| Fund (1e9 stroops) | `1905e5f9c1ef089b0e3edd202e47d04851fd66d2238657adcdfa955b679dd5cc` | ✅ success |
| Delegate (per_tx=100000, total=1000000) | `4932788631e9fd07936d8b2b756624ae416a8a2f5b9a5959cd9b878efc716573` | ✅ success |
| Allow recipient (agent, cap=1000000) | `72f20b8b46e3a2607b34a40bc9af4a4353c44a58e46f469f59dca5be35908d69` | ✅ success |
| Pay (ok, 50000) | `04546081a4f80b192e5535c56d3794ae68190f3a82454e287e5214aadc9497cf` | ✅ success |
| Pay (rejected, 200000 > per_tx) | `Error(Contract, #4)` — ExceedsPerTxLimit | ✅ correctly rejected at simulation |
| Revoke | `005a22891fc183e27955d824c67b747df78cb5834dfb6fa40f585b42f71e6d94` | ✅ success |
| Pay (post-revoke, 1000) | `Error(Contract, #2)` — DelegationInactive | ✅ correctly rejected at simulation |

## Read-only snapshot (after revoke)

### audit_log(offset=0, limit=10)

```json
[
  {
    "agent":      "GAQX5QUQIZFCG7KBY3CCR5QMSGDOT44KBG22GUOL6JVAAYBEXVMVMLOV",
    "amount":     50000,
    "delegator":  "GAOITYDYEPXBY352XW5YE3QBUS3QTJAMQDPM6S7JASOYLGIVZK6Z4CVE",
    "recipient":  "GAQX5QUQIZFCG7KBY3CCR5QMSGDOT44KBG22GUOL6JVAAYBEXVMVMLOV",
    "sequence":   1,
    "timestamp":  1797873517
  }
]
```

**One record, exactly matching the one successful pay.** This is the on-chain
proof that the `audit_log()` off-by-one fix (commit `60337db`, records are stored
at 1-based sequence keys and the read loop now starts at 1) is live. The earlier
builds (contract #1 `CBZE…AK`, contract #2 `CDFT…DI5`) returned `[]` for the same
call; contract #3 returns the record.

### delegation_status(delegator, agent)

```json
{"active":false,"created_at":1797873492,"limits":{"any_recipient":false,"expires_at":0,"max_per_tx":100000,"max_total":1000000},"total_spent":50000}
```

- `active: false` — revoked ✅
- `total_spent: 50000` — exactly the one successful pay ✅

### balance_of(human, asset=contract-id)

```
999950000   (= 1e9 − 50000, the one successful pay)
```

## Tx explorer links

- Deploy (install): https://stellar.expert/explorer/testnet/tx/9a1e8d0702ce791dba849a98ed6d4fb6e919e9b1370ec2d5f0062ecea3911a7f
- Deploy (instantiate): https://stellar.expert/explorer/testnet/tx/36b69424476cc953b1ca3cb7e4baeada7487b2b3bf5855e44ebd5efd97012a44
- Fund: https://stellar.expert/explorer/testnet/tx/1905e5f9c1ef089b0e3edd202e47d04851fd66d2238657adcdfa955b679dd5cc
- Delegate: https://stellar.expert/explorer/testnet/tx/4932788631e9fd07936d8b2b756624ae416a8a2f5b9a5959cd9b878efc716573
- Allow: https://stellar.expert/explorer/testnet/tx/72f20b8b46e3a2607b34a40bc9af4a4353c44a58e46f469f59dca5be35908d69
- Pay ok: https://stellar.expert/explorer/testnet/tx/04546081a4f80b192e5535c56d3794ae68190f3a82454e287e5214aadc9497cf
- Revoke: https://stellar.expert/explorer/testnet/tx/005a22891fc183e27955d824c67b747df78cb5834dfb6fa40f585b42f71e6d94

## Reproduce

```bash
#!/usr/bin/env bash
# SmartPay — read-only re-verification of the live evidence above.
# Requires: stellar-cli (v30) and STELLAR_NETWORK_PASSPHRASE env var.
set -euo pipefail
export STELLAR_NETWORK_PASSPHRASE="Test SDF Network ; September 2015"
RPC="https://soroban-testnet.stellar.org"
CID="CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B"
HUMAN="GAOITYDYEPXBY352XW5YE3QBUS3QTJAMQDPM6S7JASOYLGIVZK6Z4CVE"
AGENT="GAQX5QUQIZFCG7KBY3CCR5QMSGDOT44KBG22GUOL6JVAAYBEXVMVMLOV"
# Any funded secret key will do — these calls are read-only views.
SECRET="$1"   # pass a testnet secret key as $1

stellar contract invoke --contract-id "$CID" --source "$SECRET" -n testnet \
  --rpc-url "$RPC" --send=no \
  -- audit_log --delegator "$HUMAN" --agent "$AGENT" --offset 0 --limit 10

stellar contract invoke --contract-id "$CID" --source "$SECRET" -n testnet \
  --rpc-url "$RPC" --send=no \
  -- delegation_status --delegator "$HUMAN" --agent "$AGENT"

stellar contract invoke --contract-id "$CID" --source "$SECRET" -n testnet \
  --rpc-url "$RPC" --send=no \
  -- balance_of --address "$HUMAN" --asset "$CID"
```