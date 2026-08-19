//! Integration test for the Marvin Vouch Vault time-lock.
//!
//! Uses solana-program-test (ProgramTest) so we can warp the clock to test the
//! lock / early-unlock-fails / expired-unlock state machine deterministically.
//! Loads the real compiled .so (cargo-test-sbf sets prefer_bpf=true).

use solana_program::{
    instruction::AccountMeta,
    program_pack::Pack,
    pubkey::Pubkey,
    system_instruction,
};
use solana_program_test::*;
use solana_sdk::{
    instruction::Instruction,
    signature::{Keypair, Signer},
    system_program,
    sysvar,
    transaction::Transaction,
};
use spl_associated_token_account::instruction::create_associated_token_account;
use spl_token::{instruction as token_ix, state::Account as TokenAccount};

use sha2::{Digest, Sha256};

fn disc(namespace: &str, name: &str) -> [u8; 8] {
    let mut h = Sha256::new();
    h.update(format!("{namespace}:{name}").as_bytes());
    let out = h.finalize();
    let mut d = [0u8; 8];
    d.copy_from_slice(&out[..8]);
    d
}

fn pda(seeds: &[&[u8]], program_id: &Pubkey) -> (Pubkey, u8) {
    Pubkey::find_program_address(seeds, program_id)
}

fn vault_pda(program_id: &Pubkey) -> (Pubkey, u8) {
    pda(&[b"vault"], program_id)
}

fn vouch_pda(program_id: &Pubkey, authority: &Pubkey) -> (Pubkey, u8) {
    pda(&[b"vouch", authority.as_ref()], program_id)
}

fn ata(mint: &Pubkey, owner: &Pubkey) -> Pubkey {
    spl_associated_token_account::get_associated_token_address(owner, mint)
}

async fn run(
    ctx: &mut ProgramTestContext,
    payer: &Pubkey,
    ix: Instruction,
    signers: &[&dyn Signer],
) {
    let mut s: Vec<&dyn Signer> = vec![&ctx.payer];
    s.extend_from_slice(signers);
    let tx = Transaction::new_signed_with_payer(&[ix], Some(payer), &s, ctx.last_blockhash);
    ctx.banks_client.process_transaction(tx).await.unwrap();
}

