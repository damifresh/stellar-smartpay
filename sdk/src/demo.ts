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

  step("plan", "SmartPay lifecycle (demo):");
  step("plan 1", "human.fund(100 XLM)");
  step("plan 2", "human.allowRecipient(agent)");
  step("plan 3", "human.setLimits(10 XLM per tx, 100 XLM lifetime, 1h)");
  step("plan 4", "agent.pay(5 XLM)            — expected success");
  step("plan 5", "agent.pay(20 XLM)           — expected REJECTED (per-tx cap)");
  step("plan 6", "human.revoke(agent)");
  step("plan 7", "delegation_status(agent)");
  step("plan 8", "audit_log(agent, 10)");

  if (!live()) {
    console.log(
      "\n[demo] Plan only. To run against testnet, set SMARTPAY_CONTRACT_ID,",
      "HUMAN_SECRET, AGENT_SECRET (and optionally RPC, default testnet-rpc.stellar.org) and re-run.",
    );
    return;
  }

  step("1 fund(100_000_000)", await c.fund("100000000"));
  step("2 allowRecipient", await c.allowRecipient(c.agent!.publicKey()));
  step("3 setLimits", await c.setLimits(c.agent!.publicKey(), "10000000", "100000000", 3600));
  step("4 pay 5 XLM", await c.pay(c.agent!.publicKey(), "5000000"));
  try {
    step("5 pay 20 XLM (should fail)", await c.pay(c.agent!.publicKey(), "20000000"));
  } catch (e) {
    step("5 pay 20 XLM (rejected, as expected)", String(e).slice(0, 120));
  }
  step("6 revoke", await c.revoke(c.agent!.publicKey()));
  step("7 status", await c.delegationStatus(c.agent!.publicKey()));
  step("8 audit log", await c.auditLog(c.agent!.publicKey(), 10));

  console.log(`\n[demo] done. Explorer: https://explorer.stellar.org/testnet/contract/${CONTRACT}`);
}

run().catch((e) => {
  console.error("\n[demo] failed:", e);
  console.error("        (if 'contract not found', deploy first: cd .. && ./deploy.sh)");
  process.exit(1);
});