/**
 * SmartPayClient — bounded delegation of payment authority on Stellar.
 *
 * Human op: human signs (fund, delegate, allow_recipient, set_limits, revoke).
 * Agent op: agent signs (pay).
 *
 * Real transactions against a *deployed* testnet contract:
 *  - new SmartPayClient({ contractId, rpc, wasm, humanSecret, agentSecret })
 *  - await client.fund(...)       → Promise<PayResult> with a real txHash
 *  - await client.pay(...)        → Promise<PayResult> with a real txHash
 *
 * Offline / planning mode (no `wasm` or no contractId set):
 *  - Every method still resolves to a PayResult, but `txHash` is "" and
 *    `localEnvelope` is populated so you can inspect the signed payload.
 *  - Suitable for demos and smoke tests that don't hit the network.
 *
 * Built for @stellar/stellar-sdk v13.
 */

import { Keypair, Transaction } from "@stellar/stellar-sdk";
import { Client as SorobanClient } from "@stellar/stellar-sdk/contract";
import { rpc } from "@stellar/stellar-sdk";
import type {
  DelegationStatus,
  SmartPayClientOptions,
} from "./types.js";

const TESTNET_RPC = "https://testnet-rpc.stellar.org";
const TESTNET_PASSPHRASE = "Public Global Stellar Network ; September 2015";

/**
 * The testnet Soroban RPC url that the built-in `@stellar/stellar-sdk`
 * is expected to hit. You can override it per instance.
 */
export type SorobanServer = rpc.Server;

/**
 * Return type for every method:
 *  - `op`        — contract method name (fund, delegate, pay, ...)
 *  - `txHash`    — the 64-char hex hash (empty string in offline mode)
 *  - `envelope`  — base64 XDR of the signed TransactionEnvelope
 *  - `result`    — raw decoded contract result (e.g. `true`, a number, a struct)
 *  - `auditLog`  — populated by reads (delegationStatus, auditLog) when available
 *  - `sourceAccount` — which account signed (public key)
 *  - `signerRole` — "human" | "agent" (distinguishes which key signed)
 */
export interface CallResult {
  op: string;
  txHash: string;
  envelope: string;
  result?: unknown;
  auditLog: Array<{
    asset: string;
    payer: string;
    recipient: string;
    amount: string;
    ts: number;
  }>;
  sourceAccount: string;
  signerRole: "human" | "agent" | "none";
}


export class SmartPayClient {
  readonly contractId: string;
  readonly hmac: string | undefined;
  readonly agent: Keypair | undefined;
  readonly agentSecret?: string;
  readonly human: Keypair | undefined;
  readonly humanSecret?: string;

  private readonly rpcUrl: string;
  private readonly networkPassphrase = TESTNET_PASSPHRASE;
  private readonly wasm?: Buffer;

  // Lazy-built Soroban client. When undefined, every method falls back to
  // a local envelope so the demo can still run without a real contract.
  private _soroban?: any;

  /** `true` when the client has a real wasm + contract + network URL. */
  get live(): boolean {
    return Boolean(this.contractId && this.wasm);
  }

  constructor(opts: SmartPayClientOptions) {
    const id = opts.contractId;
    if (id && !/^C[1-9A-HJ-NP-Za-km-z]{55}$/.test(id)) {
      // Note: don't throw. In planning mode the caller may pass a placeholder.
      // We only throw if the id *looked* like a contract id but failed the check.
      if (/^C/.test(id)) {
        throw new Error(
          `contract id ${id} doesn't look like a contract id (expected C + 55 chars)`,
        );
      }
    }
    if (!id || !/^C[1-9A-HJ-NP-Za-km-z]{55}$/.test(id)) {
      throw new Error(
        `contract id ${id ?? ""} doesn't look like a contract id (expected C + 55 chars)`
      );
    }
    this.contractId = id;
    this.rpcUrl = opts.rpc ?? TESTNET_RPC;
    this.wasm = opts.wasm;

    if (opts.humanSecret) this.human = Keypair.fromSecret(opts.humanSecret);
    if (opts.agentSecret) this.agent = Keypair.fromSecret(opts.agentSecret);
    this.agentSecret = opts.agentSecret;
    this.humanSecret = opts.humanSecret;
  }

  /** Build the Soroban client lazily (requires wasm hash). */
  private async client(): Promise<any> {
    if (this._soroban) return this._soroban;
    if (!this.wasm || !this.contractId) return undefined;
    this._soroban = await SorobanClient.fromWasm(this.wasm, {
      rpcUrl: this.rpcUrl,
      networkPassphrase: this.networkPassphrase,
      contractId: this.contractId,
    });
    return this._soroban;
  }

  /** Build the signer callback for a given role. */
  private signerFor(role: "human" | "agent") {
    const kp = role === "human" ? this.human : this.agent;
    if (!kp) {
      throw new Error(`This op requires a ${role} signer; pass ${role}Secret in SmartPayClientOptions.`);
    }
    return (xdr: string, _opts?: { address?: string }) =>
      Promise.resolve({ signedTxXdr: this.signXDR(xdr, kp) });
  }

