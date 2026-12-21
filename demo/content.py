"""SmartPay demo — narration + on-chain content (single source of truth).

Narration is the voice-over (en-US-BrianNeural). Each slide's narration drives
the slide's duration. All tx hashes / contract id / wasm sha256 are the REAL
deployed values — verified on Stellar testnet.
"""
import pathlib

CONTRACT = "CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B"
WASM_SHA = "2fcb6e27f6c527e2e9c5d9fdd98fbd684f1ab4084aae2b98dda2381214ea65ef"
HUMAN = "GAOITYDYEPXBY352XW5YE3QBUS3QTJAMQDPM6S7JASOYLGIVZK6Z4CVE"
AGENT = "GAQX5QUQIZFCG7KBY3CCR5QMSGDOT44KBG22GUOL6JVAAYBEXVMVMLOV"
REPO = "github.com/damifresh/stellar-smartpay"
LAB = "https://lab.stellar.org/r/testnet/contract/" + CONTRACT
TX_BASE = "https://stellar.expert/explorer/testnet/tx/"

TX = {
    "fund":     "1905e5f9c1ef089b0e3edd202e47d04851fd66d2238657adcdfa955b679dd5cc",
    "delegate": "4932788631e9fd07936d8b2b756624ae416a8a2f5b9a5959cd9b878efc716573",
    "allow":    "72f20b8b46e3a2607b34a40bc9af4a4353c44a58e46f469f59dca5be35908d69",
    "pay_ok":   "04546081a4f80b192e5535c56d3794ae68190f3a82454e287e5214aadc9497cf",
    "revoke":   "005a22891fc183e27955d824c67b747df78cb5834dfb6fa40f585b42f71e6d94",
}

def short(h):
    a, b = h[:12], h[-12:]
    return f"{a}…{b}"

def txlink(k):
    return TX_BASE + TX[k]

