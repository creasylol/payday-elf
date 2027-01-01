#!/usr/bin/env python3
"""Payday Elf — Accepted != Paid.

A personal agent for Fly.io Hack-mas. Python stdlib only, no dependencies,
no LLM key. Runs on a Sprite (hardware-isolated Linux computer) and uses
the GitHub Sprites connector: Fly holds the GitHub credential in its
gateway, the agent calls the gateway, and no GitHub token ever enters
this process, this repo, or the Sprite filesystem.

Env vars (set by the Sprite/connector setup, never hard-coded):
  GITHUB_CONNECTOR_GATEWAY_URL  e.g. https://gateway.example/github
  GITHUB_CONNECTOR_WATCH_QUERY  search query for watched work
  PORT                          default 8080
  PAYDAY_ELF_STATE              state file path (default data/state.json)

Without the gateway URL the agent runs in DEMO MODE with fictional
maintainer events, so judges can click everything safely.
"""
import json
import os
import re
import threading
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
STATE_PATH = Path(os.environ.get("PAYDAY_ELF_STATE", ROOT / "data" / "state.json"))
LOCK = threading.Lock()

SLOTS = ["crust-108-t1", "SVMN-B03", "CQ-01", "CL-01", "BTC-R3", "BOT-04",
         "BOT-05", "LIB-04", "BOT-06", "CV-GP-02", "CV-GP-03", "CV-GP-05",
         "PO-AUTH-01"]


def seed_state():
    now = datetime.now(timezone.utc).isoformat()
    return {
        "agent": "Payday Elf",
        "owner_story": "600L student, Enugu. Crust #1 contributor. "
                       "13 accepted, 0 paid. Rent expired.",
        "rent_ngn": 300000,
        "fees_ngn": 276600,
        "sol_price_ngn": 90000,  # editable field; user sets live rate
        "slots": [{"id": s, "amount_sol": 0.25, "status": "accepted_unpaid",
                   "claim": "In review" if s == "crust-108-t1" else "not submitted",
                   "last_maintainer_at": now} for s in SLOTS],
        "events": [{"at": now, "kind": "seed",
                    "text": "13 slots accepted. 0 paid. Elf awakens."}],
        "nudges": [],
    }


def load_state():
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    state = seed_state()
    save_state(state)
    return state


def save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(STATE_PATH)


def scoreboard(state):
    accepted = round(sum(s["amount_sol"] for s in state["slots"]
                         if s["status"].startswith("accepted")
                         or s["status"] == "paid"), 4)
    paid = round(sum(s["amount_sol"] for s in state["slots"]
                     if s["status"] == "paid"), 4)
    gap = round(accepted - paid, 4)
    owed_ngn = state["rent_ngn"] + state["fees_ngn"]
    pending_ngn = round(gap * state["sol_price_ngn"])
    coverage = round(100 * pending_ngn / owed_ngn, 1) if owed_ngn else 0
    # Panic: coverage is good, but unpaid + expired rent is the panic.
    if paid >= accepted and accepted > 0:
        panic, label = 0, "PAID. Elf does a little dance."
    elif coverage >= 100:
        panic, label = 55, "Covered on paper. Paper does not pay rent."
    elif coverage >= 50:
        panic, label = 75, "Half the mountain. Still no money in hand."
    elif coverage > 0:
        panic, label = 90, "Rent expired. Fees coming. Elf is sweating tinsel."
    else:
        panic, label = 100, "FULL PANIC. Accepted is not paid."
    return {"accepted_sol": accepted, "paid_sol": paid, "gap_sol": gap,
            "owed_ngn": owed_ngn, "pending_ngn": pending_ngn,
            "coverage_pct": coverage, "panic_pct": panic, "panic_label": label,
            "slots_accepted": len(state["slots"]),
            "slots_paid": sum(1 for s in state["slots"] if s["status"] == "paid")}


KEYWORDS = [
    ("paid", r"\b(paid|payment confirmed|payout sent|tx confirmed)\b"),
    ("accepted", r"\b(accepted|acceptance|merged|approved)\b"),
    ("hold", r"\b(hold|revision required|changes requested|blocked)\b"),
    ("activation", r"\b(activated|activation|selected|next slot)\b"),
    ("claim", r"\b(claim|in review|portal)\b"),
]


def classify(text):
    low = (text or "").lower()
    for kind, pat in KEYWORDS:
        if re.search(pat, low):
            return kind
    return "note"


DEMO_EVENTS = [
    "Maintainer: scoped acceptance confirmed, reward unchanged, unpaid.",
    "Maintainer: claim reported In review; patience appreciated.",
    "Maintainer: we look forward to discussing a distinct next review.",
    "Board sync: 150 accepted, 0 paid. Elf updates the scoreboard.",
]


