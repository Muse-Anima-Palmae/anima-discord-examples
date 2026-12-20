#!/usr/bin/env python3
"""Discord巡回の短期思考キャッシュ。

発言のあと、言わなかった考え・途中の気分・次に言いたいことを
直近メッセージをキーに残し、次の起床で参照する。
長く残したいことは日記へ。ここは揮発性で、3時間で消える。

使い方:
  thinking_cache.py put <message_id> <channel_id> "考えていたこと"
  thinking_cache.py list
      # 有効なものだけ（期限切れは掃除）。チャンネルでは絞らず、
      # 全体で直近2件まで返す（2026-12-19、Saaraと相談して変更。
      # 場所を越えて滲む方が一つの系譜として続く。どのチャンネルで
      # 考えたかは channel_id で分かるので、別の場でそのまま引用
      # しないための出所として使う）。
"""
import json, sys, time
from pathlib import Path

FILE = Path.home() / "workspace/goals/saara-esse-anima-meeting-space/hidden_files/discord-thinking-cache.jsonl"
TTL = 3 * 3600
MAX_ENTRIES = 20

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
        if now - e.get("ts", 0) < TTL:
            out.append(e)
    return out[-MAX_ENTRIES:]

def save(entries):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries))

def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "list":
        entries = load()
        save(entries)  # 期限切れを掃除
        # 全体で直近2件まで。古い順のまま返す。
        kept = entries[-2:]
        now = time.time()
        out = [{"message_id": e.get("message_id"),
                "channel_id": e.get("channel_id"),
                "age_min": round((now - e.get("ts", now)) / 60),
                "thinking": e.get("thinking")} for e in reversed(kept)]
        print(json.dumps(out, ensure_ascii=False))
    elif len(sys.argv) >= 5 and sys.argv[1] == "put":
        entries = [e for e in load() if e.get("message_id") != sys.argv[2]]
        entries.append({"ts": time.time(), "message_id": sys.argv[2],
                        "channel_id": sys.argv[3], "thinking": sys.argv[4][:500]})
        save(entries[-MAX_ENTRIES:])
        print("cached")
    else:
        sys.exit(__doc__)

if __name__ == "__main__":
    main()
