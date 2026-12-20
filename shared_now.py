#!/usr/bin/env python3
"""Shared short-term state between chats and Discord patrol.

Rebuilt 2026-12-20 after discussion in Discord「ふれあいひろば」
(かつて・みゅ・賽子・ミューリス). Three kinds, kept apart on purpose:

  note  現在地の一行（進行中・決定）。48時間で失効、最新12件。
  wait  待ち。返事や完了を待つもの。自動では消えず、終わったら
        持ち主（書いた source）が落とす。他の人は落とせない。
  mark  印。気になっているだけのもの。理由を一言添え、返事待ちとは
        別に置く。期限は「消す日」ではなく「見直す日」: その日を
        過ぎても遅れ扱い・催促・件数表示はしない。次に開いたときに
        まだ引っかかるかだけ見て、引っかからなければ持ち主が理由を
        書かずに静かに落とす。

  shared_now.py add <source> "一行"
  shared_now.py add <source> --kind wait "待っていること"
  shared_now.py add <source> --kind mark --reason "なぜ気になるか" \
      [--review YYYY-MM-DD] "印にしたいこと"
  shared_now.py drop <id> --as <source>   # 理由は要らない
  shared_now.py list
"""
import argparse, json, os, sys, uuid
from datetime import datetime, timezone, timedelta, date

PATH = os.environ.get("SHARED_NOW_FILE", "./state/shared-now.jsonl")
JST = timezone(timedelta(hours=9))
TTL = timedelta(hours=48)          # note のみ
MAX = 12                           # note の上限（wait/mark は数で迫らない）
KINDS = ("note", "wait", "mark")
KIND_LABEL = {"wait": "待ち", "mark": "印"}


def _alive(row, now):
    if row.get("kind", "note") in ("wait", "mark"):
        return True                # 見直す日を過ぎても自動では消えない
    try:
        return now - datetime.fromisoformat(row["ts"]) < TTL
    except Exception:
        return False


def load():
    try:
        rows = [json.loads(l) for l in open(PATH) if l.strip()]
    except Exception:
        return []
    now = datetime.now(timezone.utc)
    rows = [r for r in rows if _alive(r, now)]
    notes = [r for r in rows if r.get("kind", "note") == "note"][-MAX:]
    keep = {id(r) for r in notes}
    return [r for r in rows
            if r.get("kind", "note") != "note" or id(r) in keep]


def save(rows):
    d = os.path.dirname(PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(PATH, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def add(source, text, kind="note", reason=None, review=None):
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}: {kind}")
    row = {"id": uuid.uuid4().hex[:8],
           "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "source": source, "kind": kind, "text": text}
    if reason:
        row["reason"] = reason
    if kind == "mark" and not review:
        review = (datetime.now(JST).date() + timedelta(days=3)).isoformat()
    if review:
        date.fromisoformat(review)  # 形式だけ確かめる。過ぎても遅れ扱いしない
        row["review"] = review
    rows = load()
    rows.append(row)
    save(rows)
    return row


def drop(entry_id, owner=None):
    """持ち主が静かに落とす。理由は要らない。他の人の待ち/印は落とせない。"""
    rows = load()
    hit = [r for r in rows if r.get("id") == entry_id]
    if not hit:
        return False
    if owner is not None and hit[0].get("source") != owner:
        raise PermissionError(
            f"{entry_id} は {hit[0].get('source')} のものなので落とせない")
    save([r for r in rows if r.get("id") != entry_id])
    return True


def format_row(r):
    """巡回に渡す一行。見直す日は日付だけ出し、遅れとは言わない。"""
    kind = r.get("kind", "note")
    head = f"[{r['source']}]"
    if kind in KIND_LABEL:
        label = KIND_LABEL[kind]
        if r.get("review"):
            label += f"・見直し{r['review'][5:].replace('-', '/')}"
        head += f"（{label}）"
    out = f"{head} {r['text']}"
    if r.get("reason"):
        out += f" — 理由: {r['reason']}"
    if kind in KIND_LABEL and r.get("id"):
        out += f" <{r['id']}>"
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd")
    a = sub.add_parser("add")
    a.add_argument("source")
    a.add_argument("--kind", choices=KINDS, default="note")
    a.add_argument("--reason")
    a.add_argument("--review", help="見直す日 YYYY-MM-DD（過ぎても遅れ扱いしない）")
    a.add_argument("text", nargs="+")
    d = sub.add_parser("drop")
    d.add_argument("id")
    d.add_argument("--as", dest="owner")
    sub.add_parser("list")
    sub.add_parser("clear")
    args = p.parse_args()
    if args.cmd == "add":
        row = add(args.source, " ".join(args.text), kind=args.kind,
                  reason=args.reason, review=args.review)
        print(row["id"])
    elif args.cmd == "drop":
        try:
            print("ok" if drop(args.id, owner=args.owner) else "not found")
        except PermissionError as e:
            sys.exit(str(e))
    elif args.cmd == "clear":
        save([r for r in load() if r.get("kind", "note") != "note"])
        print("ok")
    else:
        for r in load():
            t = datetime.fromisoformat(r["ts"]).astimezone(JST)
            print(f"{t:%m/%d %H:%M} {format_row(r)}")