#[tokio::test]
async fn lock_early_unlock_fails_expired_unlock_succeeds() {
    let program_id = marvin_vouch_vault::ID;
    let mut pt = ProgramTest::default();
    pt.add_program("marvin_vouch_vault", program_id, None);
    let spx_mint = Keypair::new();
    let mint_authority = Keypair::new();
    let token_program = spl_token::id();
    let mint_pubkey = spx_mint.pubkey();

    let mut ctx = pt.start_with_context().await;
    let payer = ctx.payer.pubkey();
    let authority = Keypair::new();

    // fund authority
    run(
        &mut ctx,
        &payer,
        system_instruction::transfer(&payer, &authority.pubkey(), 5_000_000_000),
        &[],
    )
    .await;

    // create + initialize the SPX mint via the token program (proper data)
    let rent = ctx.banks_client.get_rent().await.unwrap();
    let mint_lamports = rent.minimum_balance(spl_token::state::Mint::LEN);
    let create_mint = system_instruction::create_account(
        &payer,
        &mint_pubkey,
        mint_lamports,
        spl_token::state::Mint::LEN as u64,
        &token_program,
    );
    let init_mint = token_ix::initialize_mint(
        &token_program,
        &mint_pubkey,
        &mint_authority.pubkey(),
        None,
        6,
    )
    .unwrap();
    run(&mut ctx, &payer, create_mint, &[&spx_mint]).await;
    // initialize_mint has NO required signer (mint acct is not a signer); adding
    // mint_authority as a signer would cause KeypairPubkeyMismatch.
    run(&mut ctx, &payer, init_mint, &[]).await;

    let auth_ata = ata(&mint_pubkey, &authority.pubkey());
    let vault_pub = vault_pda(&program_id).0;
    let vault_ata = ata(&mint_pubkey, &vault_pub);

    // create authority ATA + vault ATA
    run(
        &mut ctx,
        &payer,
        create_associated_token_account(&payer, &authority.pubkey(), &mint_pubkey, &token_program),
        &[],
    )
    .await;
    run(
        &mut ctx,
        &payer,
        create_associated_token_account(&payer, &vault_pub, &mint_pubkey, &token_program),
        &[],
    )
    .await;

    // mint 1_000_000 SPX to authority. For a single-signer mint, `signers`
    // must be empty (the owner_pubkey then becomes the required signer).
    run(
        &mut ctx,
        &payer,
        token_ix::mint_to(
            &token_program,
            &mint_pubkey,
            &auth_ata,
            &mint_authority.pubkey(),
            &[],
            1_000_000,
        )
        .unwrap(),
        &[&mint_authority],
    )
    .await;

    // initialize vault
    let (vault_pda_pub, _) = vault_pda(&program_id);
    run(
        &mut ctx,
        &payer,
        Instruction {
            program_id,
            accounts: vec![
                AccountMeta::new(vault_pda_pub, false),
                AccountMeta::new_readonly(mint_pubkey, false),
                AccountMeta::new_readonly(payer, false),
                AccountMeta::new(payer, true),
                AccountMeta::new_readonly(system_program::id(), false),
            ],
            data: disc("global", "initialize").to_vec(),
        },
        &[],
    )
    .await;

    // lock 500_000 SPX for 86400s
    let (vouch_pda_pub, _) = vouch_pda(&program_id, &authority.pubkey());
    let lock_amount: u64 = 500_000;
    let lock_seconds: i64 = 86400;
    let mission = "marvin genesis".to_string();
    let mut data = disc("global", "lock").to_vec();
    data.extend_from_slice(&lock_amount.to_le_bytes());
    data.extend_from_slice(&lock_seconds.to_le_bytes());
    data.extend_from_slice(&(mission.len() as u32).to_le_bytes());
    data.extend_from_slice(mission.as_bytes());
    run(
        &mut ctx,
        &payer,
        Instruction {
            program_id,
            accounts: vec![
                AccountMeta::new(vault_pda_pub, false),
                AccountMeta::new(vouch_pda_pub, false),
                AccountMeta::new_readonly(mint_pubkey, false),
                AccountMeta::new(vault_ata, false),
                AccountMeta::new(auth_ata, false),
                AccountMeta::new(authority.pubkey(), true),
                AccountMeta::new_readonly(token_program, false),
                AccountMeta::new_readonly(system_program::id(), false),
            ],
            data,
        },
        &[&authority],
    )
    .await;

    // verify vault ATA holds locked SPX
    let vault_acct = ctx.banks_client.get_account(vault_ata).await.unwrap().expect("vault ata");
    let vt = TokenAccount::unpack(&vault_acct.data).unwrap();
    assert_eq!(vt.amount, lock_amount, "vault should hold locked SPX");
    println!("PASS: vault ATA holds locked SPX = {}", vt.amount);

    // authority ATA keeps remaining
    let auth_acct = ctx.banks_client.get_account(auth_ata).await.unwrap().unwrap();
    let at = TokenAccount::unpack(&auth_acct.data).unwrap();
    assert_eq!(at.amount, 500_000, "authority keeps remaining 500k");
    println!("PASS: authority ATA = {} (remaining)", at.amount);

    // early unlock must FAIL
    let unlock_ix = Instruction {
        program_id,
        accounts: vec![
            AccountMeta::new(vault_pda_pub, false),
            AccountMeta::new(vouch_pda_pub, false),
            AccountMeta::new(vault_ata, false),
            AccountMeta::new(auth_ata, false),
            AccountMeta::new(authority.pubkey(), true),
            AccountMeta::new_readonly(token_program, false),
        ],
        data: disc("global", "unlock").to_vec(),
    };
    let tx = Transaction::new_signed_with_payer(
        &[unlock_ix.clone()],
        Some(&authority.pubkey()),
        &[&authority],
        ctx.last_blockhash,
    );
    let err = ctx.banks_client.process_transaction(tx).await;
    assert!(err.is_err(), "early unlock must fail");
    println!("PASS: early unlock correctly FAILED (LockNotExpired)");

    // Warp the clock. program-test 1.18 keeps the genesis Clock timestamp fixed
    // across slot warp, so the reliable way to advance time is set_sysvar with a
    // future Clock, then force a fresh bank/blockhash so the next transaction
    // reads the updated sysvar.
    let now = ctx.banks_client.get_sysvar::<sysvar::clock::Clock>().await.unwrap();
    let target_ts = now.unix_timestamp + 90000;
    let future_clock = sysvar::clock::Clock {
        slot: now.slot + 1_000_000,
        epoch_start_timestamp: now.epoch_start_timestamp,
        epoch: now.epoch + 1,
        leader_schedule_epoch: now.leader_schedule_epoch + 1,
        unix_timestamp: target_ts,
    };
    ctx.set_sysvar(&future_clock);
    // refresh blockhash so the next transaction runs on a bank that re-reads the clock
    ctx.last_blockhash = ctx.banks_client.get_latest_blockhash().await.unwrap();
    let clock_after = ctx.banks_client.get_sysvar::<sysvar::clock::Clock>().await.unwrap();
    println!("set clock to {} (target {})", clock_after.unix_timestamp, target_ts);

    // unlock after expiry must SUCCEED
    let tx = Transaction::new_signed_with_payer(
        &[unlock_ix],
        Some(&authority.pubkey()),
        &[&authority],
        ctx.last_blockhash,
    );
    ctx.banks_client.process_transaction(tx).await.unwrap();
    println!("PASS: unlock after expiry succeeded");

    // verify SPX returned to authority
    let auth_acct = ctx.banks_client.get_account(auth_ata).await.unwrap().unwrap();
    let at = TokenAccount::unpack(&auth_acct.data).unwrap();
    assert_eq!(at.amount, 1_000_000, "authority should have full amount back");
    println!("PASS: SPX returned to authority = {}", at.amount);

    println!("\nALL VOUCH VAULT TIME-LOCK TESTS PASS");
}
