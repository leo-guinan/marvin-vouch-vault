# marvin-vouch-vault

A Solana time-lock that lets SPX6900 holders **vouch** SPX as a costly belief signal
for MARVIN/HUMANPOWER — without selling it. SPX is locked in a program-owned vault
and returned at expiry. See `SPEC.md` for the full design.

## Status

- Program compiles to a valid `.so` (under the BPF size limit).
- Time-lock state machine **validated on localnet** via `solana-program-test`:
  lock → vault holds SPX → early unlock FAILS → expiry → unlock returns SPX.
- **Not deployed to any live network.** Mainnet is a separate, reviewed step.

## BELIEF counter & HUMANPOWER merge

`scripts/belief_counter.py` reads the program's on-chain Vouch accounts from the
RPC and computes the public `BELIEF x HUMANPOWER = MARVIN` counter:

```bash
# mainnet (reads zeros until the program is deployed and SPX is locked)
python3 scripts/belief_counter.py --program HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR  # git-secret-ignore

# devnet (--rpc) with an off-chain verified-work ledger merged in
python3 scripts/belief_counter.py --rpc https://api.devnet.solana.com \
    --program <devnet_program_id> --spx-mint <devnet_spx_mint> \
    --humanpower scripts/example_humanpower.json
```

The `--humanpower` file is a `bipu.humanpower.v1` ledger of off-chain verified
work actions; only `verified: true` rows count. Missing/unparseable ledgers
yield zero work — never fabricated. `marvin = believers * verified_actions`.

## Build

Requires a modern Solana toolchain (the bundled rust must be ≥1.85 to build
anchor 0.30.1's dependency tree). If your CLI bundles rust 1.75:

```bash
rustup update stable
# relink the 'solana' rustup toolchain to modern stable so cargo-build-sbf uses it
rustup toolchain uninstall solana
rustup toolchain link solana ~/.rustup/toolchains/stable-aarch64-apple-darwin
cargo-build-sbf   # from $SOLANA_HOME/bin
```

## Test (loads the real compiled .so)

```bash
cargo-build-sbf                        # build the program artifact
cargo-test-sbf --test vouch_vault      # runs ProgramTest against target/deploy/*.so
```

The test verifies, against the actual compiled artifact:
1. SPX locks into the vault ATA (authority ATA drained by the locked amount).
2. Early unlock is rejected (`LockNotExpired`).
3. After advancing the clock, unlock succeeds and SPX returns to the authority.

## Local smoke test (validator + real lock + counter read)

`scripts/local_smoke.mjs` drives the program with raw web3.js (no IDL/coder) to
prove the full pipeline the counter reads from genuine on-chain state:

```bash
# 1. start a validator with the program preloaded
solana-test-validator --reset \
  --bpf-program HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR target/deploy/marvin_vouch_vault.so \  # git-secret-ignore
  --mint "$(solana-keygen pubkey ~/.config/solana/devnet.json)" --quiet
# 2. create a test token (6 decimals) + mint to the wallet, create the vault ATA
spl-token create-token --decimals 6 --url http://localhost:8899
spl-token mint <mint> 1000000 --url http://localhost:8899
spl-token create-account <mint> --owner <vault_pda> --fee-payer ~/.config/solana/devnet.json --url http://localhost:8899
# 3. lock 250,000 for 7 days
VAULT_PROGRAM_ID=HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR \  # git-secret-ignore
VAULT_SPX_MINT=<mint> VAULT_RPC=http://localhost:8899 \
VAULT_ATA=<vault_ata> FROM_ATA=<wallet_ata> \
node scripts/local_smoke.mjs
# 4. counter reads the real lock
python3 scripts/belief_counter.py --rpc http://localhost:8899 \
  --program HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR \  # git-secret-ignore
  --spx-mint <mint> --spx-decimals 6
```

Verified: after the lock, the counter returns `believers=1, spx_locked=250000`.
Note: the local validator's clock is accelerated, so `spx_days` decays fast.

## Host the counter as a service

`services/belief_service.py` wraps the counter as a FastAPI service:

```bash
cd services && pip install -r requirements.txt
VAULT_RPC=https://api.mainnet-beta.solana.com \
VAULT_PROGRAM_ID=HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR \  # git-secret-ignore
python3 -m uvicorn belief_service:app --port 8000
# GET /health  -> {"status":"ok", ...}
# GET /belief  -> the on-chain counter (honest zeros until deployed+locked)
```

Config via env: `VAULT_RPC`, `VAULT_PROGRAM_ID`, `VAULT_SPX_MINT`,
`VAULT_SPX_DECIMALS`, `VAULT_HUMANPOWER` (optional verified-work ledger), and
`GAME_REGISTRY_PATH` (optional SQLite path for explicit wallet-receipt opt-ins).

The game page creates a local receipt first. `POST /game-receipt` is a separate,
consent-gated devnet wallet registry for possible future drops; it moves no funds,
issues no financial claim, and `POST /game-receipt/revoke` removes the opt-in.

## Course

- `docs/courses/spx-belief-network-devnet.md` — step-by-step devnet course: SPX6900 context, fake-token allocation, belief locking, receipts, and the boundary around future payout experiments.

## Layout

- `programs/marvin-vouch-vault/src/lib.rs` — the program.
- `programs/marvin-vouch-vault/tests/vouch_vault.rs` — ProgramTest integration test.
- `scripts/local_smoke.mjs` — raw-web3 deploy/init/lock smoke test.
- `scripts/belief_counter.py` — on-chain BELIEF counter (+ HUMANPOWER merge).
- `services/belief_service.py` — deployable FastAPI counter service.
- `SECURITY_REVIEW.md` — review findings + mainnet deployment gate.
- `SPEC.md` — design, belief math, receipt schema, integrity boundaries, falsifiers.
