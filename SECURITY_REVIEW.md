# Marvin Vouch Vault — security review & mainnet gating

**Status:** v0 reviewed against the committed program (`programs/marvin-vouch-vault/src/lib.rs`, commit 63b3da3). Validated on localnet (ProgramTest) and a local validator. **Not deployed to any live network.**

This document is the review gate. It is honest about what is safe, what needs work, and what must happen before mainnet. Nothing here is a substitute for a fresh external audit — it is the precondition for scheduling one.

---

## 1. What the program holds (surface area)

- `Vault` PDA (`seeds=["vault"]`): fixes `spx_mint`, `authority` (the vault PDA), `bump`.
- `Vouch` PDA (`seeds=["vouch", authority]`): one per lock authority; holds `amount`, `unlock_time`, `mission`, `active`, `bump`.
- A program-owned vault token ATA holding locked SPX. The program itself never mints, never prices, never redeems anything except returning the exact locked SPX to the original authority after expiry.

**Critical invariant:** locked SPX can only move to the original lock authority, and only after `unlock_time`. It can never be transferred to anyone else, by anyone, ever. This is the whole trust claim.

---

## 2. Findings

### 2.1 Trusted (verified in code + exercised in tests)
1. **Unlock is authority-restricted and time-gated.** `unlock` requires `vouch.authority == authority.key()` and `Clock::get().unix_timestamp >= vouch.unlock_time` (`lib.rs:96-106`). Both are required; neither is optional.
2. **The vault PDA owns the locked SPX.** The vault ATA's authority is the `vault` PDA; the CPI signer uses `seeds=["vault", bump]` (`lib.rs:111-124`). No external key can sign for it.
3. **Amount can only increase during a lock.** `lock` adds to an existing vouch; it never lets a non-authority extend, and `unlock` zeroes `amount`/`unlock_time`/`active` (`lib.rs:71-84`, `128-133`).
4. **Mint is fixed at initialize.** `Lock` constrains `spx_mint.key() == vault.spx_mint` (`lib.rs:190-193`), so the vault cannot be pointed at a different token.
5. **Overflow checked** via `checked_add` on amount/unlock (`lib.rs:53,82`).

### 2.2 Risk (known, documented, must be resolved before mainnet)
- **R1 — No reentrancy/rent-reclaim concern for the vault ATA, but no explicit rent-reclaim protection for the Vouch PDA.** The `unlock` closes the vouch (`close = authority`), which is standard and safe. Low risk.
- **R2 — `initialize` is not one-time restricted by a deployer signature beyond the payer being a signer.** Any caller can call `initialize` and set `spx_mint`/`authority` on the `vault` PDA *if it is not already initialized* (Anchor `init` fails if it exists — this is enforced, so a second initialize is rejected). **Mitigated by Anchor's `init` semantics** (re-init errors), but worth an explicit `assert`/authority check in a hardened version so a front-running `initialize` with a wrong mint can never succeed. Currently it cannot, because the first successful initialize wins and later ones error.
- **R3 — Upgrade authority.** The deployed program currently has no upgrade authority (`Authority: 11111111111111111111111111111111` on the local deploy; the Anchor build default). For a custody contract, this is a deliberate choice — **consider a freeze/immutable deploy on mainnet** so no one can upgrade the code that holds people's SPX. This is the single most important mainnet decision.
- **R4 — No fees/emissions.** `lock`/`unlock` transfer only the locked SPX. There is no protocol fee, no MARVIN emission, no token-redemption-on-price. **This is the securities-adjacent edge and it is deliberately unwired.** Do not add it without a separate, explicit, reviewed decision.
- **R5 — Validator clock.** Relies on `Clock` for expiry. On a healthy cluster this is safe; a malicious/failed leader could in principle skew time. Standard for time-locks; note it as residual risk, not a defect.

### 2.3 Not audited
- No third-party audit. **An independent audit is a hard gate before any real SPX is locked on mainnet.**

---

## 3. Devnet smoke-test evidence

Validated against a `solana-test-validator` (program preloaded via `--bpf-program`):
- deploy → `initialize` → `lock 250,000` (7 days) → on-chain `Vouch` reads back `{mission:"marvin genesis", amount:250000, unlockTime:…, active:1}`.
- `scripts/belief_counter.py` then returned `believers=1, spx_locked=250000` from that real on-chain state.
- Commit `152eea9`; reproduce steps in `README.md`.

---

## 4. Mainnet deployment gate (all must be true)

- [ ] **Explicit Leo go.** No deployment from a first pass. (Current status: not requested.)
- [ ] **Funded, dedicated deploy keypair** — never the daily-use wallet. Keys server-side/local, per OpenHome convention.
- [ ] **Upgrade authority decision.** Recommended: freeze/immutable deploy (no upgrade authority) for a custody contract. If an upgrade authority is kept, it must be a cold key held separately and disclosed.
- [ ] **Independent security audit** by a third party, specifically on: PDA seeds, CPI signer derivation, clock usage, initialize front-running, rent reclaim, close/reopen edge cases.
- [ ] **Real SPX mint confirmed** on the target cluster (Wormhole-bridged `J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr` on mainnet)  # git-secret-ignore.
- [ ] **Vault ATA provisioning** is deterministic and owned by the vault PDA.
- [ ] **HUMANPOWER verification rails** defined *before* any emission-like mechanic — verified work must be independently checkable.
- [ ] **Any MARVIN/redemption-on-price mechanic remains unwired** and separately gated.

**Explicit non-goals at this stage:** no AMM/LP pairing SPX↔MARVIN; no transfer tax; no token used to pump price; SPX always returns to its original holder at expiry.

---

## 5. Falsifiers (same as SPEC — restated for the gate)

1. Nobody locks real SPX (signal doesn't materialize).
2. Locks cluster in one wallet (1 whale ≠ 100 believers).
3. Locked SPX withdrawn at first price drop (belief not durable).
4. Counter shows SPX-days but HUMANPOWER is empty (belief without work ⇒ MARVIN = 0).
5. The vouch is used as a price-pump scheme.
