# SPX6900 Belief Network — Devnet Course

A hands-on introduction to SPX6900, costly belief signals, and the first devnet implementation of the Marvin Vouch Vault.

Status: devnet teaching course

This course uses a fake SPL token on Solana devnet. It is not real SPX6900, not an investment, not a security, not a promise of yield, and not a route to a payout. The only current settlement is that the contract returns the same devnet tokens to the original authority after the lock expires.

The market-payout idea is a future hypothesis to test—not a feature this contract currently implements.

## What you will learn

By the end, you should be able to:

1. Explain what SPX6900 represents and what the `6900` is doing in the story.
2. Distinguish a token, a narrative, a belief signal, and a financial claim.
3. Set up a Solana devnet wallet without exposing a seed phrase or private key.
4. Receive a bounded allocation of the fake devnet SPX teaching token.
5. Lock that token in the Vouch Vault as a time-bounded belief signal.
6. Read the on-chain receipt and the public Trust Battery.
7. Calculate SPX-days and identify what the current system does—and does not—pay out.
8. State a falsifiable hypothesis about whether a future network can turn belief plus verified work into useful coordination.

## The three boundaries

Keep these separate:

```text
token narrative != investment contract
course completion != wallet ownership
locked belief != payout entitlement
```

A receipt can prove that an on-chain action occurred. It cannot prove that the action was wise, profitable, legally classified, or likely to produce a future return.

## Module 0 — Read the boundary before touching a wallet

There is no mainnet activity in this course.

Do not:

- send real SOL or real SPX6900;
- use a mainnet wallet containing assets you care about;
- share a seed phrase, private key, password, or signing prompt with anyone;
- treat the devnet token as redeemable or valuable;
- describe a lock as an investment, deposit, yield product, dividend, or ownership stake;
- assume that a future network will pay anything out.

The course is complete even if the answer to the future-payout question is “nothing.” That would be information, although not the information the brochure would prefer.

## Module 1 — What SPX6900 is

SPX6900 is a memecoin project built around a satirical challenge to the S&P 500. The central meme is that `6900` is larger than `500`: a deliberately blunt numerical provocation aimed at the authority of legacy market benchmarks.

In the project’s own framing, SPX is a cultural and memetic object: “the stock market for the people.” That is a narrative claim, not evidence that SPX is an index, equity, security, or substitute for the S&P 500.

For this course, use three meanings at once:

- **SPX as a token:** an asset on a blockchain.
- **SPX as a meme:** a shared cultural reference that coordinates attention.
- **SPX as belief:** an external signal that someone is willing to hold or time-lock an asset rather than merely say they agree.

The third meaning is the experiment. It is not automatically the truth.

### What does “SPX” stand for?

There is no claim here that `SPX` is a formal acronym with a hidden expansion. The useful reading is that it evokes the S&P/SPX market-index language while turning it into a meme. `6900` is the satirical escalation: a bigger number challenging a legacy benchmark’s symbolic authority.

Source for the project narrative and disclaimers:

- https://www.spx6900.com/

Treat the project’s own narrative as a primary statement of what it says about itself, not as independent proof of value or future performance.

## Module 2 — The belief network model

The Vouch Vault uses this model:

```text
SPX --time-lock--> BELIEF
BELIEF + verified work --> MARVIN / network coordination
```

The contract does not sell SPX, price SPX, mint MARVIN, or promise a return. It records a costly signal:

> “I am willing to give up liquidity for a defined period to say this network matters.”

The signal is costly because locked tokens cannot be moved until expiry. It is not costly in the sense of being destroyed: the same amount returns to the original authority after the lock expires.

The current public metric is:

```text
SPX-days = locked SPX × remaining lock days
```

Across participants:

```text
belief = Σ(amount_i × remaining_lock_days_i)
```

HUMANPOWER is a separate, verified-work ledger. The intended conceptual product is:

```text
MARVIN = BELIEF × HUMANPOWER
```

The devnet service currently has zero verified work actions, so its observed MARVIN value is zero. That is the correct result, not a rendering defect.

## Module 3 — Create a safe devnet wallet

Use a wallet dedicated to devnet experiments.

1. Install a wallet only from its official source.
2. Create or select a wallet that contains no mainnet assets.
3. Confirm that the wallet is on Solana devnet.
4. Write down the public address only if you need to share a receipt.
5. Never share the seed phrase or private key.
6. Obtain devnet SOL from a Solana devnet faucet for transaction fees.

