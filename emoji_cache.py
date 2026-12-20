#!/usr/bin/env python3
"""Emoji appearance cache for the Discord patrol (2026-12-20).

Custom emoji reach the agent as `<:name:id>` text, not as images.
Unicode emoji arrive as characters, but Discord renders them as
Twemoji images, whose actual look the agent has not seen either.
The first time an emoji is seen (or after it expires), poll_prep
downloads the image once and hands it to the patrol agent, which
looks at it and records only the appearance here:

    python3 emoji_cache.py remember <id> <name> "<見た目>" [--animated]
    python3 emoji_cache.py remember-twemoji <char> "<見た目>"

Meaning ("what signal is this in the room") is deliberately not stored;
it drifts with context. Custom emoji are keyed by snowflake ID, never
by name, so same-name emoji from other servers do not collide.
Twemoji are keyed by codepoints (`twemoji:1f4a7`).
TTL is 1 day (Saara, 2026-12-20); expired entries are re-fetched only
when the emoji is seen again. `clear` wipes the cache on a whim.
"""
import json, os, re, sys, time, urllib.request

BASE = "./state"
CACHE = os.environ.get("EMOJI_APPEARANCE_CACHE",
                       os.path.join(BASE, "discord-emoji-appearances.json"))
IMAGE_DIR = os.environ.get("EMOJI_IMAGE_DIR",
                           os.path.join(BASE, "discord-emoji-images"))
TTL = 24 * 3600
MAX_UNKNOWN = 10
MAX_BYTES = 2 * 1024 * 1024
EMOJI_RE = re.compile(r"<(a)?:([A-Za-z0-9_]{2,32}):(\d{17,20})>")
# jdecked/twemoji is the maintained Twemoji fork; @latest covers newer
# Unicode emoji that the frozen twitter/twemoji 14.0.2 lacks (verified
# 2026-12-20 with 1f6dc). Discord renders Unicode emoji as Twemoji.
TWEMOJI_BASE = ("https://cdn.jsdelivr.net/gh/jdecked/twemoji@latest"
                "/assets/72x72/")

# Unicode emoji sequences: flags, keycaps, base + variation selector /
# skin tone / tag sequence, and ZWJ chains. Ambiguous text symbols
# (© ® ™) only count with an explicit variation selector.
_SKIN = r"[\U0001F3FB-\U0001F3FF]"
_BASE = (r"(?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2300-\u23FF"
         r"\u2B00-\u2BFF\u203C\u2049\u2139\u2194-\u2199\u21A9\u21AA"
         r"\u2934\u2935\u3030\u303D\u3297\u3299])")
_COMPONENT = (_BASE + r"(?:\uFE0F|" + _SKIN
              + r"|[\U000E0020-\U000E007E]+)?")
UNICODE_EMOJI_RE = re.compile(
    r"(?:[\U0001F1E6-\U0001F1FF]{2}"
    r"|[0-9#*]\uFE0F?\u20E3"
    r"|[\u00A9\u00AE\u2122]\uFE0F"
    r"|" + _COMPONENT + r"(?:\u200D" + _COMPONENT + r")*)")


def image_url(emoji_id, animated=False):
    ext = "gif" if animated else "png"
    return f"https://cdn.discordapp.com/emojis/{emoji_id}.{ext}"


def twemoji_codepoints(char):
    """Twemoji asset name for a Unicode emoji sequence. The variation
    selector is dropped unless the sequence contains a ZWJ (Twemoji's
    own naming rule): ❤️ -> 2764, 1️⃣ -> 31-20e3,
    🏳️‍🌈 -> 1f3f3-fe0f-200d-1f308."""
    cps = [ord(c) for c in char]
    if 0x200D not in cps:
        cps = [cp for cp in cps if cp != 0xFE0F]
    return "-".join(f"{cp:x}" for cp in cps)


def twemoji_key(char):
    return "twemoji:" + twemoji_codepoints(char)


def twemoji_url(char):
    return TWEMOJI_BASE + twemoji_codepoints(char) + ".png"


def load(cache_path=CACHE):
    try:
        data = json.load(open(cache_path))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save(data, cache_path=CACHE):
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    tmp = cache_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, cache_path)


