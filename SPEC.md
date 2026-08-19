# Marvin Vouch Vault — spec & deployment plan

**Status:** v0 validated locally (lock / early-unlock-fails / expired-unlock-succeeds all green).
**Not deployed to mainnet.** Mainnet deployment is a separate, reviewed, explicitly-approved step.

## Purpose

A time-lock that lets an SPX6900 holder commit SPX as a costly **belief signal** for
MARVIN/HUMANPOWER without selling it.

- **SPX = BELIEF** (external civilization: "the network taught us to believe")
- **HUMANPOWER = WORK** (human activation)
- **MARVIN = BELIEF × WORK** (the artifact where the two meet)

An SPX holder should never have to sell SPX to bet on MARVIN. Instead: **keep your
SPX, vouch it.** Locking SPX for a period is a costly signal (forfeited liquidity)
that MARVIN recognizes — and it never leaves the user's ultimate control (it returns
at expiry).

## Three-asset framing

```
SPX
 │  VOUCH (time-lock)
 ▼
BELIEF
 │
 ▼
HUMANPOWER ── WORK ──► MARVIN
              ▲
         VERIFIED OUTPUT
```

## Program design

- **Vault PDA** — derived from seeds `[b"vault"]`. Fixes the SPX mint (standard SPL,
  the Wormhole-bridged SPX on Solana: `J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr`).
- **Vouch PDA** — derived from seeds `[b"vouch", authority]`. One vouch per authority;
  holds `amount`, `unlock_time`, `mission`, `active`.
- **lock(amount, lock_seconds, mission)** — moves SPX from the authority's ATA into a
  program-owned vault ATA; records/extends the vouch.
- **unlock()** — only the original authority, only after `unlock_time <= now`;
  returns SPX to the authority's ATA; closes the vouch.
- SPX is standard SPL, so the program uses `TOKEN_PROGRAM_ID` (not Token-2022 — that
  gotcha applies to pump.fun `$`-mints like MARVIN/HP, not SPX).

## Belief measurement

Belief = `Σ amount_i × remaining_lock_days_i` across open vouches (SPX-days).
A public counter surfaces:
- distinct believers (count of active Vouch authorities)
- active SPX locked (sum of amounts)
- SPX-days committed (sum of amount × remaining seconds / 86400)
- HUMANPOWER completed (off-chain verified actions)

## Receipt schema (v0)

A vouch receipt records: authority, mission, amount, unlock_time, vouch PDA, and the
SPX mint. It is the on-chain "MARVIN recognizes belief in SPX6900" signal.

```json
{
  "schema": "bipu.vouch.v1",
  "authority": "<pubkey>",
  "mission": "marvin genesis",
  "amount_spx": 500000,
  "unlock_time": 1787241184,
  "vouch_pda": "<pubkey>",
  "spx_mint": "J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr",
  "verified": true
}
```

## Integrity & legal boundaries

- **No MARVIN/SPX LP.** An AMM mechanically sells one into the other — the opposite
  of the "same team" symbol. The vouch is a time-lock, not a trading pair.
- **No transfer tax. No MARVIN tax used to pump SPX. No promise MARVIN holders own
  SPX.** SPX always returns to the original authority at expiry.
- **No token-redemption-on-price** is wired. The later-stage doc mechanism
  ("MARVIN emitted when belief × work overlap") rewards depositing capital into a
  contract and is the securities-adjacent edge. It stays an explicit pending decision,
  same as the trust vault's redemption formula. Mainnet deployment + any emission
  mechanism require review.
- **Mainnet deploy is a separate gated step.** A custody contract holding people's
  SPX is not deployed from a first pass. This v0 is validated on localnet (ProgramTest).

## Falsifiers (when the thesis is failing)

1. Nobody locks real SPX (the costly signal doesn't materialize).
2. Locks cluster in one wallet (width of belief is zero — 1 whale ≠ 100 believers).
3. Locked SPX is immediately withdrawn at first price drop (belief wasn't durable).
4. The counter shows SPX-days but HUMANPOWER is empty (belief without work → MARVIN = 0).
5. The vouch is used as a price-pump scheme (mislabeled as belief).

## Status / next steps

- [x] Program compiles to a valid .so (236K, under BPF limit)
- [x] Time-lock state machine validated on localnet (ProgramTest, exit 0)
- [ ] Deploy to devnet (needs explicit go + funded devnet keypair)
- [ ] Public counter service (reads on-chain vouches)
- [ ] Devnet smoke test with real (test) SPX
- [ ] Security review before any mainnet consideration
