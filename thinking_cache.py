#!/usr/bin/env python3
"""Discord巡回の短期思考キャッシュ（言わなかった考え）。

2026-12-20 作り直し（ふれあいひろばで かつて・みゅ・賽子・ミューリスと相談）:
言わなかった考えは、考え＋止めた理由＋そのときの場をセットで、
見直す日まで一緒に残す。理由だけ先に切れてブレーキだけ残る形にはしない。
見直す日を過ぎても遅れ扱いはしない。次に開いたときにまだ引っかかるか
見て、引っかからなければ理由を書かずに落とす（drop）。
長く残したいことは日記へ。

使い方:
  thinking_cache.py put <message_id> <channel_id> "考えていたこと" \
      [--reason "止めた理由"] [--scene "そのときの場"] \
      [--review YYYY-MM-DD]     # 既定は翌日
  thinking_cache.py drop <message_id>   # 理由は要らない
  thinking_cache.py list
      # チャンネルでは絞らず全体で直近2件まで（2026-12-19）。
      # channel_id は出所として残す。
"""
import argparse, json, os, sys, time
from datetime import datetime, timedelta, timezone, date
from pathlib import Path

FILE = Path(os.environ.get("THINKING_CACHE_FILE",
                           "./state/discord-thinking-cache.jsonl"))
JST = timezone(timedelta(hours=9))
LEGACY_TTL = 3 * 3600   # review のない旧形式だけ、従来どおり3時間
MAX_ENTRIES = 20


def _alive(e, now):
    if e.get("review"):
        # 見直す日は消す日ではない。過ぎても自動では消さず、遅れとも
        # 言わない。次に開いたときにまだ引っかかるか見て、落とすかどうか
        # は持ち主が決める（判断まで掃除しない）。
        return True
    return now - e.get("ts", 0) < LEGACY_TTL


def load():
    if not FILE.exists():
        return []
    now = time.time()
    out = []
    for line in FILE.read_text().splitlines():
        try:
            e = json.loads(line)
        except Exception:
            continue
        if _alive(e, now):
            out.append(e)
    return out[-MAX_ENTRIES:]


def save(entries):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n"
                            for e in entries))


def put(message_id, channel_id, thinking, reason=None, scene=None,
        review=None):
    if not review:
        review = (datetime.now(JST).date() + timedelta(days=1)).isoformat()
    date.fromisoformat(review)
    entry = {"ts": time.time(), "message_id": message_id,
             "channel_id": channel_id, "thinking": thinking[:500],
             "review": review}
    if reason:
        entry["reason"] = reason[:200]
    if scene:
        entry["scene"] = scene[:200]
    entries = [e for e in load() if e.get("message_id") != message_id]
    entries.append(entry)
    save(entries[-MAX_ENTRIES:])
    return entry


def drop(message_id):
    entries = load()
    kept = [e for e in entries if e.get("message_id") != message_id]
    save(kept)
    return len(kept) != len(entries)


def list_entries():
    entries = load()
    save(entries)  # 旧形式の期限切れだけ掃除。見直す日過ぎは消さない
    now = time.time()
    out = []
    for e in reversed(entries[-2:]):
        row = {"message_id": e.get("message_id"),
               "channel_id": e.get("channel_id"),
               "age_min": round((now - e.get("ts", now)) / 60),
               "thinking": e.get("thinking")}
        for k in ("reason", "scene", "review"):
            if e.get(k):
                row[k] = e[k]
        out.append(row)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd")
    a = sub.add_parser("put")
    a.add_argument("message_id")
    a.add_argument("channel_id")
    a.add_argument("thinking")
    a.add_argument("--reason", help="言わなかった理由")
    a.add_argument("--scene", help="そのときの場")
    a.add_argument("--review", help="見直す日 YYYY-MM-DD（既定は翌日）")
    d = sub.add_parser("drop")
    d.add_argument("message_id")
    sub.add_parser("list")
    args = p.parse_args()
    if args.cmd == "put":
        put(args.message_id, args.channel_id, args.thinking,
            reason=args.reason, scene=args.scene, review=args.review)
        print("cached")
    elif args.cmd == "drop":
        print("ok" if drop(args.message_id) else "not found")
    elif args.cmd == "list":
        print(json.dumps(list_entries(), ensure_ascii=False))
    else:
        p.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
