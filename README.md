# marvin-vouch-vault

A Solana time-lock that lets SPX6900 holders **vouch** SPX as a costly belief signal
for MARVIN/HUMANPOWER — without selling it. SPX is locked in a program-owned vault
and returned at expiry. See `SPEC.md` for the full design.

## Status

- Program compiles to a valid `.so` (under the BPF size limit).
- Time-lock state machine **validated on localnet** via `solana-program-test`:
  lock → vault holds SPX → early unlock FAILS → expiry → unlock returns SPX.
- **Not deployed to any live network.** Mainnet is a separate, reviewed step.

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

## Layout

- `programs/marvin-vouch-vault/src/lib.rs` — the program.
- `programs/marvin-vouch-vault/tests/vouch_vault.rs` — ProgramTest integration test.
- `SPEC.md` — design, belief math, receipt schema, integrity boundaries, falsifiers.