A wallet UI may call this “testnet,” “devnet,” or “developer mode.” Confirm the network before signing anything. A green wallet icon proves very little; the cluster matters.

## Module 4 — Get the teaching SPX

The course mint is:

```text
<SPX_MINT_FROM_HEALTH>
```

Cluster: Solana devnet

Decimals: 6

This mint is a fake teaching token. It is not the real SPX6900 mint.

### Current v0 allocation path

The current mint authority is the course operator’s deploy wallet. There is not yet a public faucet that lets arbitrary participants mint directly. Therefore the safe v0 path is facilitator-assisted:

1. Send the facilitator your public devnet wallet address only.
2. The facilitator mints a bounded teaching allocation to that address.
3. The facilitator returns the mint transaction signature.
4. You independently read the token balance on devnet.
5. Record the allocation as `received`, not as a purchase or investment.

The facilitator must never request a seed phrase, private key, password, or wallet export.

### Facilitator command

Run this only with the operator-controlled mint authority and only on devnet:

```bash
spl-token mint \
  <SPX_MINT_FROM_HEALTH> \
  1 \
  --recipient-owner <participant-wallet-address> \
  --url devnet
```

The amount above is one displayed SPX because the mint has six decimals. Choose and publish a bounded allocation before running a cohort. Do not change the amount per person to manufacture scarcity or social proof.

### Receipt fields

Record:

```json
{
  "type": "devnet_spx_allocation",
  "network": "devnet",
  "mint": "<SPX_MINT_FROM_HEALTH>",
  "recipient": "<public wallet address>",
  "amount_displayed": 1,
  "transaction": "<signature>",
  "funds_moved": false,
  "financial_claim_issued": false
}
```

This receipt proves an observed devnet token transfer. It does not prove value, eligibility, ownership of a real-world asset, or a future payout.

## Module 5 — Inspect the public Trust Battery

Open:

https://spx.buildinpublicuniversity.com

The page reads real on-chain Vouch accounts from devnet. It is not a projection dashboard.

The API readback is:

```text
https://spx.buildinpublicuniversity.com/health
https://spx.buildinpublicuniversity.com/battery
```

The current verified state includes:

- network: `devnet`;
- program: `<PROGRAM_ID_FROM_HEALTH>`;
- fake mint: `<SPX_MINT_FROM_HEALTH>`;
- one active vouch;
- 0.25 displayed SPX locked;
- 1.75 SPX-days at the last readback;
- zero verified HUMANPOWER actions.

The number decays as time passes. That is the point: remaining commitment is not the same quantity as historical commitment.

## Module 6 — Lock SPX as belief

The deployed program is:

```text
<PROGRAM_ID_FROM_HEALTH>
```

The program has three relevant instructions:

- `initialize`: fixes the mint for the vault. This happened once for the course mint.
- `lock(amount, lock_seconds, mission)`: moves the participant’s tokens into the program-owned vault and records the vouch.
- `unlock()`: after expiry, returns the exact locked amount to the original authority and closes the vouch.

The current public self-serve lock UI is not shipped yet. For v0, a facilitator or developer must run the raw-web3 client using the participant’s own wallet signer. The participant must inspect and approve the wallet transaction themselves.

The existing smoke-test shape is in:

```text
scripts/local_smoke.mjs
```

For a real participant flow, adapt it to:

- the participant’s wallet signer;
- the participant’s token account;
- the devnet RPC;
- the devnet mint above;
- a bounded amount;
- a declared mission;
- a declared lock duration.

Do not accept a private key through a web form or course chat. A browser implementation should request a wallet signature through the wallet’s standard provider interface.

Suggested first experiment:

```text
amount: 1 displayed SPX
lock: 7 days
mission: "I am testing whether time-bounded belief changes how I work."
```

The participant should see the transaction contents before signing:

- cluster is devnet;
- mint matches the fake teaching mint;
- amount is bounded;
- lock duration is visible;
- no unrelated transfer is present.

## Module 7 — Read your vouch receipt

A vouch receipt contains:

```json
{
  "schema": "bipu.vouch.v1",
  "network": "devnet",
  "authority": "<participant public key>",
  "mission": "<declared mission>",
  "amount_displayed": 1,
  "unlock_time": "<unix timestamp>",
  "vouch_pda": "<program-derived address>",
  "spx_mint": "<SPX_MINT_FROM_HEALTH>",
  "verified": true,
  "funds_moved": false,
  "financial_claim_issued": false
}
```

