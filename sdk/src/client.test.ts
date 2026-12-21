/**
 * Unit tests for the SDK surface. We can't hit a real Soroban RPC in unit
 * tests, so the tests are about the SDK's *shape* — the signer split, the
 * spec validation, and the fail-fast behaviours (a bad contract id is rejected
 * at construction, a missing signer is rejected at the right method, etc).
 *
 * Anything that requires a live network is covered by the end-to-end demo
 * (npm run demo) and by the contract's own 10 Rust integration tests.
 */
import { describe, expect, it } from "vitest";
import { SmartPayClient } from "./client";
import { Keypair } from "@stellar/stellar-sdk";

// A real contract id: 56 chars, leading C.
const VALID_ID = "C" + "A".repeat(55);

describe("SmartPayClient constructor", () => {
  it("rejects a missing contract id", () => {
    expect(
      () => new SmartPayClient({ contractId: "" }),
    ).toThrow(/contract id/);
  });

  it("rejects a 55-char id (too short)", () => {
    expect(
      () => new SmartPayClient({ contractId: "C" + "A".repeat(54) }),
    ).toThrow(/contract id/);
  });

  it("rejects an account key passed as a contract id", () => {
    // A real Stellar account key starts with G…
    expect(
      () =>
        new SmartPayClient({
          contractId: "G" + "A".repeat(55),
        }),
    ).toThrow(/contract id/);
  });

  it("accepts a valid C-id", () => {
    expect(() => new SmartPayClient({ contractId: VALID_ID })).not.toThrow();
  });

  it("exposes human and agent signers when provided", () => {
    // Keypair from a deterministic random seed — not a real key, just to
    // test the shape. We don't use these to sign anything.
    const seed = Buffer.from("smartpay-test-seed-human-0000".padEnd(32, "0"));
    const k1 = Keypair.fromRawEd25519Seed(seed);
    const k2 = Keypair.fromRawEd25519Seed(
      Buffer.from("smartpay-test-seed-agent-0000 ".padEnd(32, "0")),
    );
    const client = new SmartPayClient({
      contractId: VALID_ID,
      humanSecret: k1.secret(),
      agentSecret: k2.secret(),
    });
    expect(client.human).toBeDefined();
    expect(client.agent).toBeDefined();
    expect(client.human!.publicKey()).not.toEqual(client.agent!.publicKey());
  });
});

describe("signer split", () => {
  it("rejects fund() with no humanSecret", async () => {
    const client = new SmartPayClient({ contractId: VALID_ID });
    await expect(client.fund("1000")).rejects.toThrow(/human/);
  });

  it("rejects pay() with no agentSecret", async () => {
    const client = new SmartPayClient({ contractId: VALID_ID });
    await expect(client.pay("G" + "A".repeat(55), "1000")).rejects.toThrow(
      /agent/,
    );
  });

  it("rejects allowance policy ops with no humanSecret", async () => {
    const client = new SmartPayClient({ contractId: VALID_ID });
    await expect(
      client.allowRecipient("G" + "A".repeat(55)),
    ).rejects.toThrow(/human/);
  });

  it("enforces the split: different account = different signer", () => {
    const seedA = Buffer.from("hum-a-00000000000000000000000000000000000").subarray(0, 32);
    const seedB = Buffer.from("age-b-00000000000000000000000000000000000").subarray(0, 32);
    const k1 = Keypair.fromRawEd25519Seed(seedA);
    const k2 = Keypair.fromRawEd25519Seed(seedB);
    const client = new SmartPayClient({
      contractId: VALID_ID,
      humanSecret: k1.secret(),
      agentSecret: k2.secret(),
    });
    expect(client.human!.publicKey()).not.toEqual(client.agent!.publicKey());
  });
});