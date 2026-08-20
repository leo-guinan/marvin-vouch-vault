#!/usr/bin/env python3
"""SPX Trust Battery — public trust-battery page + belief counter for the
marvin-vouch-vault program.

The SPX->MARVIN vouch locks SPX as a costly belief signal. This service exposes
that as a battery: charge = committed SPX-days (amount x remaining lock days,
in human SPX units) toward a stated graduation threshold. Mirrors the BIPU
Trust Vault battery design (green gradient fill + cap + goal line).

Honest boundary: reads REAL on-chain Vouch accounts via the Solana RPC. Until
the program is deployed and SPX is actually locked, every number is zero — it
never fabricates belief. This is the same rule as the trust vault: support /
belief that isn't real is not shown as real.

Endpoints:
    GET /health            ok + program/mint
    GET /battery           committed_spx_days / threshold / percent / contributors
    GET /                  battery HTML page (self-contained, no external deps)

Config via env:
    VAULT_NETWORK       display label (default mainnet-beta; set devnet explicitly)
    VAULT_RPC           default https://api.mainnet-beta.solana.com
    VAULT_PROGRAM_ID    default HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR  # git-secret-ignore
    VAULT_SPX_MINT      default J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr  # git-secret-ignore
    VAULT_SPX_DECIMALS  default 6
    SPX_DAYS_THRESHOLD  default 365.0  (SPX-days to reach a full battery)
    VAULT_HUMANPOWER    optional path to a bipu.humanpower.v1 verified-work ledger
"""
from __future__ import annotations

import base64
import base58
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import urllib.request
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

PROGRAM_ID = os.environ.get("VAULT_PROGRAM_ID", "HwGW3TjeEv5QQamu8s5QmH7gAMDr3NiCi4FKzxwTT1KR")
RPC = os.environ.get("VAULT_RPC", "https://api.mainnet-beta.solana.com")
SPX_MINT = os.environ.get("VAULT_SPX_MINT", "J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr")
NETWORK = os.environ.get("VAULT_NETWORK", "mainnet-beta")
SPX_DECIMALS = int(os.environ.get("VAULT_SPX_DECIMALS", "6"))
THRESHOLD_DAYS = float(os.environ.get("SPX_DAYS_THRESHOLD", "365"))
HUMANPOWER = os.environ.get("VAULT_HUMANPOWER") or None
REGISTRY_PATH = Path(os.environ.get(
    "GAME_REGISTRY_PATH",
    str(Path(__file__).with_name("data") / "game_registry.sqlite3"),
))

VOUCH_DISC = hashlib.sha256(b"account:Vouch").digest()[:8]
VOUCH_DATA_SIZE = 8 + 32 + 64 + 8 + 8 + 1 + 1  # 122

app = FastAPI(title="SPX Trust Battery", version="0.1.0")


class GameReceiptRequest(BaseModel):
    wallet: str
    duration_days: int
    consent: bool


class RevokeReceiptRequest(BaseModel):
    receipt_id: str
    management_token: str


