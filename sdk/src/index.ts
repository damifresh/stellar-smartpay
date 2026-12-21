/**
 * @smartpay/sdk — public surface.
 */

export { SmartPayClient } from "./client.js";
export type {
  AssetMarker,
  DelegationStatus,
  PayResult,
  SmartPayClientOptions,
  SmartPaySpec,
} from "./types.js";

// Re-export the most common Stellar SDK names so a demo can import from one
// place (the happy path is `new SmartPayClient({...})` and you're done).
export { Keypair, Asset, Networks, Transaction, Operation, Account, Contract } from "@stellar/stellar-sdk";