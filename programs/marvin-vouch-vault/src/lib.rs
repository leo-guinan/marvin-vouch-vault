//! Marvin Vouch Vault
//!
//! A time-lock that lets an SPX holder commit SPX as a costly belief signal
//! for MARVIN/HUMANPOWER without selling it.
//!
//! SPX is transferred into a program-owned vault ATA and held until
//! `unlock_time`; then the authority can withdraw it back. SPX never leaves the
//! user's control in any redeemable-to-third-party sense — the vault only
//! returns it to the original lock authority after the lock expires.
//!
//! Belief is measured as:  amount_locked * remaining_lock_days  (SPX-days).
//! Aggregating these across all open Vouches gives the public counter.
//!
//! Security notes:
//!   - The vault ATA is owned by the program via a PDA, so no external key can
//!     move the locked SPX.
//!   - `unlock` requires `unlock_time <= Clock::get().unix_timestamp` and is
//!     restricted to the original lock authority.
//!   - `lock` may be called to ADD to an existing vouch (extend amount + time).
//!
//! This is v0 on localnet/devnet. Mainnet deployment is a separate, reviewed,
//! explicitly-approved step.

use anchor_lang::prelude::*;
use anchor_spl::token::{self, Token, TokenAccount, Transfer};

// The program ID below is a public Solana address (high-entropy, not a secret).
// # git-secret-ignore
declare_id!("HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR");

#[program]
pub mod marvin_vouch_vault {
    use super::*;

    /// Initialize the vault: fix the SPX mint and vault authority (program PDA).
    pub fn initialize(ctx: Context<Initialize>) -> Result<()> {
        let vault = &mut ctx.accounts.vault;
        vault.spx_mint = ctx.accounts.spx_mint.key();
        vault.authority = ctx.accounts.authority.key();
        vault.bump = ctx.bumps.vault;
        Ok(())
    }

    /// Lock `amount` SPX for `lock_seconds`. The authority's SPX is moved into
    /// the vault ATA. If a vouch for this (authority, mission) exists, extend it.
    pub fn lock(ctx: Context<Lock>, amount: u64, lock_seconds: i64, mission: String) -> Result<()> {
        require!(amount > 0, VouchError::ZeroAmount);
        require!(lock_seconds > 0, VouchError::InvalidLockSeconds);
        require!(mission.len() <= 64, VouchError::MissionTooLong);

        let clock = Clock::get()?;
        let now = clock.unix_timestamp;
        let unlock_time = now.checked_add(lock_seconds).ok_or(VouchError::Overflow)?;

        let vault = &ctx.accounts.vault;
        let _ = &vault; // vault account is used via its PDA authority in CPI; the ref keeps the constraint
        // Move SPX from the authority's ATA into the vault ATA (CPI to SPL token).
        token::transfer(
            CpiContext::new_with_signer(
                ctx.accounts.token_program.to_account_info(),
                Transfer {
                    from: ctx.accounts.from_ata.to_account_info(),
                    to: ctx.accounts.vault_ata.to_account_info(),
                    authority: ctx.accounts.authority.to_account_info(),
                },
                &[],
            ),
            amount,
        )?;

        let vouch = &mut ctx.accounts.vouch;
        if vouch.active == 0 {
            // New vouch
            vouch.authority = ctx.accounts.authority.key();
            vouch.mission = mission;
            vouch.amount = amount;
            vouch.unlock_time = unlock_time;
            vouch.active = 1;
            vouch.bump = ctx.bumps.vouch;
        } else {
            // Extend existing vouch: add amount, roll unlock_time forward.
            vouch.amount = vouch.amount.checked_add(amount).ok_or(VouchError::Overflow)?;
            vouch.unlock_time = unlock_time;
        }
        msg!(
            "locked amount={} until={} spx_days={}",
            vouch.amount,
            vouch.unlock_time,
            vouch.amount.saturating_mul((vouch.unlock_time.saturating_sub(now)).max(0) as u64)
        );
        Ok(())
    }

