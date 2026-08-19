#!/usr/bin/env python3
"""BELIEF x HUMANPOWER = MARVIN counter — reads on-chain Vouch accounts.

Parses Vouch PDAs from the marvin-vouch-vault program via the Solana RPC and
computes the public belief counter:

    believers         : distinct authorities with an active (locked) vouch
    spx_locked        : sum of active locked amounts (raw units)
    spx_locked_display: same in human SPX (6 decimals)
    spx_days          : sum of amount x remaining_lock_days for active vouches
    humanpower        : NOT on-chain here; merged off-chain (verified work)

The program's Vouch account is allocated at a fixed 122 bytes:

    [8  discriminator]                       Anchor account discriminator
    [32 authority]                           lock authority Pubkey
    [4  mission_len + mission (<=64)]        String (4-byte borsh length prefix
                                             is part of the 64-byte space)
    [8  amount]      u64 locked SPX
    [8  unlock_time] i64 expiry (unix)
    [1  active]      u8  1 = locked, 0 = closed
    [1  bump]        u8  PDA bump

Total: 8 + 32 + 64 + 8 + 8 + 1 + 1 = 122 bytes.  The getProgramAccounts
dataSize filter must be 122.

Honest boundary: this reads REAL on-chain locks. Until the program is deployed
and people actually lock SPX, every number is zero. It never fabricates belief.
"""
import argparse
import base58
import base64
import hashlib
import json
import sys
import urllib.request
from datetime import datetime, timezone

# Anchor account discriminator = first 8 bytes of sha256("account:<Name>")
def discriminator(name: str) -> bytes:
    return hashlib.sha256(f"account:{name}".encode()).digest()[:8]


VOUCH_DISC = discriminator("Vouch")
VOUCH_DATA_SIZE = 8 + 32 + 64 + 8 + 8 + 1 + 1  # 122


def parse_vouch(data: bytes, pubkey: str) -> dict:
    """Parse a Vouch account per the borsh layout above."""
    assert data[:8] == VOUCH_DISC, f"bad discriminator for {pubkey}"
    assert len(data) >= VOUCH_DATA_SIZE, f"short account for {pubkey}"
    off = 8
    authority = base58.b58encode(data[off : off + 32]).decode()
    off += 32
    mlen = int.from_bytes(data[off : off + 4], "little")
    off += 4
    mission = data[off : off + mlen].decode(errors="replace")
    off += mlen
    amount = int.from_bytes(data[off : off + 8], "little")
    off += 8
    unlock_time = int.from_bytes(data[off : off + 8], "little", signed=True)
    off += 8
    active = data[off]
    off += 1
    bump = data[off]
    return {
        "pubkey": pubkey,
        "authority": authority,
        "mission": mission,
        "amount": amount,
        "unlock_time": unlock_time,
        "active": active,
        "bump": bump,
    }


def get_program_accounts(rpc: str, program_id: str, data_size: int) -> list:
    """getProgramAccounts filtered by the Vouch account data size."""
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "getProgramAccounts",
        "params": [
            program_id,
            {"encoding": "base64", "filters": [{"dataSize": data_size}]},
        ],
    }
    req = urllib.request.Request(
        rpc,
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.load(r)
    if "error" in resp:
        raise RuntimeError(f"rpc error: {resp['error']}")
    return resp.get("result") or []


def load_humanpower(hp_path) -> dict:
    """Merge an off-chain humanpower ledger (verified work actions).

    File shape (schema bipu.humanpower.v1):
        {"actions": [{"authority": "...", "action": "string", "count": int,
                       "verified": true}, ...]}
    Only `verified: true` actions count. Returns sums keyed by authority and a
    grand total. If the file is missing or malformed, returns zeros rather than
    fabricating work.
    """
    zeros = {"actions": 0, "by_authority": {}, "verified": True}
    if not hp_path:
        return zeros
    try:
        with open(hp_path) as f:
            doc = json.load(f)
    except (OSError, ValueError):
        # Missing/unparseable ledger => no claim of work, never fabricated.
        return {**zeros, "error": f"unreadable humanpower ledger: {hp_path}"}
    actions = doc.get("actions", [])
    by_auth = {}
    total = 0
    for a in actions:
        if not a.get("verified"):
            continue
        auth = a.get("authority", "unknown")
        n = int(a.get("count", 0))
        by_auth[auth] = by_auth.get(auth, 0) + n
        total += n
    return {"actions": total, "by_authority": by_auth, "verified": True}


def compute_counter(
    vouches: list,
    spx_decimals: int = 6,
    now: int | None = None,
    humanpower: dict | None = None,
):
    now = now if now is not None else int(datetime.now(timezone.utc).timestamp())
    active = [v for v in vouches if v["active"] == 1]
    believers = len({v["authority"] for v in active})
    spx_locked = sum(v["amount"] for v in active)
    divisor = 10 ** spx_decimals
    spx_days = sum(
        v["amount"] * max(v["unlock_time"] - now, 0) / 86400 / divisor
        for v in active
    )
    hp = humanpower or {"actions": 0, "by_authority": {}}
    return {
        "schema": "bipu.belief-counter.v1",
        "as_of": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "belief": {
            "believers": believers,
            "spx_locked": spx_locked,
            "spx_locked_display": round(spx_locked / divisor, 6),
            "spx_days": round(spx_days, 1),
        },
        "humanpower": {
            "verified_actions": hp.get("actions", 0),
            "verified": hp.get("verified", False),
        },
        "marvin": believers * hp.get("actions", 0),
        "verified": True,  # belief read from real on-chain state
    }


def main() -> int:
    p = argparse.ArgumentParser(description="Read BELIEF counter from on-chain Vouch accounts")
    p.add_argument("--rpc", default="https://api.mainnet-beta.solana.com")
    p.add_argument("--program", default="HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR")  # git-secret-ignore
    p.add_argument("--spx-mint", default="J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr")  # git-secret-ignore
    p.add_argument("--spx-decimals", type=int, default=6)
    p.add_argument("--humanpower", default=None, help="path to bipu.humanpower.v1 ledger json")
    p.add_argument("--data-size", type=int, default=VOUCH_DATA_SIZE)
    p.add_argument("--debug", action="store_true")
    args = p.parse_args()

    accounts = get_program_accounts(args.rpc, args.program, args.data_size)
    vouches = []
    for a in accounts:
        raw = a["account"]["data"][0] if isinstance(a["account"]["data"], list) else a["account"]["data"]
        data = base64.b64decode(raw)
        try:
            vouches.append(parse_vouch(data, a["pubkey"]))
        except AssertionError as e:
            if args.debug:
                print(f"skip {a['pubkey']}: {e}", file=sys.stderr)

    counter = compute_counter(
        vouches, args.spx_decimals, humanpower=load_humanpower(args.humanpower)
    )
    counter["program_id"] = args.program
    counter["spx_mint"] = args.spx_mint
    print(json.dumps(counter, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
