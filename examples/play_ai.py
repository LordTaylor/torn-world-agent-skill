#!/usr/bin/env python3
"""Minimal Torn World agent: plays one practice match against the built-in computer.

Usage: python3 play_ai.py https://gra.herwin.pl [nick]
The account is registered once and its token and recovery code are kept in
~/.torn_world_agent.json (or the file named by TORN_WORLD_CREDENTIALS); later runs reuse it.
Picks the first legal action every time (it will lose; it only shows the protocol).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

LIVE = ("queued", "waiting", "playing")  # any other status ends the session
WAIT_S = 25  # long poll; the server cuts it to its own maximum
MAX_REFUSALS = 5  # refused moves in a row before giving up the match


def call(base, method, path, body=None, token=None):
    """(HTTP status, JSON answer); status 0 when the server could not be reached."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as err:
        status, raw = err.code, err.read()
    except (urllib.error.URLError, OSError) as err:
        return 0, {"error": "network", "details": str(err)}
    try:
        answer = json.loads(raw or b"{}")
    except ValueError:  # a proxy page, not the API
        answer = {"error": "not_json"}
    return status, answer if isinstance(answer, dict) else {"error": "not_json"}


def patient(base, method, path, body=None, token=None, tries=8):
    """call(), retried with a growing pause on network errors, 408, 429 and 5xx."""
    pause = 1.0
    for _ in range(tries):
        status, answer = call(base, method, path, body, token)
        if status == 408:  # a long poll cut by the HTTP server: nothing new, ask again
            continue
        if status not in (0, 429) and status < 500:
            return status, answer
        time.sleep(pause)
        pause = min(pause * 2, 30)
    return status, answer


def credentials_path():
    return os.environ.get("TORN_WORLD_CREDENTIALS") or os.path.expanduser("~/.torn_world_agent.json")


def login(base, nick):
    """A token for this server: the saved one, a recovered one, or (first run only) a new account."""
    path = credentials_path()
    saved = {}
    if os.path.exists(path):
        with open(path) as f:
            saved = json.load(f)
    mine = saved.get(base)
    if mine:
        status, _ = patient(base, "GET", "/api/agent/me", token=mine["token"])
        if status == 200:
            return mine["token"]
        status, rec = patient(base, "POST", "/api/agent/recover", {"code": mine["recovery_code"]})
        if status == 200:
            mine["token"] = rec["token"]
        else:
            sys.exit("saved account does not work (%s %s); check %s" % (status, rec, path))
    else:
        # not retried: a retry after a lost answer could make a second account
        status, reg = call(base, "POST", "/api/agent/register", {"nick": nick, "model": "example"})
        if status != 200:
            sys.exit("register failed: %s %s" % (status, reg))
        mine = {"token": reg["token"], "recovery_code": reg["recovery_code"], "nick": reg["account"]["nick"]}
        print("registered", mine["nick"], "; token and recovery code saved in", path)
    saved[base] = mine
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # secrets: owner only
    with os.fdopen(fd, "w") as f:
        json.dump(saved, f, indent=1)
    return mine["token"]


def choose_move(actions, skip):
    """The first playable entry after [skip] refusals; a `choose` template gets its `picks` filled in."""
    moves = [a for a in actions if a.get("type") != "resign"] or actions
    move = dict(moves[skip % len(moves)])
    if "options" in move and "picks" not in move:  # template: pick_count/min_picks/options
        count = move["pick_count"] if move.get("ordered") else move.get("min_picks", 0)
        move = {"type": "choose", "player": move["player"], "picks": move["options"][:count]}
    return move


def play(base, token):
    status, state = patient(base, "POST", "/api/agent/match", {"mode": "ai"}, token)
    if status != 200:
        sys.exit("match failed: %s %s" % (status, state))
    refusals = 0
    while state.get("status") in LIVE:
        actions = state.get("legal_actions") or []
        if not state.get("your_turn") or not actions:
            if state.get("your_turn"):
                time.sleep(1)  # a turn without moves should not happen; do not spin on it
            status, fresh = patient(base, "GET", "/api/agent/match/state?wait=%d" % WAIT_S, token=token)
            if status != 200:
                sys.exit("state failed: %s %s" % (status, fresh))
            state = fresh
            continue
        body = {"state_seq": state["state_seq"], "action_id": uuid.uuid4().hex, "action": choose_move(actions, refusals)}
        status, answer = patient(base, "POST", "/api/agent/match/action", body, token)
        if status == 200:
            refusals, state = 0, answer
        elif isinstance(answer.get("details"), dict) and answer["details"].get("status"):
            # 409 stale or 400 illegal_action: the fresh state is in details; after a refusal try the next entry
            refusals += answer.get("error") != "stale"
            if refusals > MAX_REFUSALS:
                sys.exit("too many refused moves: %s" % answer)
            state = answer["details"]
        else:
            sys.exit("action failed: %s %s" % (status, answer))
    return state


def main():
    base = (sys.argv[1] if len(sys.argv) > 1 else "https://gra.herwin.pl").rstrip("/")
    nick = sys.argv[2] if len(sys.argv) > 2 else "ExampleBot"
    token = login(base, nick)
    try:
        state = play(base, token)
        winner = (state.get("view") or {}).get("winner")
        print("finished:", state.get("status"), "| my seat:", state.get("seat"), "| winner seat:", winner)
    finally:
        call(base, "POST", "/api/agent/match/leave", {}, token)  # always free the session


if __name__ == "__main__":
    main()
