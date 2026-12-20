#!/usr/bin/env python3
"""Shared short-term state between chats and Discord patrol (2026-12-20).

One line per current fact: what is in progress, what was decided, what is
waiting. Written from any chat or patrol run, read by poll_prep on wake.
Entries expire after 48h; newest 12 kept. Not a diary, not memory."""
import json, os, sys
from datetime import datetime, timezone, timedelta

PATH = os.environ.get("SHARED_NOW_FILE", "./state/shared-now.jsonl")
JST = timezone(timedelta(hours=9))
TTL = timedelta(hours=48)
MAX = 12

def load():
    try:
        rows = [json.loads(l) for l in open(PATH) if l.strip()]
    except Exception:
        return []
    now = datetime.now(timezone.utc)
    rows = [r for r in rows
            if now - datetime.fromisoformat(r["ts"]) < TTL]
    return rows[-MAX:]

def save(rows):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

def add(source, text):
    rows = load()
    rows.append({"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "source": source, "text": text})
    save(rows[-MAX:])

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "add":
        add(sys.argv[2], " ".join(sys.argv[3:]))
        print("ok")
    elif cmd == "clear":
        save([])
        print("ok")
    else:
        for r in load():
            t = datetime.fromisoformat(r["ts"]).astimezone(JST)
            print(f"{t:%m/%d %H:%M} [{r['source']}] {r['text']}")