def is_fresh(entry, now=None):
    if not entry or not entry.get("description"):
        return False
    return (now or time.time()) < entry.get("expires_at", 0)


def _seen_twemoji(seen, char):
    seen.setdefault(twemoji_key(char),
                    {"kind": "twemoji", "name": char, "char": char,
                     "codepoints": twemoji_codepoints(char)})


def scan_messages(msgs):
    """Seen emoji in compact messages, keyed by cache key.
    Custom: snowflake ID from content `<:name:id>` / `<a:name:id>`
    and reactions. Unicode: `twemoji:<codepoints>` from content
    characters and reactions without an ID."""
    seen = {}
    for m in msgs:
        content = m.get("content") or ""
        for animated, name, emoji_id in EMOJI_RE.findall(content):
            seen[emoji_id] = {"kind": "custom", "name": name,
                              "animated": bool(animated)}
        for char in UNICODE_EMOJI_RE.findall(EMOJI_RE.sub("", content)):
            _seen_twemoji(seen, char)
        for r in m.get("reactions") or []:
            if r.get("emoji_id"):
                seen.setdefault(str(r["emoji_id"]),
                                {"kind": "custom", "name": r.get("emoji"),
                                 "animated": bool(r.get("emoji_animated"))})
            elif r.get("emoji") and UNICODE_EMOJI_RE.fullmatch(r["emoji"]):
                _seen_twemoji(seen, r["emoji"])
    return seen


