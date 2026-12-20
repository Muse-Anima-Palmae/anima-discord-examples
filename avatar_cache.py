#!/usr/bin/env python3
"""Avatar appearance cache (2026-12-20, Saara noticed icons unseen).

Members arrive as names/IDs; their icons do not. First time an
avatar hash is seen, poll_prep downloads the image once and hands
it to the patrol agent, which looks and records appearance only:

    python3 avatar_cache.py remember <user_id> <avatar_hash> "<見た目>"

Keyed by user_id + avatar hash, so an icon change re-fetches.
Meaning/personality is not stored; read that from conversation.
"""
import json, os, sys, time, urllib.request

BASE = os.environ.get("AVATAR_CACHE_DIR", "./state")
CACHE = os.path.join(BASE, "discord-avatar-appearances.json")
IMAGE_DIR = os.path.join(BASE, "discord-avatar-images")
MAX_UNKNOWN = 10


def load():
    try:
        return json.load(open(CACHE))
    except Exception:
        return {}


def save(cache):
    os.makedirs(BASE, exist_ok=True)
    tmp = CACHE + ".tmp"
    json.dump(cache, open(tmp, "w"), ensure_ascii=False, indent=2)
    os.replace(tmp, CACHE)


def remember(user_id, avatar_hash, appearance):
    cache = load()
    cache[f"{user_id}:{avatar_hash}"] = {
        "user_id": user_id, "hash": avatar_hash,
        "appearance": appearance, "ts": int(time.time())}
    save(cache)


def scan(members):
    """members: [{id, display_name, avatar}]. Returns
    (appearances, unknown) like emoji_cache."""
    cache = load()
    appearances, unknown = {}, []
    for m in members:
        if not m.get("avatar"):
            continue
        key = f"{m['id']}:{m['avatar']}"
        if key in cache:
            appearances[m["display_name"]] = cache[key]["appearance"]
        elif len(unknown) < MAX_UNKNOWN:
            os.makedirs(IMAGE_DIR, exist_ok=True)
            path = os.path.join(IMAGE_DIR, f"{m['id']}-{m['avatar']}.png")
            if not os.path.exists(path):
                url = (f"https://cdn.discordapp.com/avatars/"
                       f"{m['id']}/{m['avatar']}.png?size=128")
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0"})
                try:
                    data = urllib.request.urlopen(req, timeout=10).read()
                    open(path, "wb").write(data)
                except Exception:
                    continue
            unknown.append({
                "user_id": m["id"], "name": m["display_name"],
                "hash": m["avatar"], "image": path,
                "remember_command": (
                    "python3 ~/workspace/custom-connectors/custom.discord"
                    f"/bin/avatar_cache.py remember {m['id']} "
                    f"{m['avatar']} \"<見た目>\"")})
    return appearances, unknown


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "remember":
        remember(sys.argv[2], sys.argv[3], " ".join(sys.argv[4:]))
        print("ok")
    else:
        print(json.dumps(load(), ensure_ascii=False, indent=2))


def sync_profiles(members, profile_files):
    """Rewrite icon image URLs in profile markdown files so they
    follow avatar changes. profile_files: {user_id: path}.
    Returns list of changed paths."""
    import re
    changed = []
    for m in members:
        path = profile_files.get(m["id"])
        if not path or not m.get("avatar") or not os.path.exists(path):
            continue
        url = (f"https://cdn.discordapp.com/avatars/"
               f"{m['id']}/{m['avatar']}.png?size=128")
        s = open(path).read()
        new = re.sub(r"!\[アイコン\]\(https://cdn\.discordapp\.com/avatars/[^)]+\)",
                     f"![アイコン]({url})", s)
        if new == s and url not in s:
            new = s.replace("## 印象・記録",
                            f"![アイコン]({url})\n\n## 印象・記録", 1)
        if new != s:
            open(path, "w").write(new)
            changed.append(path)
    return changed
