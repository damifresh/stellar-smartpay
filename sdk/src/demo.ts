/**
 * End-to-end demo: human funds, allows, caps; agent pays within and over caps;
 * human revokes; final status + audit log.
 *
 * Run: npm run demo
 *     (set SMARTPAY_CONTRACT_ID, HUMAN_SECRET, AGENT_SECRET, RPC to go live)
 *
 * With no env vars set it prints the plan only — safe to run anywhere,
 * it never writes to disk or talks to the network in that mode.
 */

import { SmartPayClient } from "./index.js";

const CONTRACT = process.env.SMARTPAY_CONTRACT_ID ?? "";
const HUMAN = process.env.HUMAN_SECRET ?? "";
const AGENT = process.env.AGENT_SECRET ?? "";

function live(): boolean {
  return !!CONTRACT && !!HUMAN && !!AGENT;
}

function step(n: string, ...rest: unknown[]) {
  console.log(`\n[${n}]`, ...rest);
}

async function run() {
  const c = new SmartPayClient({
    contractId: CONTRACT || "C" + "A".repeat(55),
    humanSecret: HUMAN || undefined,
    agentSecret: AGENT || undefined,
  });

  step("plan", "SmartPay lifecycle (7 steps):");
  step("plan 1", "human.fund(100 XLM)");
  step("plan 2", "human.delegate(10 XLM/tx, 100 XLM total, no expiry)");
  step("plan 3", "agent.pay(recipient, 5 XLM)  — expected success");
  step("plan 4", "agent.pay(recipient, 20 XLM) — expected REJECTED (per-tx cap)");
  step("plan 5", "human.revoke(agent)");
  step("plan 6", "delegation_status(human, agent)");
  step("plan 7", "audit_log(human, agent, 0, 10)");

  if (!live()) {
    console.log(
      "\n[demo] Plan only. To run against testnet, set SMARTPAY_CONTRACT_ID,",
      "HUMAN_SECRET, AGENT_SECRET (and optionally RPC, default testnet-rpc.stellar.org) and re-run.",
    );
    return;
  }

  step("1 fund(100_000_000)", await c.fund("100000000"));
  step("2 delegate", await c.delegate("10000000", "100000000", true, 0));
  step("3 pay 5 XLM", await c.pay(c.agent!.publicKey(), "5000000"));
  try {
    step("4 pay 20 XLM (should fail)", await c.pay(c.agent!.publicKey(), "20000000"));
  } catch (e) {
    step("4 pay 20 XLM (rejected, as expected)", String(e).slice(0, 120));
  }
  step("5 revoke", await c.revoke());
  step("6 status", await c.delegationStatus(c.agent!.publicKey()));
  step("7 audit log", await c.auditLog(c.agent!.publicKey(), 10));

  console.log(`\n[demo] done. Explorer: https://explorer.stellar.org/testnet/contract/${CONTRACT}`);
}

run().catch((e) => {
  console.error("\n[demo] failed:", e);
  console.error("        (if 'contract not found', deploy first: cd .. && ./deploy.sh)");
  process.exit(1);
});