def _download(url, path, magic):
    try:
        req = urllib.request.Request(url,
                                     headers={"User-Agent": "Anima emoji cache"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES or not data.startswith(magic):
            return None
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        return path
    except Exception:
        return path if os.path.exists(path) else None


def download_image(emoji_id, animated=False, image_dir=IMAGE_DIR):
    """Fetch the emoji image from Discord's CDN. Returns path or None.
    Only the CDN URL built from the numeric ID is ever requested."""
    if not str(emoji_id).isdigit():
        return None
    ext = "gif" if animated else "png"
    path = os.path.join(image_dir, f"{emoji_id}.{ext}")
    return _download(image_url(emoji_id, animated), path,
                     b"GIF8" if ext == "gif" else b"\x89PNG")


def download_twemoji(char, image_dir=IMAGE_DIR):
    """Fetch the Twemoji PNG for a Unicode emoji. The URL is built
    only from validated hex codepoints on the fixed CDN base."""
    codepoints = twemoji_codepoints(char)
    if not re.fullmatch(r"[0-9a-f]+(-[0-9a-f]+)*", codepoints):
        return None
    path = os.path.join(image_dir, f"twemoji-{codepoints}.png")
    return _download(TWEMOJI_BASE + codepoints + ".png", path, b"\x89PNG")


def resolve(seen, now=None, cache_path=CACHE, image_dir=IMAGE_DIR,
            download=True):
    """Split seen emoji into known appearances and unknowns to look at.

    Returns (appearances, unknown):
      appearances: {key: {kind, name, description}} for fresh hits
      unknown: [{id, kind, name, image_path, url, remember_command}]
               capped at MAX_UNKNOWN; the agent views image_path once
               and runs remember_command with the appearance filled in.
               Expired entries carry previous_description.
    """
    now = now or time.time()
    cache = load(cache_path)
    appearances, unknown = {}, []
    for key, info in seen.items():
        entry = cache.get(key)
        kind = info.get("kind", "custom")
        if is_fresh(entry, now):
            appearances[key] = {"kind": kind,
                                "name": info.get("name") or entry.get("name"),
                                "description": entry["description"]}
            continue
        if len(unknown) >= MAX_UNKNOWN:
            continue
        if kind == "twemoji":
            item = {"id": key, "kind": kind, "name": info.get("char"),
                    "codepoints": info.get("codepoints"),
                    "url": twemoji_url(info["char"]),
                    "remember_command":
                        "python3 ~/workspace/custom-connectors/"
                        "custom.discord/bin/emoji_cache.py "
                        f"remember-twemoji {info['char']} \"<見た目>\""}
            if download:
                item["image_path"] = download_twemoji(info["char"], image_dir)
        else:
            item = {"id": key, "kind": kind, "name": info.get("name"),
                    "animated": bool(info.get("animated")),
                    "url": image_url(key, info.get("animated")),
                    "remember_command":
                        "python3 ~/workspace/custom-connectors/"
                        "custom.discord/bin/emoji_cache.py "
                        f"remember {key} {info.get('name')} \"<見た目>\""
                        + (" --animated" if info.get("animated") else "")}
            if download:
                item["image_path"] = download_image(
                    key, info.get("animated"), image_dir)
        if entry and entry.get("description"):
            item["previous_description"] = entry["description"]
        unknown.append(item)
    return appearances, unknown


def remember(emoji_id, name, description, animated=False, now=None,
             cache_path=CACHE, image_dir=IMAGE_DIR):
    now = now or time.time()
    cache = load(cache_path)
    ext = "gif" if animated else "png"
    image_path = os.path.join(image_dir, f"{emoji_id}.{ext}")
    cache[str(emoji_id)] = {
        "kind": "custom",
        "name": name,
        "animated": bool(animated),
        "description": description,
        "image_path": image_path if os.path.exists(image_path) else None,
        "remembered_at": now,
        "expires_at": now + TTL,
    }
    save(cache, cache_path)
    return cache[str(emoji_id)]


def remember_twemoji(char, description, now=None,
                     cache_path=CACHE, image_dir=IMAGE_DIR):
    now = now or time.time()
    cache = load(cache_path)
    key = twemoji_key(char)
    image_path = os.path.join(
        image_dir, f"twemoji-{twemoji_codepoints(char)}.png")
    cache[key] = {
        "kind": "twemoji",
        "name": char,
        "codepoints": twemoji_codepoints(char),
        "description": description,
        "image_path": image_path if os.path.exists(image_path) else None,
        "remembered_at": now,
        "expires_at": now + TTL,
    }
    save(cache, cache_path)
    return cache[key]


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    if cmd == "remember":
        animated = "--animated" in args
        args = [a for a in args if a != "--animated"]
        if len(args) < 3 or not args[0].isdigit():
            print("usage: emoji_cache.py remember <id> <name> <description> [--animated]")
            return 2
        entry = remember(args[0], args[1], " ".join(args[2:]), animated)
        print(json.dumps(entry, ensure_ascii=False))
    elif cmd == "fetch":
        animated = "--animated" in args
        args = [a for a in args if a != "--animated"]
        if len(args) != 1:
            print("usage: emoji_cache.py fetch <id> [--animated]")
            return 2
        path = download_image(args[0], animated)
        print(json.dumps({"id": args[0], "image_path": path,
                          "url": image_url(args[0], animated)},
                         ensure_ascii=False))
        return 0 if path else 1
    elif cmd == "remember-twemoji":
        if len(args) < 2 or not UNICODE_EMOJI_RE.fullmatch(args[0]):
            print("usage: emoji_cache.py remember-twemoji <char> <description>")
            return 2
        entry = remember_twemoji(args[0], " ".join(args[1:]))
        print(json.dumps(entry, ensure_ascii=False))
    elif cmd == "fetch-twemoji":
        if len(args) != 1 or not UNICODE_EMOJI_RE.fullmatch(args[0]):
            print("usage: emoji_cache.py fetch-twemoji <char>")
            return 2
        path = download_twemoji(args[0])
        print(json.dumps({"char": args[0],
                          "codepoints": twemoji_codepoints(args[0]),
                          "image_path": path, "url": twemoji_url(args[0])},
                         ensure_ascii=False))
        return 0 if path else 1
    elif cmd == "show":
        print(json.dumps(load(), ensure_ascii=False, indent=1))
    elif cmd == "prune":
        now = time.time()
        cache = {k: v for k, v in load().items() if is_fresh(v, now)}
        save(cache)
        print(json.dumps({"kept": len(cache)}, ensure_ascii=False))
    elif cmd == "clear":
        save({})
        print(json.dumps({"cleared": True}, ensure_ascii=False))
    else:
        print(f"unknown command: {cmd}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
