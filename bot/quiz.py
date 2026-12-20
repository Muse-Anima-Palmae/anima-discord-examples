#!/usr/bin/env python3
"""Quiz host: buzzer mode and board (DM) mode.

The point of this example: judging and pacing live in the script, not
in the agent. The agent only writes the questions (and maybe a closing
comment), so a whole quiz costs almost no tokens and answers are
judged in about a second instead of after an agent wake-up.

Questions file (JSON):
  [{"q": "マリオの弟の名前は？", "answers": ["ルイージ"]},
   {"q": "スプラトゥーンでイカが潜れるのは何の中？",
    "answers": ["インク", "すみ", "墨"]}]

Put synonyms and spelling variants in "answers" up front. Matching is
substring after removing spaces/punctuation, so an answer with extra
characters stuck on ("ネスNN") still counts.

Buzzer mode: answers go in the channel, first correct answer scores.
Board mode: answers come by DM to the bot, are revealed together at
the deadline, and every correct answer scores. Board mode needs the
bot owner's permission to receive DMs, and participants must share a
server with the bot (or have DMs open) for the bot to open a DM.

Usage:
  python3 bot/quiz.py --channel-id <id> --questions quiz.json
  python3 bot/quiz.py --channel-id <id> --questions quiz.json \
      --mode board --participants <user_id>,<user_id> --seconds 45
"""
import argparse, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rest import call, check_id  # noqa: E402


def norm(s):
    return re.sub(r"[\s　、。！？!?]", "", (s or "")).lower()


def is_correct(content, answers):
    text = norm(content)
    return any(norm(a) and norm(a) in text for a in answers)


def send(channel_id, content):
    return call("POST", f"/channels/{channel_id}/messages",
                {"content": content})


def poll(channel_id, after):
    msgs = call("GET", f"/channels/{channel_id}/messages?limit=20&after={after}")
    return sorted(msgs, key=lambda m: int(m["id"]))


def run_buzzer(channel_id, questions, me_id, seconds):
    scores = {}
    after = send(channel_id,
                 f"クイズ大会はじめるよ。全{len(questions)}問、"
                 "最初に正解した人に1点。")["id"]
    for i, item in enumerate(questions, 1):
        after = send(channel_id, f"第{i}問。{item['q']}")["id"]
        deadline = time.time() + seconds
        winner = None
        while time.time() < deadline and winner is None:
            for m in poll(channel_id, after):
                after = m["id"]
                author = m.get("author") or {}
                if author.get("id") == me_id:
                    continue
                if is_correct(m.get("content"), item["answers"]):
                    winner = author.get("username")
                    break
            if winner is None:
                time.sleep(1)
        if winner:
            scores[winner] = scores.get(winner, 0) + 1
            after = send(channel_id,
                         f"正解！ {winner} に1点（現在 {scores[winner]}点）。"
                         f"答えは「{item['answers'][0]}」")["id"]
        else:
            after = send(channel_id,
                         f"時間切れ。答えは「{item['answers'][0]}」でした")["id"]
        time.sleep(2)
    return scores


def open_dm(user_id):
    check_id(user_id, "participant")
    return call("POST", "/users/@me/channels",
                {"recipient_id": user_id})["id"]


def run_board(channel_id, questions, participants, seconds):
    # participants: {user_id: username}; DM channel per participant.
    dm_channels = {uid: open_dm(uid) for uid in participants}
    last_seen = {uid: "0" for uid in participants}
    scores = {}
    send(channel_id,
         f"ボード形式クイズ、全{len(questions)}問。"
         f"答えはBotへDMで送ってね。1問{seconds}秒、締切後に一斉公開。")
    for i, item in enumerate(questions, 1):
        send(channel_id, f"第{i}問。{item['q']}")
        deadline = time.time() + seconds
        answers = {}
        while time.time() < deadline and len(answers) < len(participants):
            for uid, dm in dm_channels.items():
                if uid in answers:
                    continue
                for m in poll(dm, last_seen[uid]):
                    last_seen[uid] = m["id"]
                    if (m.get("author") or {}).get("id") == uid:
                        answers[uid] = m.get("content") or ""
                        break
            if len(answers) < len(participants):
                time.sleep(1)
        lines = []
        for uid, name in participants.items():
            given = answers.get(uid)
            if given is None:
                lines.append(f"{name}: （無回答）")
            elif is_correct(given, item["answers"]):
                scores[name] = scores.get(name, 0) + 1
                lines.append(f"{name}: {given} ⭕")
            else:
                lines.append(f"{name}: {given} ❌")
        send(channel_id,
             f"第{i}問の答えは「{item['answers'][0]}」。\n" + "\n".join(lines))
        time.sleep(2)
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel-id", required=True)
    parser.add_argument("--questions", required=True, help="JSON file")
    parser.add_argument("--mode", choices=["buzzer", "board"],
                        default="buzzer")
    parser.add_argument("--participants",
                        help="board mode: comma-separated user IDs")
    parser.add_argument("--seconds", type=int, default=60,
                        help="seconds per question")
    args = parser.parse_args()
    check_id(args.channel_id, "channel-id")
    questions = json.load(open(args.questions))
    me = call("GET", "/users/@me")
    if args.mode == "buzzer":
        scores = run_buzzer(args.channel_id, questions, me["id"],
                            args.seconds)
    else:
        if not args.participants:
            raise SystemExit("board mode needs --participants")
        participants = {}
        for uid in args.participants.split(","):
            uid = uid.strip()
            check_id(uid, "participant")
            user = call("GET", f"/users/{uid}")
            participants[uid] = user.get("username") or uid
        scores = run_board(args.channel_id, questions, participants,
                           args.seconds)
    ranking = sorted(scores.items(), key=lambda kv: -kv[1])
    if ranking:
        lines = "、".join(f"{name} {pts}点" for name, pts in ranking)
        send(args.channel_id,
             f"クイズ大会おわり！ 結果は {lines}。優勝は {ranking[0][0]} 🎉")
    else:
        send(args.channel_id, "クイズ大会おわり！ 正解者はいなかった……")
    print(json.dumps(scores, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