def github_check(state):
    """Check watched GitHub work via the Sprites connector gateway.

    Live mode: GET {GITHUB_CONNECTOR_GATEWAY_URL}/search/issues?q=...
    The gateway injects the GitHub credential; this code sends NO token.
    Demo mode: fictional maintainer events, clearly labelled.
    Returns (mode, new_events).
    """
    gateway = os.environ.get("GITHUB_CONNECTOR_GATEWAY_URL", "").rstrip("/")
    now = datetime.now(timezone.utc).isoformat()
    events = []
    if gateway:
        query = os.environ.get("GITHUB_CONNECTOR_WATCH_QUERY",
                               "creasylol Crust accepted")
        url = f"{gateway}/search/issues?q={urllib.parse.quote(query)}"
        req = urllib.request.Request(url, headers={"Accept": "application/json",
                                                   "User-Agent": "payday-elf"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
            items = payload.get("items", []) if isinstance(payload, dict) else []
            for item in items[:10]:
                text = f"{item.get('title','')} {item.get('state','')}"
                events.append({"at": now, "kind": classify(text),
                               "text": f"GitHub via connector: {text.strip()}"})
            if not events:
                events.append({"at": now, "kind": "note",
                               "text": "Connector check: no new watched items."})
            mode = "live (GitHub connector gateway, no token in Sprite)"
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            events.append({"at": now, "kind": "error",
                           "text": f"Connector check failed safely: {exc}"})
            mode = "live (connector unreachable, state preserved)"
    else:
        idx = len(state["events"]) % len(DEMO_EVENTS)
        text = DEMO_EVENTS[idx]
        events.append({"at": now, "kind": classify(text),
                       "text": f"DEMO MODE (fictional): {text}"})
        mode = "demo (set GITHUB_CONNECTOR_GATEWAY_URL for live connector)"
    state["events"].extend(events)
    state["events"] = state["events"][-100:]
    return mode, events


def quiet_slots(state, hours=24):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    out = []
    for s in state["slots"]:
        try:
            last = datetime.fromisoformat(s["last_maintainer_at"])
        except (ValueError, KeyError):
            continue
        if s["status"] != "paid" and last < cutoff:
            out.append(s["id"])
    return out


def nudge_draft(state, slot_id=None):
    sb = scoreboard(state)
    slot = slot_id or (quiet_slots(state) or [state["slots"][-1]["id"]])[0]
    return (
        f"Legend, thank you again for {slot}. It is accepted and in the "
        f"queue — once it lands I am ready for the next slot same day. "
        f"For context I have {sb['slots_accepted']} accepted / "
        f"{sb['gap_sol']} SOL pending / {sb['paid_sol']} paid so far, and "
        f"rent is due, so any timing update helps me plan. No pressure on "
        f"the amount, just visibility. Please keep me in mind for more "
        f"work — I want to keep this pace going. 🦞"
    )


HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Payday Elf — Accepted ≠ Paid</title>
<style>
body{font-family:"Comic Sans MS","Comic Neue",cursive;background:#0b3d1e;color:#fff8dc;
margin:0;padding:16px;background-image:repeating-linear-gradient(45deg,#0b3d1e 0 24px,#7a0c0c 24px 48px)}
.wrap{max-width:920px;margin:auto;background:#123d22;border:6px dashed gold;border-radius:24px;padding:20px}
h1{font-size:2.4em;text-shadow:3px 3px #c00;margin:.1em 0}
.lights span{display:inline-block;width:16px;height:16px;border-radius:50%;margin:3px;animation:blink 1s infinite alternate}
.lights span:nth-child(3n){background:red}.lights span:nth-child(3n+1){background:gold;animation-delay:.3s}
.lights span:nth-child(3n+2){background:#4f4;animation-delay:.6s}
@keyframes blink{from{opacity:.25;transform:scale(.8)}to{opacity:1;transform:scale(1.15)}}
.tinsel{height:10px;background:repeating-linear-gradient(90deg,gold 0 8px,silver 8px 16px,red 16px 24px);border-radius:5px}
.card{background:#fff8dc;color:#222;border-radius:16px;padding:16px;margin:14px 0;border:4px dotted #c00}
.big{font-size:2em;font-weight:bold}.gap{color:#c00}.paid{color:#087f23}
.meter{height:34px;background:#ddd;border-radius:17px;overflow:hidden;border:3px solid #222}
.fill{height:100%;background:repeating-linear-gradient(45deg,#c00 0 16px,gold 16px 32px);transition:width .6s}
button{font:inherit;background:#c00;color:#fff;border:3px solid gold;border-radius:14px;padding:10px 18px;cursor:pointer}
input{font:inherit;padding:8px;border-radius:10px}table{width:100%;border-collapse:collapse}
td,th{border-bottom:1px dashed #999;padding:6px;text-align:left}textarea{width:100%;font:inherit}
.badge{background:gold;color:#222;border-radius:10px;padding:2px 10px;font-weight:bold}
</style></head><body><div class="wrap">
<div class="lights" aria-hidden="true">__LIGHTS__</div>
<h1>🎄 Payday Elf 🧝</h1><p class="big">Accepted ≠ Paid</p>
<p>__STORY__</p><p><span class="badge">Mode: __MODE__</span>
<span class="badge">GitHub token in Sprite: NONE (connector gateway holds it)</span></p>
<div class="tinsel"></div>
<section class="card"><h2>📋 Promised vs Paid Scoreboard</h2>
<p class="big">Promised/accepted: __ACCEPTED__ SOL (__SLOTS__ slots)<br>
<span class="paid">Actually paid: __PAID__ SOL</span><br>
<span class="gap">THE GAP: __GAP__ SOL ≈ ₦__PENDING__</span></p>
<p>Rent ₦__RENT__ (expired) + fees ₦__FEES__ = ₦__OWED__ owed.
Pending covers <b>__COVERAGE__%</b> — on paper.</p></section>
<section class="card"><h2>😱 Rent Panic Meter: __PANIC__%</h2>
<div class="meter"><div class="fill" style="width:__PANIC__%"></div></div>
<p><b>__PANIC_LABEL__</b></p>
<form method="post" action="/api/rate"><label>SOL price ₦
<input name="sol_price_ngn" type="number" min="1" value="__SOL_PRICE__"></label>
<button>Update rate</button></form></section>
<section class="card"><h2>🔌 Check GitHub (connector)</h2>
<form method="post" action="/api/check"><button>Check watched work now</button></form>
<ul>__EVENTS__</ul></section>
<section class="card"><h2>💌 Polite Nudge Draft (never auto-posts)</h2>
<textarea id="nudge" rows="6">__NUDGE__</textarea>
<button onclick="navigator.clipboard.writeText(document.getElementById('nudge').value);this.textContent='Copied! You post it yourself.'">Copy nudge</button></section>
<section class="card"><h2>🎁 The 13 Slots</h2><table>
<tr><th>Slot</th><th>Amount</th><th>Status</th><th>Claim</th></tr>__ROWS__</table></section>
<div class="tinsel"></div><p>Built for Fly.io Hack-mas on a Sprite. Ugly sweater, serious ledger.</p>
</div></body></html>"""


def render(state, mode="demo"):
    sb = scoreboard(state)
    fmt = lambda n: f"{n:,}"
    rows = "".join(f"<tr><td>{s['id']}</td><td>{s['amount_sol']} SOL</td>"
                   f"<td>{s['status']}</td><td>{s['claim']}</td></tr>"
                   for s in state["slots"])
    events = "".join(f"<li>[{e['kind']}] {e['text']}</li>"
                     for e in reversed(state["events"][-8:]))
    html = (HTML.replace("__LIGHTS__", "<span></span>" * 36)
            .replace("__STORY__", state["owner_story"])
            .replace("__MODE__", mode)
            .replace("__ACCEPTED__", str(sb["accepted_sol"]))
            .replace("__PAID__", str(sb["paid_sol"]))
            .replace("__GAP__", str(sb["gap_sol"]))
            .replace("__PENDING__", fmt(sb["pending_ngn"]))
            .replace("__RENT__", fmt(state["rent_ngn"]))
            .replace("__FEES__", fmt(state["fees_ngn"]))
            .replace("__OWED__", fmt(sb["owed_ngn"]))
            .replace("__COVERAGE__", str(sb["coverage_pct"]))
            .replace("__PANIC__", str(sb["panic_pct"]))
            .replace("__PANIC_LABEL__", sb["panic_label"])
            .replace("__SOL_PRICE__", str(state["sol_price_ngn"]))
            .replace("__SLOTS__", str(sb["slots_accepted"]))
            .replace("__EVENTS__", events)
            .replace("__NUDGE__", nudge_draft(state))
            .replace("__ROWS__", rows))
    return html


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, body, ctype="text/html; charset=utf-8", code=200):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        with LOCK:
            state = load_state()
            if path == "/api/state":
                payload = {"scoreboard": scoreboard(state), "state": state,
                           "connector_configured": bool(
                               os.environ.get("GITHUB_CONNECTOR_GATEWAY_URL")),
                           "token_in_sprite": False}
                self._send(json.dumps(payload, indent=2), "application/json")
            elif path == "/health":
                self._send(json.dumps({"ok": True, "agent": "Payday Elf"}),
                           "application/json")
            elif path in ("/", "/api/rate", "/api/check"):
                mode = ("live connector" if os.environ.get(
                    "GITHUB_CONNECTOR_GATEWAY_URL") else "demo")
                self._send(render(state, mode))
            else:
                self._send("Elf not found 🎄", code=404)

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode()) if length else {}
        with LOCK:
            state = load_state()
            if path == "/api/check":
                mode, _ = github_check(state)
                save_state(state)
                self._send(render(state, mode))
            elif path == "/api/rate":
                try:
                    state["sol_price_ngn"] = max(1, int(form["sol_price_ngn"][0]))
                    save_state(state)
                except (KeyError, ValueError):
                    pass
                self._send(render(state))
            elif path == "/api/nudge":
                draft = nudge_draft(state, form.get("slot", [None])[0])
                state["nudges"].append({"at": datetime.now(timezone.utc).isoformat(),
                                        "draft": draft, "posted": False})
                save_state(state)
                self._send(json.dumps({"draft": draft, "auto_posted": False}),
                           "application/json")
            else:
                self._send("Elf not found 🎄", code=404)


def main():
    port = int(os.environ.get("PORT", "8080"))
    load_state()
    print(f"Payday Elf on http://0.0.0.0:{port}  state={STATE_PATH}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
