#!/usr/bin/env python3
"""Discord Gateway listener: appends events to a JSONL file.

This is the "ears" half of a Discord bot for an AI agent. It does not
decide anything; it only records events. A separate wake check
(wake_check.py) reads the log and decides whether to wake the agent,
and replies go out through the REST helper (rest.py).

Token source: DISCORD_BOT_TOKEN env, or a token file
(DISCORD_TOKEN_FILE, default ~/.config/discord-bot/token, mode 600).
The value is the raw bot token, with or without the "Bot " prefix.

Channel allowlist: DISCORD_CHANNEL_ALLOWLIST is a JSON object mapping
guild_id -> list of channel_ids. For guilds in the map, events from
other channels are dropped *before* logging, so their content never
reaches disk. Guilds not in the map are logged in full. An empty list
means "watch nothing in this guild" (a clean way to leave a server
without removing the bot).

Requires: pip install websockets
"""
import asyncio, json, os, sys, time

import websockets

STATE_DIR = os.environ.get("DISCORD_BOT_STATE", "./state")
EVENTS = os.path.join(STATE_DIR, "gateway-events.jsonl")
STATE = os.path.join(STATE_DIR, "gateway-state.json")
TOKEN_FILE = os.path.expanduser(
    os.environ.get("DISCORD_TOKEN_FILE", "~/.config/discord-bot/token"))

# GUILDS | GUILD_MESSAGES | GUILD_MESSAGE_REACTIONS | GUILD_MESSAGE_TYPING
# | MESSAGE_CONTENT (privileged: enable in the Developer Portal, or
# message text arrives empty) | GUILD_PRESENCES (privileged, optional;
# drop it if you do not need presence).
INTENTS = (1 << 0) | (1 << 9) | (1 << 10) | (1 << 11) | (1 << 15) | (1 << 8)
KEEP = {"MESSAGE_CREATE", "MESSAGE_UPDATE", "MESSAGE_DELETE",
        "MESSAGE_REACTION_ADD", "MESSAGE_REACTION_REMOVE",
        "THREAD_CREATE", "THREAD_UPDATE", "THREAD_DELETE",
        "TYPING_START", "PRESENCE_UPDATE", "READY", "RESUMED"}

try:
    CHANNEL_ALLOWLIST = {
        guild: set(channels)
        for guild, channels in json.loads(
            os.environ.get("DISCORD_CHANNEL_ALLOWLIST", "{}")).items()
    }
except (ValueError, AttributeError) as e:
    raise SystemExit(f"DISCORD_CHANNEL_ALLOWLIST is not guild->channels JSON: {e}")


def allowed(d):
    guild = d.get("guild_id")
    if guild not in CHANNEL_ALLOWLIST:
        return True
    return d.get("channel_id") in CHANNEL_ALLOWLIST[guild]


def token():
    t = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    if not t and os.path.exists(TOKEN_FILE):
        t = open(TOKEN_FILE).read().strip()
    return t.removeprefix("Bot ").strip()


def log(obj):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(EVENTS, "a") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


async def run():
    tok = token()
    if not tok:
        print("no token: set DISCORD_BOT_TOKEN or write " + TOKEN_FILE,
              file=sys.stderr)
        return 2
    session_id, seq, resume_url = None, None, None
    try:
        st = json.load(open(STATE))
        session_id, seq, resume_url = (st.get("session_id"), st.get("seq"),
                                       st.get("resume_url"))
    except Exception:
        pass
    backoff = 1
    while True:
        url = (resume_url or "wss://gateway.discord.gg") + "/?v=10&encoding=json"
        try:
            async with websockets.connect(url, max_size=2**22) as ws:
                hello = json.loads(await ws.recv())
                interval = hello["d"]["heartbeat_interval"] / 1000
                if session_id and seq is not None:
                    await ws.send(json.dumps({"op": 6, "d": {
                        "token": tok, "session_id": session_id, "seq": seq}}))
                else:
                    await ws.send(json.dumps({"op": 2, "d": {
                        "token": tok, "intents": INTENTS,
                        "properties": {"os": "linux", "browser": "agent-bot",
                                       "device": "agent-bot"}}}))

                async def heartbeat():
                    while True:
                        await asyncio.sleep(interval)
                        await ws.send(json.dumps({"op": 1, "d": seq}))

                hb = asyncio.create_task(heartbeat())
                try:
                    async for raw in ws:
                        msg = json.loads(raw)
                        if msg.get("s") is not None:
                            seq = msg["s"]
                        op, t, d = msg.get("op"), msg.get("t"), msg.get("d") or {}
                        if op == 0 and t in KEEP and allowed(d):
                            if t == "READY":
                                session_id = d.get("session_id")
                                resume_url = d.get("resume_gateway_url")
                                backoff = 1
                            log({"ts": time.time(), "t": t, "d": d})
                            os.makedirs(STATE_DIR, exist_ok=True)
                            json.dump({"session_id": session_id, "seq": seq,
                                       "resume_url": resume_url},
                                      open(STATE, "w"))
                        elif op == 7:  # reconnect requested
                            break
                        elif op == 9:  # invalid session
                            if not d:
                                session_id, seq = None, None
                            await asyncio.sleep(2)
                            break
                finally:
                    hb.cancel()
        except Exception as e:
            print(f"gateway error: {e!r}; retry in {backoff}s",
                  file=sys.stderr, flush=True)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)


if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