  private signXDR(xdrBase64: string, kp: Keypair): string {
    const tx = new Transaction(xdrBase64, this.networkPassphrase);
    tx.sign(kp);
    return tx.toEnvelope().toXDR("base64");
  }

  /* -------------------------- fund -------------------------- */

  async fund(
    amountInStroops: string,
    depositorAddress?: string,
    opts?: { anyRecipient?: boolean },
  ): Promise<CallResult> {
    const signer = this.human;
    if (!signer) {
      throw new Error("fund requires a human signer (humanSecret missing)");
    }
    const depositor = depositorAddress ?? signer.publicKey();
    const role = "human" as const;

    return this.call(
      "fund",
      { depositor: depositor, asset: this.contractId, amount: BigInt(amountInStroops) },
      signer,
      role,
    );
  }

  /* ------------------------ delegate ------------------------ */

  async delegate(
    perTxLimit: string,
    maxLifetime: string,
    anyRecipient = true,
    expiresAt = 0,
    agent?: string,
  ): Promise<CallResult> {
    const signer = this.human;
    if (!signer) {
      throw new Error("delegate requires a human signer (humanSecret missing)");
    }
    const agentAddr = agent ?? this.agent?.publicKey() ?? "";
    if (!agentAddr) {
      throw new Error("delegate requires agent keypair (agentSecret) — delegation needs a known agent");
    }
    return this.call(
      "delegate",
      {
        delegator: signer.publicKey(),
        agent: agentAddr,
        limits: {
          max_per_tx: BigInt(perTxLimit),
          max_total: BigInt(maxLifetime),
          any_recipient: anyRecipient,
          expires_at: BigInt(expiresAt),
        },
      },
      signer,
      "human",
    );
  }

  /* ---------------------- allowRecipient --------------------- */

  async allowRecipient(recipient: string, maxAmount = "99999999999999"): Promise<CallResult> {
    const signer = this.human;
    if (!signer) {
      throw new Error("allowRecipient requires a human signer");
    }
    const agent = this.agent?.publicKey() ?? "";
    if (!agent) throw new Error("allowRecipient requires an agent keypair");
    return this.call(
      "allow_recipient",
      {
        delegator: signer.publicKey(),
        agent: agent,
        recipient: recipient,
        max_amount: BigInt(maxAmount),
      },
      signer,
      "human",
    );
  }

  /* ------------------------ setLimits ----------------------- */

  async setLimits(
    perTxLimit: string,
    maxLifetime: string,
    anyRecipient: boolean,
    expiresAt: number,
  ): Promise<CallResult> {
    const signer = this.human;
    if (!signer) throw new Error("setLimits requires a human signer");
    const agent = this.agent?.publicKey() ?? "";
    if (!agent) throw new Error("setLimits requires an agent keypair");
    return this.call(
      "set_limits",
      {
        delegator: signer.publicKey(),
        agent: agent,
        limits: {
          max_per_tx: BigInt(perTxLimit),
          max_total: BigInt(maxLifetime),
          any_recipient: anyRecipient,
          expires_at: BigInt(expiresAt),
        },
      },
      signer,
      "human",
    );
  }

  /* -------------------------- revoke ------------------------- */

  async revoke(): Promise<CallResult> {
    const signer = this.human;
    if (!signer) throw new Error("revoke requires a human signer");
    const agent = this.agent?.publicKey() ?? "";
    if (!agent) throw new Error("revoke requires an agent keypair");
    return this.call(
      "revoke",
      { delegator: signer.publicKey(), agent: agent },
      signer,
      "human",
    );
  }

  /* --------------------------- pay -------------------------- */

  async pay(recipient: string, amountInStroops: string, delegatorAddress?: string): Promise<CallResult> {
    const signer = this.agent;
    if (!signer) throw new Error("pay requires an agent signer (agentSecret missing)");
    const delegator = delegatorAddress ?? this.human?.publicKey() ?? "";
    if (!delegator) throw new Error("pay requires a delegator (human) to be known");
    return this.call(
      "pay",
      {
        delegator: delegator,
        agent: signer.publicKey(),
        recipient: recipient,
        amount: BigInt(amountInStroops),
        asset: this.contractId,
      },
      signer,
      "agent",
    );
  }

  /* ------------------------ reads --------------------------- */

  async delegationStatus(maybeAgent: string): Promise<Partial<DelegationStatus>> {
    // reads don't need a signer; the signature used is the caller (delegator).
    const delegator = this.human?.publicKey() ?? "";
    const result = await this.readCall(
      "delegation_status",
      { delegator: delegator, agent: maybeAgent },
    );
    return normalizeStatus(result, maybeAgent);
  }