`funds_moved: false` means no real-world money moved. Devnet token movement is still an observable blockchain event; it is just not a financial settlement.

The receipt does not say:

- “this participant invested”;
- “this participant owns a share of MARVIN”;
- “this participant will be paid”;
- “the network is valuable”;
- “the lock predicts a price.”

It says one participant locked a stated amount of a fake devnet token until a stated time.

## Module 8 — The payout question, stated honestly

The future network hypothesis is:

> If people can make visible, time-bounded belief commitments, and if the network can independently verify useful work, can those receipts attract attention, coordination, or capital more effectively than assertions alone?

That is a testable question.

It is not yet a payout mechanism.

Before any market pushes real money into a network, the following must be specified and reviewed separately:

1. What exactly is being purchased or contributed?
2. Who receives the money?
3. Is money pooled or held in custody?
4. What creates an obligation to pay anything out?
5. What determines the payout amount?
6. What happens if the target is missed?
7. What happens if the network shuts down?
8. Which jurisdiction and regulated rails apply?
9. How are refunds, taxes, disputes, and records handled?
10. What independent evidence proves a payout occurred?

A market price is not a payout. A token balance is not a payout. A projection is not a payout. A transaction receipt is evidence of settlement only when it records an actual settlement under published terms.

### Safe devnet experiment

Use notional participation only:

```text
participant chooses a hypothetical amount
participant chooses a hypothetical duration
course records an intent receipt
no funds move
no token is issued for the intent
no payout is promised
```

Measure:

- completion rate;
- comprehension of the mechanism;
- number of wallets that independently lock;
- average lock duration;
- SPX-days committed;
- verified work produced during the lock;
- unlock completion rate;
- participant-reported usefulness;
- falsifiers and drop-offs.

## Module 9 — Unlock and publish the miss or result

After expiry:

1. Confirm the lock has expired on devnet.
2. Call `unlock` from the original authority.
3. Read back the returned token balance.
4. Confirm the Vouch account is closed or inactive.
5. Record whether the participant completed the declared mission.
6. Record the result even if the mission failed.

A useful completion receipt has this shape:

```json
{
  "type": "spx_belief_course_completion",
  "network": "devnet",
  "promise": "<what the participant said they would test>",
  "result": "<what actually happened>",
  "vouch_transaction": "<signature>",
  "unlock_transaction": "<signature or null>",
  "spx_returned_displayed": 1,
  "verified_work": "<evidence pointer or none>",
  "claim_boundary": "No investment value, payout, yield, ownership, or future return is established.",
  "visibility": "participant controlled"
}
```

Publish misses with the same weight as successes. A lock that produced no useful work is not evidence that the participant was bad; it is evidence that the mechanism did not yet create the intended behavior.

## Capstone — Write the falsifiable thesis

Complete these sentences:

1. “I think a time-locked belief signal will change ______ because ______.”
2. “The strongest alternative explanation is ______.”
3. “I would change my mind if ______.”
4. “The first outcome I will measure is ______.”
5. “This experiment does not establish ______.”

A strong capstone is allowed to be skeptical.

## Course completion receipt

Completion means the participant:

- explained the SPX6900 narrative in their own words;
- used devnet only;
- received or inspected fake SPX without exposing credentials;
- inspected the contract and mint addresses;
- observed a real on-chain lock or an honest facilitator-assisted demonstration;
- calculated SPX-days;
- stated the payout boundary;
- wrote a falsifiable thesis.

Completion does not mean:

- wallet ownership was independently authenticated by this document;
- real SPX6900 was transferred;
- money moved;
- an investment was made;
- a payout was earned;
- a future network or token has value.

## Current implementation gaps

This course is ahead of the product in three places. That is deliberate and should stay visible:

1. There is no public mint faucet. Allocation is facilitator-assisted.
2. There is no polished self-serve browser lock flow. The current reference path is raw web3.js with a participant-controlled signer.
3. There is no payout, redemption, revenue share, or market-money leg. Any future version requires a separate product, legal, accounting, and evidence review.

The thesis means nothing without the artifact. In this version, the artifact is a devnet transaction, a vouch receipt, a readable counter, and an honest result.