def _init_registry() -> None:
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(REGISTRY_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS game_registry (
                receipt_id TEXT PRIMARY KEY,
                wallet TEXT NOT NULL,
                duration_days INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                management_token_hash TEXT NOT NULL UNIQUE,
                revoked_at TEXT
            )
        """)


def _valid_wallet(wallet: str) -> bool:
    try:
        return len(base58.b58decode(wallet)) == 32
    except ValueError:
        return False


_init_registry()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _get_vouches() -> list[dict]:
    body = {
        "jsonrpc": "2.0", "id": 1, "method": "getProgramAccounts",
        "params": [PROGRAM_ID, {"encoding": "base64", "filters": [{"dataSize": VOUCH_DATA_SIZE}]}],
    }
    req = urllib.request.Request(
        RPC, data=json.dumps(body).encode(),
        headers={"content-type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            resp = json.load(r)
    except Exception as e:
        raise RuntimeError(f"rpc error: {e}")
    if "error" in resp:
        raise RuntimeError(f"rpc error: {resp['error']}")
    accounts = resp.get("result") or []
    vouches = []
    for a in accounts:
        raw = a["account"]["data"][0] if isinstance(a["account"]["data"], list) else a["account"]["data"]
        data = base64.b64decode(raw)
        if data[:8] != VOUCH_DISC:
            continue
        off = 8
        authority = base58.b58encode(data[off:off + 32]).decode(); off += 32
        mlen = int.from_bytes(data[off:off + 4], "little"); off += 4
        mission = data[off:off + mlen].decode(errors="replace"); off += mlen
        amount = int.from_bytes(data[off:off + 8], "little"); off += 8
        unlock_time = int.from_bytes(data[off:off + 8], "little", signed=True); off += 8
        active = data[off]
        vouches.append({"authority": authority, "mission": mission, "amount": amount,
                        "unlock_time": unlock_time, "active": active})
    return vouches


def _humanpower_actions() -> int:
    if not HUMANPOWER:
        return 0
    try:
        with open(HUMANPOWER) as f:
            doc = json.load(f)
        return sum(int(a.get("count", 0)) for a in doc.get("actions", []) if a.get("verified"))
    except (OSError, ValueError):
        return 0


def _battery() -> dict:
    now = int(datetime.now(timezone.utc).timestamp())
    vouches = _get_vouches()
    active = [v for v in vouches if v["active"] == 1]
    believers = len({v["authority"] for v in active})
    divisor = 10 ** SPX_DECIMALS
    spx_locked = sum(v["amount"] for v in active)
    spx_locked_display = round(spx_locked / divisor, 6)
    spx_days = round(
        sum(v["amount"] * max(v["unlock_time"] - now, 0) / 86400 / divisor for v in active), 2
    )
    percent = round((spx_days / THRESHOLD_DAYS) * 100, 1) if THRESHOLD_DAYS > 0 else 0.0
    hp = _humanpower_actions()
    return {
        "schema": "bipu.spx-battery.v1",
        "as_of": _now(),
        "network": NETWORK,
        "program_id": PROGRAM_ID,
        "spx_mint": SPX_MINT,
        "believers": believers,
        "spx_locked": spx_locked,
        "spx_locked_display": spx_locked_display,
        "committed_spx_days": spx_days,
        "threshold_spx_days": THRESHOLD_DAYS,
        "percent": percent,
        "humanpower_actions": hp,
        "marvin": believers * hp,
        "verified": True,  # read from real on-chain state
    }


@app.get("/health")
def health():
    return {"status": "ok", "network": NETWORK, "program_id": PROGRAM_ID, "spx_mint": SPX_MINT, "rpc": RPC}


@app.get("/battery")
def battery():
    try:
        return JSONResponse(_battery())
    except RuntimeError as e:
        return JSONResponse({"error": str(e), "verified": False}, status_code=502)


@app.post("/game-receipt")
def register_game_receipt(payload: GameReceiptRequest):
    """Opt-in registry for future devnet drops; no transfer occurs here."""
    if not payload.consent:
        raise HTTPException(status_code=400, detail="Explicit registry consent is required.")
    if not _valid_wallet(payload.wallet):
        raise HTTPException(status_code=400, detail="Enter a valid Solana public wallet address.")
    if payload.duration_days not in {1, 7, 30}:
        raise HTTPException(status_code=400, detail="Unsupported game duration.")

    receipt_id = f"spx-game-{secrets.token_urlsafe(12)}"
    management_token = secrets.token_urlsafe(24)
    token_hash = hashlib.sha256(management_token.encode()).hexdigest()
    created_at = _now()
    _init_registry()
    with sqlite3.connect(REGISTRY_PATH) as conn:
        conn.execute(
            "INSERT INTO game_registry(receipt_id, wallet, duration_days, created_at, management_token_hash) VALUES (?, ?, ?, ?, ?)",
            (receipt_id, payload.wallet, payload.duration_days, created_at, token_hash),
        )
    return {
        "schema": "bipu.spx-game-registry.v1",
        "receipt_id": receipt_id,
        "wallet": payload.wallet,
        "network": "devnet",
        "created_at": created_at,
        "registry_opt_in": True,
        "funds_moved": False,
        "financial_claim_issued": False,
        "drop_status": "not_configured",
        "management_token": management_token,
    }


@app.post("/game-receipt/revoke")
def revoke_game_receipt(payload: RevokeReceiptRequest):
    """Revoke a registry entry using the one-time management credential."""
    token_hash = hashlib.sha256(payload.management_token.encode()).hexdigest()
    with sqlite3.connect(REGISTRY_PATH) as conn:
        cursor = conn.execute(
            "UPDATE game_registry SET revoked_at = ? WHERE receipt_id = ? AND management_token_hash = ? AND revoked_at IS NULL",
            (_now(), payload.receipt_id, token_hash),
        )
    if cursor.rowcount != 1:
        raise HTTPException(status_code=404, detail="Receipt not found or already revoked.")
    return {"receipt_id": payload.receipt_id, "revoked": True, "future_drops": "disabled"}


@app.get("/", response_class=HTMLResponse)
def index():
    game_page = Path(__file__).with_name("spx_game.html")
    return HTMLResponse(game_page.read_text(encoding="utf-8"))


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SPX Trust Battery — charge it toward MARVIN</title>
<style>
  :root { --bg:#0d1117; --panel:#161b22; --line:#30363d; --fg:#e6edf3; --muted:#8b949e; --green:#2ecc71; --green2:#1a7f37; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;
         background:var(--bg); color:var(--fg); display:flex; justify-content:center; padding:48px 20px; }
  .card { width:100%; max-width:520px; background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:32px; }
  h1 { font-size:22px; margin:0 0 4px; }
  .sub { color:var(--muted); font-size:14px; margin:0 0 24px; }
  .row { display:flex; align-items:center; gap:12px; margin-bottom:8px; }
  .label { color:var(--muted); font-size:14px; }
  .battery { height:30px; background:#0b1220; border-radius:15px; overflow:hidden; border:1px solid var(--line); margin:8px 0; position:relative; }
  .battery-fill { height:100%; background:linear-gradient(90deg,var(--green2),var(--green)); width:0%; transition:width .6s ease; }
  .battery-cap { height:30px; width:7px; background:var(--line); border-radius:0 4px 4px 0; }
  .goal { color:var(--fg); font-size:15px; margin:12px 0 4px; font-weight:600; }
  .stats { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:20px; }
  .stat { background:var(--bg); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }
  .stat .n { font-size:20px; font-weight:700; }
  .stat .k { color:var(--muted); font-size:12px; margin-top:2px; }
  .note { color:var(--muted); font-size:12px; margin-top:20px; line-height:1.5; }
  .pct { font-size:34px; font-weight:800; margin-bottom:4px; }
</style>
</head>
<body>
  <div class="card">
    <h1>SPX Trust Battery</h1>
    <p class="sub">Lock SPX as a costly belief signal toward MARVIN. No SPX is ever sold — it returns at expiry.</p>
    <div class="network" id="network">Reading verified on-chain state</div>
    <div class="pct" id="pct">0%</div>
    <div class="row">
      <div class="battery" style="flex:1"><div class="battery-fill" id="fill"></div></div>
      <div class="battery-cap"></div>
    </div>
    <div class="goal" id="goal">Committed 0 SPX-days of 365 to charge the battery</div>
    <div class="stats">
      <div class="stat"><div class="n" id="sBelievers">0</div><div class="k">believers (wallets locking SPX)</div></div>
      <div class="stat"><div class="n" id="sLocked">0</div><div class="k">SPX locked</div></div>
      <div class="stat"><div class="n" id="sDays">0</div><div class="k">SPX-days committed</div></div>
      <div class="stat"><div class="n" id="sWork">0</div><div class="k">verified work actions</div></div>
    </div>
    <p class="note" id="note">Read from real on-chain state. Empty until the vault program is live and people actually lock SPX — that is the honest state, not a bug.</p>
    <p class="note">Program: <code id="program"></code><br>Mint: <code id="mint"></code></p>
  </div>
<script>
  const API = '/battery';
  async function load(){
    try {
      const r = await fetch(API);
      const b = await r.json();
      const network = b.network || 'unknown network';
      document.getElementById('network').textContent =
        network === 'devnet' ? 'DEVNET TEACHING TOKEN — not real SPX6900' : 'Network: ' + network;
      document.getElementById('program').textContent = b.program_id || 'unknown';
      document.getElementById('mint').textContent = b.spx_mint || 'unknown';
      const p = Math.min(100, Number(b.percent) || 0);
      document.getElementById('pct').textContent = p.toFixed(1) + '%';
      document.getElementById('fill').style.width = p + '%';
      document.getElementById('goal').textContent =
        'Committed ' + Number(b.committed_spx_days||0).toLocaleString() + ' SPX-days of ' +
        Number(b.threshold_spx_days||0).toLocaleString() + ' to charge the battery';
      document.getElementById('sBelievers').textContent = Number(b.believers||0).toLocaleString();
      document.getElementById('sLocked').textContent = Number(b.spx_locked_display||0).toLocaleString();
      document.getElementById('sDays').textContent = Number(b.committed_spx_days||0).toLocaleString();
      document.getElementById('sWork').textContent = Number(b.humanpower_actions||0).toLocaleString();
    } catch(e) {
      document.getElementById('note').textContent = 'Could not reach on-chain state: ' + e;
    }
  }
  load(); setInterval(load, 30000);
</script>
</body>
</html>
"""