# Each slide: key, kicker, title, subtitle, rows[label,value,color], footer.
# color ∈ {"ink","muted","accent","good","bad"}
SLIDES = [
    dict(
        key="hero", kicker="SMARTPAY", title="SmartPay",
        subtitle="Give your AI agent spending power — and keep the blast radius to the budget, not the wallet.",
        rows=[
            ("Contract (testnet)", CONTRACT, "accent", "verifiable now on lab.stellar.org"),
            ("WASM SHA-256", WASM_SHA[:24] + "…", "ink", "the exact artifact running on-chain"),
            ("Two signers", "Human signs policy  ·  Agent signs pay()", "good", "auth split enforced by the Soroban host"),
            ("Every payment", "appended to an on-chain, append-only audit log", "muted", "the agent can add, never rewrite"),
        ],
        footer="Deployed on Stellar testnet · every step below is a real transaction",
        narration=(
            "This is SmartPay — a Soroban smart contract and a TypeScript SDK for "
            "paying with an AI agent, safely. It is already deployed live on Stellar testnet. "
            "Every number I show you next is the real, on-chain evidence."
        ),
    ),
    dict(
        key="problem", kicker="THE PROBLEM", title="The Problem",
        subtitle="When an AI agent needs to spend, today it gets a hot wallet with a full secret key.",
        rows=[
            ("The risk", "A compromised or buggy agent spends freely — leaked key, total loss.", "bad"),
            ("The trap", "Revoke access to stop it, and you lose the autonomy that made it useful.", "bad"),
            ("Existing fixes", "Off-chain “guardrails” inside the agent’s own code — which it can delete.", "ink"),
            ("What's missing", "Bounded delegation that is genuinely enforced, not just promised.", "accent"),
        ],
        footer="There is no middle option today — until now",
        narration=(
            "The problem: when an agent needs to buy API calls or compute, the only way to fund it "
            "is to hand it a hot wallet with a real secret key. If that agent gets compromised, or is "
            "just plain buggy, it can spend everything. Starve it, and you lose the autonomy that made "
            "the agent worth building in the first place. Off-chain guardrails live in the agent itself — "
            "the exact thing you don’t trust. So the enforcement had to move on-chain."
        ),
    ),
    dict(
        key="solution", kicker="HOW IT WORKS", title="How It Works",
        subtitle="SmartPay moves the policy out of the agent and into the ledger, where it can’t be deleted.",
        rows=[
            ("Human signs", "fund · delegate · allow_recipient · set_limits · revoke", "good"),
            ("Agent signs", "pay(delegator, agent, recipient, amount, asset)", "accent"),
            ("Host enforces", "active → expiry → per-tx cap → total cap → allowlist → balance", "ink"),
            ("Blast radius", "the remaining authorized budget — not the whole wallet", "good"),
        ],
        footer="A leaked agent key is a leaked session credential with a hard cap — not a leaked wallet",
        narration=(
            "The fix is a two-signer split. The human signs the policy — fund, delegate, allow a "
            "recipient, set the caps, revoke. The agent signs only execution — a single pay call. "
            "Before any state is written, the Soroban host runs a fixed check order: active flag, "
            "expiry, per-transaction cap, lifetime cap, recipient allowlist, then balance. So the "
            "blast radius of a compromised agent is just the remaining budget, not the wallet."
        ),
    ),
    dict(
        key="prove", kicker="ON-CHAIN PROOF", title="Live On-Chain Evidence",
        subtitle="Every step is a real testnet transaction. Open any hash and the host — not the agent — decides.",
        rows=[
            ("1 · Fund 1e9", short(TX["fund"]), "good", "human adds custody"),
            ("2 · Delegate", short(TX["delegate"]), "good", "per-tx 100k · lifetime 1000k"),
            ("3 · Allow recipient", short(TX["allow"]), "good", "agent allowlisted, cap 1000k"),
            ("4 · Pay ok (50k)", short(TX["pay_ok"]), "good", "agent signs — succeeds"),
            ("5 · Pay over cap", "Error(Contract, #4)  ExceedsPerTxLimit", "bad", "agent tries 200k — host stops it"),
            ("6 · Revoke", short(TX["revoke"]), "good", "one call turns the active flag off"),
            ("7 · Pay post-revoke", "Error(Contract, #2)  DelegationInactive", "bad", "agent can no longer pay"),
            ("8 · Audit log", "AuditRecord {amount:50000, sequence:1}", "accent", "read back on-chain, one row"),
        ],
        footer="Full table + all 8 hashes: docs/LIVE.md in the repo",
        narration=(
            "Here is the running proof. The human funds one billion in the internal ledger. The "
            "human delegates a cap for one hundred thousand per transaction and one million lifetime, "
            "then allowlists the agent as a recipient. The agent pays fifty thousand — it succeeds, "
            "because we’re within bounds. Then the agent tries two hundred thousand — twice its cap. "
            "The host rejects it, error four, ExceedsPerTxLimit. The human revokes. A later pay fails "
            "with error two, DelegationInactive. And the audit log still holds exactly one record, "
            "for the one successful payment. Every hash on this slide is real and open in the explorer."
        ),
    ),
    dict(
        key="tech", kicker="TECH STACK", title="Built & Verified",
        subtitle="Small enough to audit in thirty minutes. Deep enough to be real.",
        rows=[
            ("Contract", "Rust · soroban-sdk v21 · target wasm32v1-none, LTO, overflow-checks", "ink"),
            ("SDK", "TypeScript · @stellar/stellar-sdk v13 · 9/9 unit tests, tsc clean", "good"),
            ("CLI", "stellar-cli v30 · deploy.sh — testnet-only guardrail", "muted"),
            ("Network", "Stellar testnet · RPC soroban-testnet.stellar.org", "muted"),
            ("Honesty", "Balance is an internal u64 ledger — real XLM transfer is the documented next step", "accent"),
        ],
        footer=f"Repo: {REPO}",
        narration=(
            "Under the hood: a Rust contract on soroban SDK twenty-one, a TypeScript SDK on Stellar SDK "
            "thirteen with nine passing unit tests, and a one-command deployer that refuses mainnet. "
            "One honest note: the balance layer is an internal u64 ledger, not real XLM transfer — "
            "swapping in a real asset transfer is the documented next step. The whole thing is "
            f"small enough to audit in thirty minutes, in the repo at {REPO}."
        ),
    ),
    dict(
        key="outro", kicker="SUBMIT", title="SmartPay",
        subtitle="Bounded, revocable, audit-logged payment authority — for AI agents.",
        rows=[
            ("Demo", CONTRACT, "accent", "the live contract"),
            ("Repo", REPO, "ink", "full source + reproducible run"),
            ("Proof", "8 on-chain steps + 2 host-rejected payments + audit row", "good", "all links in docs/LIVE.md"),
        ],
        footer="Open the link — and you’ve seen the whole thing",
        narration=(
            "SmartPay: give your agent spending power, and keep the blast radius to the budget — "
            "not the wallet. The contract is live, the code is in the repo, and every claim on these "
            "slides links to a real transaction. Thanks for watching."
        ),
    ),
]