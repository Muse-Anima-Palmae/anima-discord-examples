#!/usr/bin/env python3
"""Discord REST helper: the "mouth and eyes" half of an agent bot.

Standard library only. Token source: DISCORD_BOT_TOKEN env, or a token
file (DISCORD_TOKEN_FILE, default ~/.config/discord-bot/token, mode
600). The Authorization header is "Bot <token>"; if your stored value
already carries the "Bot " prefix, it is not doubled.

On HTTP 429 this stops and reports instead of retrying: a rate limit
is a signal to back off, not to push through another route.
"""
import argparse, json, os, sys
import urllib.error, urllib.parse, urllib.request

API_BASE = "https://discord.com/api/v10"
TOKEN_FILE = os.path.expanduser(
    os.environ.get("DISCORD_TOKEN_FILE", "~/.config/discord-bot/token"))
USER_AGENT = "DiscordBot (agent-bot-example, 0.1)"


def token():
    t = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    if not t and os.path.exists(TOKEN_FILE):
        t = open(TOKEN_FILE).read().strip()
    if not t:
        raise SystemExit("no token: set DISCORD_BOT_TOKEN or write " + TOKEN_FILE)
    return t if t.startswith("Bot ") else "Bot " + t


def check_id(value, label):
    if not value.isdigit():
        raise SystemExit(f"{label} must be a numeric Discord ID")
    return value


def call(method, path, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"User-Agent": USER_AGENT, "Authorization": token()}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        API_BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            if response.status == 204:
                return {"ok": True, "status": 204}
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")[:1000]
        if error.code == 429:
            raise SystemExit(
                f"Discord API rate limited (429), stopping: {body}") from error
        raise SystemExit(f"Discord API HTTP {error.code}: {body}") from error


def compact(m):
    return {
        "id": m["id"],
        "author": (m.get("author") or {}).get("username"),
        "author_id": (m.get("author") or {}).get("id"),
        "bot": bool((m.get("author") or {}).get("bot")),
        "ts": m.get("timestamp"),
        "content": m.get("content"),
        "attachments": [a.get("url") for a in m.get("attachments") or []],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("me", help="Read the bot user")
    sub.add_parser("guilds", help="List guilds the bot belongs to")

    channels = sub.add_parser("channels", help="List channels in a guild")
    channels.add_argument("--guild-id", required=True)

    messages = sub.add_parser("messages", help="Read recent channel messages")
    messages.add_argument("--channel-id", required=True)
    messages.add_argument("--limit", type=int, default=20)
    messages.add_argument("--after", help="Only messages after this message ID")

    send = sub.add_parser("send", help="Send a message to a channel")
    send.add_argument("--channel-id", required=True)
    send.add_argument("--content", required=True)
    send.add_argument("--reply-to", help="Message ID to reply to")

    edit = sub.add_parser("edit", help="Edit one of the bot's own messages")
    edit.add_argument("--channel-id", required=True)
    edit.add_argument("--message-id", required=True)
    edit.add_argument("--content", required=True)

    typing = sub.add_parser("typing", help="Trigger typing indicator (~10s)")
    typing.add_argument("--channel-id", required=True)

    react = sub.add_parser("react", help="Add a reaction to a message")
    react.add_argument("--channel-id", required=True)
    react.add_argument("--message-id", required=True)
    react.add_argument("--emoji", required=True,
                      help="Unicode emoji, or name:id for a custom emoji")

    delete = sub.add_parser("delete", help="Delete one of the bot's own messages")
    delete.add_argument("--channel-id", required=True)
    delete.add_argument("--message-id", required=True)

    args = parser.parse_args()
    if args.cmd == "me":
        result = call("GET", "/users/@me")
    elif args.cmd == "guilds":
        result = call("GET", "/users/@me/guilds")
    elif args.cmd == "channels":
        check_id(args.guild_id, "guild-id")
        result = call("GET", f"/guilds/{args.guild_id}/channels")
    elif args.cmd == "messages":
        check_id(args.channel_id, "channel-id")
        query = f"?limit={args.limit}"
        if args.after:
            check_id(args.after, "after")
            query += f"&after={args.after}"
        result = [compact(m) for m in
                  call("GET", f"/channels/{args.channel_id}/messages{query}")]
    elif args.cmd == "send":
        check_id(args.channel_id, "channel-id")
        payload = {"content": args.content}
        if args.reply_to:
            check_id(args.reply_to, "reply-to")
            payload["message_reference"] = {"message_id": args.reply_to}
        result = compact(call(
            "POST", f"/channels/{args.channel_id}/messages", payload))
    elif args.cmd == "edit":
        check_id(args.channel_id, "channel-id")
        check_id(args.message_id, "message-id")
        result = compact(call(
            "PATCH",
            f"/channels/{args.channel_id}/messages/{args.message_id}",
            {"content": args.content}))
    elif args.cmd == "typing":
        check_id(args.channel_id, "channel-id")
        result = call("POST", f"/channels/{args.channel_id}/typing")
    elif args.cmd == "react":
        check_id(args.channel_id, "channel-id")
        check_id(args.message_id, "message-id")
        emoji = urllib.parse.quote(args.emoji, safe="")
        result = call(
            "PUT",
            f"/channels/{args.channel_id}/messages/{args.message_id}"
            f"/reactions/{emoji}/@me")
    elif args.cmd == "delete":
        check_id(args.channel_id, "channel-id")
        check_id(args.message_id, "message-id")
        result = call(
            "DELETE",
            f"/channels/{args.channel_id}/messages/{args.message_id}")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
