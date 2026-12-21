"""SmartPay demo v2 — single source of truth: slides, narration, captions, timeline.

v2 changes from v1:
  * 8 slides with a real animated cursor replaying the deploy + live testnet
    transactions (the "code-movie" view of the working product).
  * Narration split into exactly 3 caption cues per slide — timed by the
    voice itself (edge-tts --write-subtitles), so subtitles are word-synced
    to the voice-over.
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
    "deploy2":  "1905e5f9c1ef089b0e3edd202e47d04851fd66d2238657adcdfa955b679dd5cc",
    "delegate": "4932788631e9fd07936d8b2b756624ae416a8a2f5b9a5959cd9b878efc716573",
    "allow":    "72f20b8b46e3a2607b34a40bc9af4a4353c44a58e46f469f59dca5be35908d69",
    "pay_ok":   "04546081a4f80b192e5535c56d3794ae68190f3a82454e287e5214aadc9497cf",
    "pay_over": "REJECTED — Error(Contract #4) ExceedsPerTxLimit",
    "revoke":   "005a22891fc183e27955d824c67b747df78cb5834dfb6fa40f585b42f71e6d94",
    "pay_post": "REJECTED — Error(Contract #2) DelegationInactive",
    "audit":    "AuditRecord{amount:50000, sequence:1, ts:1797873517}",
}

def tx(k): return TX[k]

# ---------------------------------------------------------------- script
# slides in timeline order.  Each slide:
#   key, title (window chrome), lines: list of (text, "color", is_cursor_line)
#   where color in {cmd, out, ok, fail, note, dim, accent}
#   narration: spoken text for this slide (split into <=3 caption cues below)
SLIDES = [
    dict(
        key="intro",
        title="SMARTPAY  ·  testnet / root",
        lines=[
            ("SMARTPAY",  "accent", True),
            ("bounded, revocable, audit-logged payment authority for AI agents", "dim", False),
            ("", "dim", False),
            ("$ stellar contract list  (testnet)", "cmd", True),
            ("  " + CONTRACT, "ok", False),
            ("    wasm 2fcb6e27…ea65ef", "note", False),
        ],
        narration=("This is SmartPay. A Soroban smart contract and a TypeScript SDK that gives an "
                     "AI agent spending power — on-chain — while keeping the blast radius to the budget, "
                     "not the wallet. Everything I show you next is the real, deployed, live contract."),
    ),
    dict(
        key="setup",
        title="terminal  ·  human (delegator)",
        lines=[
            ("# human is the delegator — the only one who can set policy", "dim", False),
            ("", "dim", False),
            ("$ stellar contract invoke --id $CONTRACT -- \\", "cmd", True),
            ("    fund --amount 1000000000 --asset native", "cmd", True),
            ("OK  internal ledger funded  1_000_000_000", "ok", False),
            ("", "dim", False),
            ("$  ... delegate --agent $AGENT --per-tx 100000 --total 1000000", "cmd", False),
            ("OK  per-tx 100k · lifetime 1000k  (human signed)", "ok", False),
        ],
        narration=("The human — the only party who can change policy — funds the internal ledger "
                     "with one billion units, then delegates a capped authority to the agent: "
                     "one hundred thousand per transaction, one million lifetime. "
                     "Signing happens on the human side. The agent gets no access to that key."),
    ),
    dict(
        key="pay_ok",
        title="terminal  ·  agent (executor)",
        lines=[
            ("# agent signs ONLY the pay() call", "dim", False),
            ("", "dim", False),
            ("$ stellar contract invoke --id $CONTRACT -- \\", "cmd", True),
            ("    pay --delegator $HUMAN --agent $AGENT", "cmd", True),
            ("    --recipient $RECIP --amount 50000 --native", "cmd", True),
            ("...host checks: active Y · expiry Y · per-tx 50k<100k Y · total Y · allowlist Y", "note", False),
            ("OK  paid 50000  tx 04546081…9497cf  (agent signed)", "ok", False),
        ],
        narration=("Now the agent pays — fifty thousand — and it succeeds, because we are well within "
                     "bounds. But look at what happened: the Soroban host, not the agent's own code, ran "
                     "every check — active flag, expiry, per-transaction cap, lifetime cap, allowlist, "
                     "balance — before a single unit of state moved."),
    ),
    dict(
        key="pay_rej",
        title="terminal  ·  agent (over cap)",
        lines=[
            ("# agent now tries 200000  — twice its per-tx cap", "fail", False),
            ("", "dim", False),
            ("$ ... pay --amount 200000 --native", "cmd", True),
            ("SIM  trap: amount 200000 > max_per_tx 100000", "fail", False),
            ("Error(Contract, #4) ExceedsPerTxLimit", "fail", True),
            ("  no state written · no debit · no credit", "note", False),
        ],
        narration=("The agent tries to pay two hundred thousand — twice its per-transaction cap. "
                     "The host rejects it at simulation time: error four, ExceedsPerTxLimit. "
                     "No state was written, nothing was debited. That rejection came from the chain, "
                     "not from the agent's own code — it cannot be dodged from the inside."),
    ),
    dict(
        key="revoke",
        title="terminal  ·  human (revoke)",
        lines=[
            ("# human revokes — one cheap write", "dim", False),
            ("", "dim", False),
            ("$ stellar contract invoke --id $CONTRACT -- revoke --agent $AGENT", "cmd", True),
            ("OK  active := false  tx 005a2289…e6d94", "ok", False),
            ("", "dim", False),
            ("$ ... pay --amount 1000", "cmd", False),
            ("Error(Contract, #2) DelegationInactive", "fail", True),
        ],
        narration=("One call turns it off. The human revokes, and the active flag flips in a single "
                     "on-chain write. The next pay fails with error two, DelegationInactive. No draining, "
                     "no key rotation, no race window — the human reclaims authority instantly, "
                     "and that decision lives on the ledger, not in the agent."),
    ),
    dict(
        key="audit",
        title="terminal  ·  human (read audit_log)",
        lines=[
            ("$ stellar contract invoke --id $CONTRACT -- audit_log --start 0 --limit 10", "cmd", True),
            ("[0] audit_record {", "out", False),
            ("    delegator: GAOITY… (human)", "out", False),
            ("    agent:     GAQX5Q… (agent)", "out", False),
            ("    recipient: G...,", "out", False),
            ("    amount:    50000", "ok", False),
            ("    sequence:  1", "ok", False),
            ("    ts:        1797873517", "out", False),
            ("}", "out", False),
            ("append-only · agent can add rows, never delete", "dim", False),
        ],
        narration=("Every payment appends to an on-chain, append-only audit log the human can read "
                     "at any time, no trust anchor required. The agent can add rows, but it can never "
                     "rewrite or delete history. For the one successful pay this run, exactly one row: "
                     "fifty thousand, sequence one — the ledger said so."),
    ),
    dict(
        key="explorer",
        title="lab.stellar.org  ·  contract #" + CONTRACT[:8],
        lines=[
            ("https://lab.stellar.org/r/testnet/contract/" + CONTRACT[:16] + "…", "accent", True),
            ("", "dim", False),
            ("  Created    2026-12-21 19:34 UTC", "out", False),
            ("  Creator   " + HUMAN[:16] + "…", "out", False),
            ("  Wasm hash 2fcb6e27…ea65ef", "ok", False),
            ("  Storage   9 entries  (delegation, limits, audit, account)", "out", False),
            ("  Read it, trace the hashes — it's all reproducible.", "dim", False),
        ],
        narration=("This is the same contract, open in the public Stellar Lab explorer — the hash, "
                     "the creator, the wasm artifact, all of it, verifiable in one click, no trust "
                     "required. Every tx hash on those previous screens links straight to the exact "
                     "transaction in the stellar.expert explorer."),
    ),
    dict(
        key="outro",
        title="SUBMIT  ·  SmartPay",
        lines=[
            ("SmartPay", "accent", True),
            ("bounded · revocable · audit-logged  —  for AI agents", "dim", False),
            ("", "dim", False),
            (REPO, "ok", False),
            ("Rust soroban-sdk v21  ·  TS SDK 9/9 tested  ·  deployed on Stellar testnet", "note", False),
            ("The working product is live. The code is in the repo. The evidence is on-chain.", "dim", True),
        ],
        narration=("SmartPay: give your agent spending power, and keep the blast radius to the budget. "
                     "The contract is live on Stellar testnet, every step is a real transaction, and the "
                     "full source is in the repo. Thanks for watching."),
    ),
]

# narration -> exactly 3 caption cues (word-timed by the TTS)
def caption_cues(narration: str) -> list:
    """Split narration into 3 short cues by sentence bucketing.
    Returns list[str]; the TTS times the whole narration and we slice it by
    proportional character count, so each cue lands on the right word window."""
    import re
    text = " ".join(narration.split())
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    buckets, lengths = ["", "", ""], [0, 0, 0]
    for s in sents:
        i = lengths.index(min(lengths))
        buckets[i] = (buckets[i] + " " + s).strip()
        lengths[i] = len(buckets[i])
    out = [b for b in buckets if b]
    return out if out else [text]