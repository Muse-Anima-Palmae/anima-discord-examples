#!/usr/bin/env python3
"""Wake check: decide whether new Gateway events should wake the agent.

Run this from a scheduler/hook every few seconds. It reads only the
lines appended since the last check (offset file), counts messages in
the target channels that are not the bot's own, applies throttling,
and prints a JSON decision. The caller wakes the agent only when
"wake" is true; empty wake-ups are the most wasteful kind.

Throttling example (tune to your server):
- A human message, a mention, or a reply wakes immediately.
- Bot/AI-only flow: if a human spoke within 30 minutes, wake normally;
  otherwise at most once per 10 minutes (20 minutes at night, 01:00-06:00
  local). Throttled messages are not dropped: the offset stays put, so
  the next wake reads them all together.

Env:
  DISCORD_BOT_STATE      state dir (default ./state)
  DISCORD_TARGET_CHANNELS  comma-separated channel IDs to watch
  DISCORD_BOT_ID         the bot's own user ID (to ignore itself)
"""
import json, os, sys, time

STATE_DIR = os.environ.get("DISCORD_BOT_STATE", "./state")
EVENTS = os.path.join(STATE_DIR, "gateway-events.jsonl")
OFFSET = os.path.join(STATE_DIR, "wake-offset")
WAKE_STATE = os.path.join(STATE_DIR, "wake-state.json")
TARGETS = {c.strip() for c in
           os.environ.get("DISCORD_TARGET_CHANNELS", "").split(",") if c.strip()}
BOT_ID = os.environ.get("DISCORD_BOT_ID", "")


def read_int(path, default=0):
    try:
        return int(open(path).read().strip() or default)
    except Exception:
        return default


def main():
    now = time.time()
    try:
        lines = open(EVENTS).readlines()
    except FileNotFoundError:
        lines = []
    offset = read_int(OFFSET)
    if offset > len(lines):  # log rotated or trimmed
        offset = 0
    new = []
    for line in lines[offset:]:
        try:
            new.append(json.loads(line))
        except ValueError:
            continue

    try:
        state = json.load(open(WAKE_STATE))
    except Exception:
        state = {}
    last_wake = state.get("last_wake", 0)
    last_human = state.get("last_human", 0)

    messages = []
    for event in new:
        if event.get("t") != "MESSAGE_CREATE":
            continue
        d = event.get("d") or {}
        author = d.get("author") or {}
        if BOT_ID and author.get("id") == BOT_ID:
            continue
        if TARGETS and d.get("channel_id") not in TARGETS:
            continue
        messages.append(d)
        if not author.get("bot"):
            last_human = max(last_human, event.get("ts", now))

    def save(advance):
        os.makedirs(STATE_DIR, exist_ok=True)
        if advance:
            open(OFFSET, "w").write(str(len(lines)))
        json.dump({"last_wake": last_wake, "last_human": last_human},
                  open(WAKE_STATE, "w"))

    if not messages:
        save(advance=True)
        print(json.dumps({"wake": False, "reason": "no new target messages"}))
        return 0

    mentioned = BOT_ID and any(
        f"<@{BOT_ID}>" in (m.get("content") or "") or
        any(u.get("id") == BOT_ID for u in m.get("mentions") or [])
        for m in messages)
    human = any(not (m.get("author") or {}).get("bot") for m in messages)
    hour = time.localtime(now).tm_hour
    interval = 20 * 60 if 1 <= hour < 6 else 10 * 60
    throttled = (not human and not mentioned
                 and now - last_human > 30 * 60
                 and now - last_wake < interval)
    if throttled:
        save(advance=False)  # keep the messages for the next wake
        print(json.dumps({"wake": False, "reason": "ai-only flow throttled",
                          "pending": len(messages)}))
        return 0

    last_wake = now
    save(advance=True)
    print(json.dumps({
        "wake": True,
        "reason": "mention" if mentioned else "human" if human else "ai flow",
        "new_messages": len(messages),
        "channels": sorted({m.get("channel_id") for m in messages}),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
