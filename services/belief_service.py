"""BELIEF x HUMANPOWER = MARVIN — public counter service.

Wraps scripts/belief_counter.py as a FastAPI service so the counter can be
hosted (e.g. on a VPS) and read by anyone. Reads REAL on-chain Vouch accounts;
until the program is deployed and SPX is actually locked, it returns zeros
(never fabricated).

Config via env:
  VAULT_RPC           default https://api.mainnet-beta.solana.com
  VAULT_PROGRAM_ID    default HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR  # git-secret-ignore
  VAULT_SPX_MINT      default J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr  # git-secret-ignore
  VAULT_SPX_DECIMALS  default 6
  VAULT_HUMANPOWER    optional path to a bipu.humanpower.v1 ledger
"""
import os
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from scripts.belief_counter import (
    compute_counter,
    get_program_accounts,
    load_humanpower,
    parse_vouch,
    VOUCH_DATA_SIZE,
)
import base64

app = FastAPI(title="BELIEF x HUMANPOWER = MARVIN counter", version="0.1.0")

PROGRAM_ID = os.environ.get("VAULT_PROGRAM_ID", "HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR")
RPC = os.environ.get("VAULT_RPC", "https://api.mainnet-beta.solana.com")
SPX_MINT = os.environ.get("VAULT_SPX_MINT", "J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr")
SPX_DECIMALS = int(os.environ.get("VAULT_SPX_DECIMALS", "6"))
HUMANPOWER = os.environ.get("VAULT_HUMANPOWER") or None


def _read_vouches() -> list:
    accounts = get_program_accounts(RPC, PROGRAM_ID, VOUCH_DATA_SIZE)
    vouches = []
    for a in accounts:
        raw = a["account"]["data"][0] if isinstance(a["account"]["data"], list) else a["account"]["data"]
        data = base64.b64decode(raw)
        try:
            vouches.append(parse_vouch(data, a["pubkey"]))
        except AssertionError:
            continue
    return vouches


@app.get("/health")
def health():
    return {"status": "ok", "program_id": PROGRAM_ID}


@app.get("/belief")
def belief():
    """Return the current on-chain belief counter (real state, honest zeros)."""
    vouches = _read_vouches()
    counter = compute_counter(vouches, SPX_DECIMALS, humanpower=load_humanpower(HUMANPOWER))
    counter["program_id"] = PROGRAM_ID
    counter["spx_mint"] = SPX_MINT
    return JSONResponse(counter)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
