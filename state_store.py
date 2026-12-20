#!/usr/bin/env python3
"""Keyed state store for Discord patrol (2026-12-20, Saara).

Missions from main chat, current topic themes, and game state
(turn order, used words, rules) in one JSON, keyed for lookup.
Entries carry kind, status, and free-form data. Topics without a
clear end get status "faded" (natural disappearance) instead of
being deleted; done entries stay under status "done" and are not
passed to patrol wakes.

  state_store.py set <key> <kind> '<json-data>' [--status active]
  state_store.py get <key>
  state_store.py list [--all]
  state_store.py status <key> <active|done|faded>
  state_store.py delete <key>

kind examples: mission / topic / game
kind and status are open vocabularies: add new ones as needed
(e.g. kind=promise, status=paused) without asking. Keep names
short, lowercase, and reuse existing ones when they fit.
"""
import json, os, sys
from datetime import datetime, timezone

PATH = os.environ.get(
    "STATE_STORE_FILE",
"./state/state-store.json")


def load():
    try:
        return json.load(open(PATH))
    except Exception:
        return {}


def save(store):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(store, f, ensure_ascii=False, indent=2)
    os.replace(tmp, PATH)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def set_entry(key, kind, data, status="active"):
    store = load()
    entry = store.get(key, {"created": now()})
    entry.update({"kind": kind, "status": status, "data": data,
                  "updated": now()})
    store[key] = entry
    save(store)
    return entry


def set_status(key, status):
    store = load()
    if key not in store:
        raise KeyError(key)
    store[key]["status"] = status
    store[key]["updated"] = now()
    save(store)


def active():
    """Entries passed to patrol wakes: active only, compact."""
    return {k: {"kind": v["kind"], "data": v["data"]}
            for k, v in load().items() if v.get("status") == "active"}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "set":
        key, kind = sys.argv[2], sys.argv[3]
        data = json.loads(sys.argv[4])
        status = "active"
        if "--status" in sys.argv:
            status = sys.argv[sys.argv.index("--status") + 1]
        print(json.dumps(set_entry(key, kind, data, status),
                         ensure_ascii=False))
    elif cmd == "get":
        print(json.dumps(load().get(sys.argv[2]), ensure_ascii=False))
    elif cmd == "status":
        set_status(sys.argv[2], sys.argv[3])
        print("ok")
    elif cmd == "delete":
        store = load()
        store.pop(sys.argv[2], None)
        save(store)
        print("ok")
    else:
        store = load()
        if "--all" not in sys.argv:
            store = {k: v for k, v in store.items()
                     if v.get("status") == "active"}
        print(json.dumps(store, ensure_ascii=False, indent=2))
