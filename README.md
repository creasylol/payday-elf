# 🎄 Payday Elf — Accepted ≠ Paid

> A personal agent on a Fly.io Sprite that watches my GitHub bounty work
> through the GitHub connector, tells me exactly how much
> accepted-but-unpaid money stands between me and rent + school fees,
> and drafts the polite nudge when a maintainer goes quiet — without my
> GitHub token ever entering the Sprite.

Built for **Fly.io Hack-mas** (26 Dec 2026 – 1 Jan 2027).
Grand prize $2,500 · Second $1,500 · Ugliest Sweater $1,000.
Yes, the sweater is intentional. The ledger underneath is serious.

## The true story

600L student in Enugu, Nigeria. #1 contributor on the Crust bounty board:
**13 slots accepted, 3.25 SOL promised, 0 paid.** Rent ₦300,000 expired,
school fees ₦276,600 due. Every freelancer and bounty hunter on Earth
knows this exact gap. Payday Elf makes it visible, countable, and
impossible to confuse with money in hand.

## What it does

1. **Promised-vs-Paid Scoreboard** — accepted 3.25 SOL vs paid 0 SOL,
   THE GAP highlighted, converted to ₦ at an editable SOL rate.
2. **Rent Panic Meter** — coverage of rent+fees by pending money, and a
   panic percentage that only reaches zero when payment actually lands.
3. **GitHub connector check** — one click checks watched work through
   the Sprites connector gateway and classifies maintainer events:
   accepted / paid / hold / activation / claim.
4. **Quiet-maintainer nudge draft** — polite, thanks-first, copy-button
   only. **Never auto-posts.** The human posts, or nobody does.
5. **Persistent memory** — slots, events, nudges in JSON on the Sprite
   disk, surviving sleep/restart.

## Architecture

```
Browser ──HTTPS──> Sprite (this app, Python stdlib http.server)
                      │
                      ├─ data/state.json   (persistent ledger)
                      │
                      └─ GITHUB_CONNECTOR_GATEWAY_URL
                              │  (Fly gateway injects credential)
                              ▼
                         GitHub API
```

- **Python standard library only.** No dependencies, no LLM key, no
  model subscription. Deterministic agent logic that runs anywhere.
- **Connector proof:** this repo contains no GitHub token, no
  Authorization header, and no credential of any kind. The agent calls
  `GITHUB_CONNECTOR_GATEWAY_URL`; Fly's Sprites gateway holds the
  GitHub credential and injects it outside the Sprite. `/api/state`
  reports `"token_in_sprite": false`.
- **Demo mode:** without the gateway env var, checks return clearly
  labelled fictional maintainer events so judges can click everything.

## Run locally

```bash
python3 app.py            # http://localhost:8080
python3 -m unittest discover -s tests -v
```

## Deploy to a Sprite

1. Create a Fly.io account (skip the card; $1 welcome credit, no card
   required to start).
2. Create a Sprite; add the **GitHub connector** (OAuth consent),
   grant it to this Sprite only.
3. Copy `app.py` (+ `tests/`, this README) into the Sprite.
4. Set env: `PORT=8080`,
   `GITHUB_CONNECTOR_GATEWAY_URL=<gateway URL from connector setup>`,
   `GITHUB_CONNECTOR_WATCH_QUERY=<watched-work query>`.
5. Run `python3 app.py`; make the Sprite URL public for the demo link.
6. Verify: `/health` ok, scoreboard loads, connector check classifies
   a real event, `/api/state` shows `token_in_sprite: false`.
7. After judging (4–7 Jan): destroy the Sprite to prevent charges.

## 60-second demo script

1. "13 accepted. 0 paid. This is my rent." — scoreboard + panic meter.
2. Click **Check GitHub** — maintainer event classified live via the
   connector. "My token is not in this machine. Fly's gateway holds it."
3. Copy the polite nudge. "The elf drafts. I decide. It never posts."
4. Update the SOL rate — coverage bar moves. "Accepted is not paid.
   The elf knows the difference, even when boards don't."

## Screenshots

<!-- TODO before submission: add screenshots/01-scoreboard.png,
     02-panic-meter.png, 03-connector-check.png, 04-nudge.png -->

## Honesty box

- Seed figures are the owner's real Crust ledger at build time
  (13 × 0.25 SOL accepted unpaid, claim In review, rent/fees as above).
- SOL→₦ rate is a manual field, not a live oracle. Edit it; the elf
  does arithmetic, not prophecy.
- Demo-mode events are fictional and labelled DEMO MODE in the UI.
