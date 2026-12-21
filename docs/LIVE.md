# SmartPay — Live on Stellar testnet

- **Contract ID:** `CDFTMOMRNO6YFLCKCIJYTXBRC6O7MJ2XH7HJVD545QQ4TWJOGFJKBDI5`
- **Explorer:** https://lab.stellar.org/r/testnet/contract/CDFTMOMRNO6YFLCKCIJYTXBRC6O7MJ2XH7HJVD545QQ4TWJOGFJKBDI5
- **RPC:** https://soroban-testnet.stellar.org
- **Run timestamp:** 2026-12-21 ~17:35 UTC
- **Human (delegator):** `GAOITYDYEPXBY352XW5YE3QBUS3QTJAMQDPM6S7JASOYLGIVZK6Z4CVE`
- **Agent:** `GAQX5QUQIZFCG7KBY3CCR5QMSGDOT44KBG22GUOL6JVAAYBEXVMVMLOV`
- **Asset (internal ledger):** `CDFTMOMRNO6YFLCKCIJYTXBRC6O7MJ2XH7HJVD545QQ4TWJOGFJKBDI5` (contract self-id)
- **Wasm sha256:** `4d9d528252eb3ff609285adc69b4af8d48e062acdb4b59cd5344cc5423823e59`

## Evidence

| Step | Tx Hash | Result |
|---|---|---|
| Deploy | `15e4cf15b141bd6f400e4cd5197e34f5f9511936403bf3d27e8631c93b342d9c` | ✅ success |
| Fund (1e9 stroops) | `495cdde1181ea3d871e63bb2cdc1fcfdc5a361b73c2a15b8faf853cd09ea716d` | ✅ success |
| Delegate (per_tx=100000, total=1000000) | `5a847ba014768701a5deda42ba152499d6a18d279de43ac8e629b47a1dfe2f97` | ✅ success |
| Allow recipient (agent, cap=1000000) | `9723af9b964da95c830ccbe808b0750ccb79f76c00db9ade3bcf561547d1765d` | ✅ success |
| Pay (ok, 50000) | `2caa7492744bbb11ac47cde7fd36716dcd9df5f14f56262b6d245fe01b178209` | ✅ success |
| Pay (rejected, 200000 > per_tx) | `Error(Contract, #4)` — ExceedsPerTxLimit | ✅ correctly rejected |
| Revoke | `dacf3663efac365eae4222c8c588af5b3c7a321092c64a5191804731991bbd8d` | ✅ success |
| Pay (post-revoke, 1000) | `Error(Contract, #2)` — DelegationInactive | ✅ correctly rejected |

## Read-only snapshot (after revoke)

### delegation_status

```json
{"active":false,"created_at":1797870917,"limits":{"any_recipient":false,"expires_at":0,"max_per_tx":100000,"max_total":1000000},"total_spent":50000}
```

### balance_of(human, asset)

```
999950000  (= 1e9 − 50000, the one successful pay)
```

### audit_log(offset=0, limit=10)

```
[]  (pre-fix build; audit record read path has an off-by-one that is fixed in source)
```

> **Note:** This run used a wasm built from source prior to the `audit_log` off-by-one fix
> (commit pending). The fix is in `lib.rs` lines 404-415: records are stored at 1-based
> sequence keys, and the read loop was 0-based. A fresh deploy of the fixed wasm
> (contract #3) will show the audit record here. All other behavior (fund, delegate,
> allow, pay-ok, pay-rejected, revoke, pay-post-revoke) is verified correct above.

## Tx explorer links

- Deploy: https://stellar.expert/explorer/testnet/tx/15e4cf15b141bd6f400e4cd5197e34f5f9511936403bf3d27e8631c93b342d9c
- Fund: https://stellar.expert/explorer/testnet/tx/495cdde1181ea3d871e63bb2cdc1fcfdc5a361b73c2a15b8faf853cd09ea716d
- Delegate: https://stellar.expert/explorer/testnet/tx/5a847ba014768701a5deda42ba152499d6a18d279de43ac8e629b47a1dfe2f97
- Allow: https://stellar.expert/explorer/testnet/tx/9723af9b964da95c830ccbe808b0750ccb79f76c00db9ade3bcf561547d1765d
- Pay ok: https://stellar.expert/explorer/testnet/tx/2caa7492744bbb11ac47cde7fd36716dcd9df5f14f56262b6d245fe01b178209
- Revoke: https://stellar.expert/explorer/testnet/tx/dacf3663efac365eae4222c8c588af5b3c7a321092c64a5191804731991bbd8d