// Local-validator smoke test: deploy + initialize + lock via raw web3.js.
// Builds the Anchor instructions directly (discriminator + borsh args + account
// metas in program order) so no IDL/coder is needed. Verifies the full pipeline
// the public belief counter reads from real on-chain state.
import { createHash } from "node:crypto";
import {
  Connection, Keypair, PublicKey, Transaction, SystemProgram,
  TransactionInstruction, sendAndConfirmTransaction,
} from "@solana/web3.js";
import { readFileSync } from "node:fs";

const PROGRAM_ID = new PublicKey(process.env.VAULT_PROGRAM_ID);
const RPC = process.env.VAULT_RPC || "http://localhost:8899";
const MINT = new PublicKey(process.env.VAULT_SPX_MINT);
const KEYPAIR_FILE = process.env.VAULT_KEYPAIR || "/Users/leoguinan/.config/solana/devnet.json";

// # git-secret-ignore
const TOKEN_PROGRAM_ID = new PublicKey("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA");
// # git-secret-ignore
const ASSOCIATED_TOKEN_PROGRAM_ID = new PublicKey("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL");
const SYSTEM_PROGRAM_ID = SystemProgram.programId;

function discriminator(name) {
  return createHash("sha256").update(name).digest().subarray(0, 8);
}
function associatedAddress(mint, owner) {
  return PublicKey.findProgramAddressSync(
    [mint.toBuffer(), TOKEN_PROGRAM_ID.toBuffer(), owner.toBuffer()],
    ASSOCIATED_TOKEN_PROGRAM_ID,
  )[0];
}
function borshString(s) {
  const b = Buffer.from(s, "utf8");
  const len = Buffer.alloc(4); len.writeUInt32LE(b.length, 0);
  return Buffer.concat([len, b]);
}
function borshU64(n) { const b = Buffer.alloc(8); b.writeBigUInt64LE(BigInt(n), 0); return b; }
function borshI64(n) { const b = Buffer.alloc(8); b.writeBigInt64LE(BigInt(n), 0); return b; }

const createAtaIx = (payer, ata, mint, owner) =>
  new TransactionInstruction({
    programId: ASSOCIATED_TOKEN_PROGRAM_ID,
    keys: [
      { pubkey: payer, isSigner: true, isWritable: true },
      { pubkey: ata, isSigner: false, isWritable: true },
      { pubkey: mint, isSigner: false, isWritable: false },
      { pubkey: owner, isSigner: false, isWritable: false },
      { pubkey: SYSTEM_PROGRAM_ID, isSigner: false, isWritable: false },
      { pubkey: TOKEN_PROGRAM_ID, isSigner: false, isWritable: false },
    ],
    data: Buffer.alloc(0),
  });

const initializeIx = (vault, authority, payer) =>
  new TransactionInstruction({
    programId: PROGRAM_ID,
    keys: [
      { pubkey: vault, isSigner: false, isWritable: true },
      { pubkey: MINT, isSigner: false, isWritable: false },
      { pubkey: authority, isSigner: false, isWritable: false },
      { pubkey: payer, isSigner: true, isWritable: true },
      { pubkey: SYSTEM_PROGRAM_ID, isSigner: false, isWritable: false },
    ],
    data: discriminator("global:initialize"),
  });

const lockIx = ({ vault, vouch, vaultAta, fromAta, authority }, amount, lockSeconds, mission) =>
  new TransactionInstruction({
    programId: PROGRAM_ID,
    keys: [
      { pubkey: vault, isSigner: false, isWritable: false },
      { pubkey: vouch, isSigner: false, isWritable: true },
      { pubkey: MINT, isSigner: false, isWritable: false },
      { pubkey: vaultAta, isSigner: false, isWritable: true },
      { pubkey: fromAta, isSigner: false, isWritable: true },
      { pubkey: authority, isSigner: true, isWritable: true },
      { pubkey: TOKEN_PROGRAM_ID, isSigner: false, isWritable: false },
      { pubkey: SYSTEM_PROGRAM_ID, isSigner: false, isWritable: false },
    ],
    data: Buffer.concat([
      discriminator("global:lock"), borshU64(amount), borshI64(lockSeconds), borshString(mission),
    ]),
  });

async function main() {
  const secret = JSON.parse(readFileSync(KEYPAIR_FILE, "utf8"));
  const signer = Keypair.fromSecretKey(Uint8Array.from(secret));
  const connection = new Connection(RPC, "confirmed");
  const authority = signer.publicKey;

  const [vault] = PublicKey.findProgramAddressSync([Buffer.from("vault")], PROGRAM_ID);
  const [vouch] = PublicKey.findProgramAddressSync([Buffer.from("vouch"), authority.toBuffer()], PROGRAM_ID);
  const vaultAta = process.env.VAULT_ATA ? new PublicKey(process.env.VAULT_ATA) : associatedAddress(MINT, vault);
  const fromAta = process.env.FROM_ATA ? new PublicKey(process.env.FROM_ATA) : associatedAddress(MINT, authority);

  console.log("program:  ", PROGRAM_ID.toBase58());
  console.log("mint:     ", MINT.toBase58());
  console.log("authority:", authority.toBase58());
  console.log("vault PDA:", vault.toBase58());
  console.log("vouch PDA:", vouch.toBase58());
  console.log("vaultAta: ", vaultAta.toBase58());
  console.log("fromAta:  ", fromAta.toBase58());

  // (vault ATA created externally via `spl-token create-account --owner <vaultPDA>`)
  // 1. initialize vault (idempotent — skip if already initialized)
  const existingVault = await connection.getAccountInfo(vault);
  if (existingVault) {
    console.log("vault already initialized, skipping initialize");
  } else {
    const initTx = new Transaction().add(initializeIx(vault, authority, authority));
    const tx2 = await sendAndConfirmTransaction(connection, initTx, [signer]);
    console.log("initialize tx:", tx2);
  }

  // 3. lock 250,000 SPX for 7 days
  const amount = 250000, days = 7;
  const lockTx = new Transaction().add(
    lockIx({ vault, vouch, vaultAta, fromAta, authority }, amount, days * 86400, "marvin genesis"),
  );
  const tx3 = await sendAndConfirmTransaction(connection, lockTx, [signer]);
  console.log("lock tx:", tx3);

  // 4. read back the vouch account (raw bytes)
  const acct = await connection.getAccountInfo(vouch);
  if (!acct) throw new Error("vouch account missing");
  const d = acct.data;
  const missionLen = d.readUInt32LE(8 + 32);
  console.log("on-chain vouch:", JSON.stringify({
    authority: new PublicKey(d.subarray(8, 40)).toBase58(),
    mission: d.subarray(44, 44 + missionLen).toString("utf8"),
    amount: d.readBigUInt64LE(44 + missionLen).toString(),
    unlockTime: Number(d.readBigInt64LE(44 + missionLen + 8)),
    active: d[44 + missionLen + 16],
  }, null, 2));
  console.log("SMOKE_LOCK_OK");
}

main().catch((e) => { console.error("SMOKE_LOCK_FAIL:", e); process.exit(1); });
