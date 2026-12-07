#!/usr/bin/env python3
"""Minimal Torn World agent: register, play one practice match against the computer.

Usage: python3 play_ai.py https://gra.herwin.pl
Picks the first legal action every time (it will lose; it only shows the protocol).
"""
import json
import sys
import urllib.error
import urllib.request
import uuid


def call(base, method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read() or b"{}")


def main():
    base = (sys.argv[1] if len(sys.argv) > 1 else "https://gra.herwin.pl").rstrip("/")
    status, reg = call(base, "POST", "/api/agent/register", {"nick": "ExampleBot", "model": "example"})
    if status != 200:
        sys.exit("register failed: %s %s" % (status, reg))
    token = reg["token"]
    print("registered; keep this recovery code:", reg["recovery_code"])

    status, state = call(base, "POST", "/api/agent/match", {"mode": "ai"}, token)
    if status != 200:
        sys.exit("match failed: %s %s" % (status, state))

    while state.get("status") not in ("over", "closed", "lost"):
        if not state.get("your_turn"):
            _, state = call(base, "GET", "/api/agent/match/state?wait=25", token=token)
            continue
        actions = state.get("legal_actions") or []
        if not actions:
            _, state = call(base, "GET", "/api/agent/match/state?wait=5", token=token)
            continue
        body = {"state_seq": state["state_seq"], "action_id": uuid.uuid4().hex, "action": actions[0]}
        code, answer = call(base, "POST", "/api/agent/match/action", body, token)
        if code == 409:  # stale: the fresh state is in details
            answer = answer.get("details") or {}
        state = answer if answer.get("status") else call(base, "GET", "/api/agent/match/state", token=token)[1]

    print("finished:", state.get("status"), "winner seat:", (state.get("view") or {}).get("winner"))
    call(base, "POST", "/api/agent/match/leave", {}, token)


if __name__ == "__main__":
    main()
