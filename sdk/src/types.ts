/**
 * SmartPay client types.
 *
 * `SmartPaySpec` is intentionally the *generated* spec shape — after
 * `stellar contract build`, the CLI emits a JSON spec file next to the wasm
 * that the SDK loads here. The interface follows the real Soroban spec
 * vocabulary so swapping the shim for the real binding is a drop-in.
 */

export type AssetMarker =
  | { kind: "native" }
  | { kind: "credit"; code: string; issuer: string };

export interface SmartPaySpec {
  version: number;
  contractName: string;
  functions: SmartPayFunctionSpec[];
}

export interface SmartPayFunctionSpec {
  name: string;
  inputs: SmartPayArgSpec[];
  outputs: SmartPayArgSpec[];
}

export interface SmartPayArgSpec {
  name: string;
  type:
    | "address"
    | "asset"
    | "u128"
    | "u64"
    | "u32"
    | "bool"
    | "symbol"
    | "option<address>"
    | "error";
  doc?: string;
}

export interface DelegationStatus {
  active: boolean;
  recipient: string;
  perTxLimit: string;
  maxLifetime: string;
  spent: string;
  expiresAt: number;
}

export interface PayResult {
  op: string;
  txHash: string;
  envelope: string;
  auditLog: Array<{
    asset: string;
    payer: string;
    recipient: string;
    amount: string;
    ts: number;
  }>;
  /** Which account signed this op (human or agent key). */
  sourceAccount?: string;
  /** Human or agent role. */
  signerRole?: "human" | "agent" | "none";
}

export interface SmartPayClientOptions {
  contractId: string;
  rpc?: string;
  humanSecret?: string;
  agentSecret?: string;
  /** The compiled contract .wasm (required for live network calls). */
  wasm?: Buffer;
}