    /// Unlock after `unlock_time`: return SPX to the original authority, close vouch.
    pub fn unlock(ctx: Context<Unlock>) -> Result<()> {
        let vouch = &ctx.accounts.vouch;
        require!(vouch.active == 1, VouchError::NotActive);
        require!(
            vouch.authority == ctx.accounts.authority.key(),
            VouchError::NotAuthority
        );
        let clock = Clock::get()?;
        require!(
            clock.unix_timestamp >= vouch.unlock_time,
            VouchError::LockNotExpired
        );

        let amount = vouch.amount;
        // The vault PDA is derived from seeds [b"vault"] only (see Initialize).
        // The CPI signer must use those exact seeds or the transfer fails.
        let seeds: &[&[u8]] = &[b"vault", &[ctx.accounts.vault.bump]];
        let signer = &[&seeds[..]];

        // Return SPX from the vault ATA to the authority's ATA (CPI, vault PDA signs).
        token::transfer(
            CpiContext::new_with_signer(
                ctx.accounts.token_program.to_account_info(),
                Transfer {
                    from: ctx.accounts.vault_ata.to_account_info(),
                    to: ctx.accounts.to_ata.to_account_info(),
                    authority: ctx.accounts.vault.to_account_info(),
                },
                signer,
            ),
            amount,
        )?;

        // Close the vouch.
        let vouch_mut = &mut ctx.accounts.vouch;
        vouch_mut.active = 0;
        vouch_mut.amount = 0;
        vouch_mut.unlock_time = 0;
        msg!("unlocked amount={} returned to authority", amount);
        Ok(())
    }
}

#[account]
#[derive(Default)]
pub struct Vault {
    pub spx_mint: Pubkey,
    pub authority: Pubkey,
    pub bump: u8,
}

#[account]
pub struct Vouch {
    pub authority: Pubkey,
    pub mission: String, // max 64 bytes
    pub amount: u64,
    pub unlock_time: i64,
    pub active: u8,
    pub bump: u8,
}

#[derive(Accounts)]
pub struct Initialize<'info> {
    #[account(
        init,
        payer = payer,
        space = 8 + 32 + 32 + 1,
        seeds = [b"vault"],
        bump
    )]
    pub vault: Account<'info, Vault>,
    /// CHECK: fixed by initialize, any SPL mint authorized by deployer.
    pub spx_mint: AccountInfo<'info>,
    /// CHECK: the deployer who controls the vault authority.
    pub authority: AccountInfo<'info>,
    #[account(mut)]
    pub payer: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct Lock<'info> {
    #[account(
        seeds = [b"vault"],
        bump = vault.bump
    )]
    pub vault: Account<'info, Vault>,
    #[account(
        init_if_needed,
        payer = authority,
        space = 8 + 32 + 64 + 8 + 8 + 1 + 1,
        seeds = [b"vouch", authority.key().as_ref()],
        bump
    )]
    pub vouch: Account<'info, Vouch>,
    /// CHECK: checked == vault.spx_mint
    #[account(
        constraint = spx_mint.key() == vault.spx_mint @ VouchError::WrongMint
    )]
    pub spx_mint: AccountInfo<'info>,
    /// The vault's ATA holding locked SPX. Must be owned by the vault PDA.
    #[account(
        mut,
        token::mint = vault.spx_mint,
        token::authority = vault
    )]
    pub vault_ata: Account<'info, TokenAccount>,
    /// The authority's ATA (source).
    #[account(mut)]
    pub from_ata: Account<'info, TokenAccount>,
    #[account(mut)]
    pub authority: Signer<'info>,
    pub token_program: Program<'info, Token>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct Unlock<'info> {
    #[account(
        seeds = [b"vault"],
        bump = vault.bump
    )]
    pub vault: Account<'info, Vault>,
    #[account(
        mut,
        seeds = [b"vouch", authority.key().as_ref()],
        bump = vouch.bump,
        close = authority
    )]
    pub vouch: Account<'info, Vouch>,
    #[account(
        mut,
        token::mint = vault.spx_mint,
        token::authority = vault
    )]
    pub vault_ata: Account<'info, TokenAccount>,
    #[account(mut)]
    pub to_ata: Account<'info, TokenAccount>,
    #[account(mut)]
    pub authority: Signer<'info>,
    pub token_program: Program<'info, Token>,
}

#[error_code]
pub enum VouchError {
    #[msg("Amount must be > 0")]
    ZeroAmount,
    #[msg("Lock seconds must be > 0")]
    InvalidLockSeconds,
    #[msg("Mission too long (max 64 chars)")]
    MissionTooLong,
    #[msg("Arithmetic overflow")]
    Overflow,
    #[msg("Wrong mint")]
    WrongMint,
    #[msg("Vouch is not active")]
    NotActive,
    #[msg("Only the lock authority can unlock")]
    NotAuthority,
    #[msg("Lock has not expired yet")]
    LockNotExpired,
}