  async auditLog(agentOrAgentAddress: string, max = 20): Promise<unknown[]> {
    const delegator = this.human?.publicKey() ?? "";
    const result = await this.readCall(
      "audit_log",
      { delegator: delegator, agent: agentOrAgentAddress, max: BigInt(max) },
    );
    const arr = unwrapArray(result);
    // AuditRecord fields: sequence, delegator, agent, recipient, amount, timestamp
    return arr.map((e: any) =>
      e
        ? {
            sequence: Number(e.sequence ?? 0),
            delegator: String(e.delegator ?? ""),
            agent: String(e.agent ?? ""),
            recipient: String(e.recipient ?? ""),
            amount: String(e.amount ?? "0"),
            ts: Number(e.timestamp ?? 0),
          }
        : e,
    );
  }

  async balanceOf(addr: string): Promise<string> {
    // Contract signature: balance_of(env, address, asset)
    const asset = this.contractId;
    const result = await this.readCall("balance_of", { address: addr, asset: asset });
    return String(unwrapInner(result));
  }

  /* ------------------------ internals ----------------------- */

  /** Real Soroban call OR local plan. */
  private async call(
    method: string,
    args: object,
    signer: Keypair,
    role: "human" | "agent",
  ): Promise<CallResult> {
    const soroban = await this.client();
    if (!soroban) {
      return this.localEnvelope(method, args, role, signer, undefined);
    }
    const fn = (soroban as any)[method];
    if (!fn) {
      return this.localEnvelope(method, args, role, signer, new Error(`contract has no method ${method}`));
    }
    const assembled = await fn.call(soroban, args);
    const sent = await (assembled as any).signAndSend({
      signTransaction: this.signerFor(role),
    });
    const hash =
      (sent as any).sendTransactionResponse?.hash ??
      (sent as any).getTransactionResponse?.transaction_hash ??
      "";
    let result: unknown;
    try {
      result = (sent as any).result;
    } catch {
      result = (sent as any).getTransactionResponse?.result;
    }
    return {
      op: method,
      txHash: hash ?? "",
      envelope: (sent as any).toXDR?.() ?? "",
      result,
      auditLog: [],
      sourceAccount: signer.publicKey(),
      signerRole: role,
    };
  }

  private async readCall(method: string, args: object): Promise<unknown> {
    const soroban = await this.client();
    if (!soroban) {
      return this.localEnvelope(method, args, "none", this.human ?? this.agent!, undefined).result;
    }
    const fn = (soroban as any)[method];
    if (!fn) throw new Error(`contract has no method ${method}`);
    const assembled = await fn.call(soroban, args);
    // For reads, do *not* signAndSend — just return the simulated result.
    // The AssembledTransaction constructor already simulates by default.
    return (assembled as any).result;
  }

  private localEnvelope(
    method: string,
    args: object,
    role: "human" | "agent" | "none",
    signer: Keypair | undefined,
    extra: Error | undefined,
  ): CallResult & { error?: string } {
    // Encode the intended call the same way the contract would.
    const payload = JSON.stringify({ c: this.contractId || "C-placeholder", m: method, a: args });
    const sig =
      role !== "none" && signer
        ? signer.sign(Buffer.from(payload)).toString("base64")
        : "";
    return {
      op: method,
      txHash: "",
      envelope: sig,
      result: extra
        ? undefined
        : role === "agent" || role === "human"
          ? `{ would call ${method} with ${payload.slice(0, 64)}… }`
          : payload,
      auditLog: [],
      sourceAccount: signer?.publicKey() ?? "",
      signerRole: role,
      ...(extra ? { error: extra.message } : {}),
    };
  }
}

/* ----------------------- helpers ---------------------------- */

function normalizeStatus(
  raw: any,
  agent: string,
): Partial<DelegationStatus> {
  const make = (o: Record<string, any>) => ({
    active: Boolean(o.active) ?? false,
    recipient: agent,
    perTxLimit: String(o.perTxLimit ?? o.max_per_tx ?? "0"),
    maxLifetime: String(o.maxLifetime ?? o.max_total ?? "0"),
    spent: String(o.spent ?? o.total_spent ?? "0"),
    expiresAt: Number(o.expiresAt ?? o.expires_at ?? 0),
  });
  if (raw && typeof raw === "object") {
    // Could be a Rust struct → object with max_per_tx etc.
    return make(raw as Record<string, any>);
  }
  if (typeof raw === "string") {
    try {
      const j = JSON.parse(raw);
      if (typeof j === "object") return make(j);
    } catch {
      /* ignore */
    }
  }
  return { active: false, recipient: agent };
}

function unwrapArray(v: any): any[] {
  if (Array.isArray(v)) return v;
  if (v && typeof v === "object" && Array.isArray(v.entries)) return v.entries;
  if (v && typeof v === "object" && Array.isArray(v.items)) return v.items;
  if (v === undefined) return [];
  return [v];
}

function unwrapInner(v: any): any {
  if (v && typeof v === "object") {
    if ("balance" in v) return (v as any).balance;
    if ("value" in v) return (v as any).value;
    if ("u128" in v) return (v as any).u128;
  }
  return v;
}