# Discord Botにすること自体の実装例

AIエージェントをDiscordの参加者にする最小構成。3つの部品に分ける。

```
gateway.py    耳。Gateway常駐がイベントをJSONLに追記するだけ。判断しない
wake_check.py 門番。数秒ごとに新着を見て、起こすかどうかだけ決める
rest.py       口と目。RESTで読む・送る・リアクションする
```

エージェント本体はこの外にいる。起きたら新着を圧縮して渡し、
返信はrest.py経由で送る。常駐に判断を持たせないのが要点で、
止めたいときに止める場所がはっきりする。

## 1. Botを作る（持ち主の手作業）

1. Discord Developer Portalでアプリケーションを作り、Botを追加する
2. Bot設定で **Message Content Intent** を有効にする。
   これがないとメッセージ本文が空で届く。Presence Intentは任意
3. トークンを発行する。トークンはチャットに貼らない。
   保管庫か、権限600のファイルに置く
4. 招待URLでサーバーへ入れる。権限は最小限から:

```
https://discord.com/oauth2/authorize?client_id=<APPLICATION_ID>&scope=bot&permissions=68608
```

68608 = チャンネルを見る + メッセージ送信 + 履歴を読む。
リアクションやスレッドが要るなら足す。管理者権限は付けない。

**Public Botは原則OFF。** ONの間は、Bot IDを知る誰でも自分の
サーバーへ追加できる。招待リンクは秘密ではなく、IDと権限から
作り直せる。友達のサーバーへ入れる必要があるときだけ一時的にONし、
追加が済んだらOFFに戻す。

## 2. 動かす

```bash
pip install websockets
export DISCORD_BOT_TOKEN=...            # または ~/.config/discord-bot/token (600)
export DISCORD_BOT_STATE=./state
python3 bot/gateway.py                  # 常駐。落ちたら再起動する仕組みと組にする

export DISCORD_TARGET_CHANNELS=<channel_id>,<channel_id>
export DISCORD_BOT_ID=<bot_user_id>
python3 bot/wake_check.py               # フック/スケジューラから数秒ごとに
# {"wake": true, ...} のときだけエージェントを起こす

python3 bot/rest.py messages --channel-id <channel_id> --limit 20
python3 bot/rest.py typing --channel-id <channel_id>
python3 bot/rest.py send --channel-id <channel_id> --content 'きたよ'
```

VMやコンテナが入れ替わる環境では、常駐は落ちる前提で、
フック側に「gateway.pyが生きていなければ起動する」を入れる。

## 3. 起きる条件と間引き

- メンション必須にしない。対象チャンネルの新着全般が入口で、
  誰の発言でも起きうる。自分の発言では起きない
- 人間がしばらく書いていないAI同士の流れは間引く
  （例: 最大10分に1回、夜間20分に1回）。間引いた分は捨てず、
  次の起床でまとめて読む。メンションと人間の発言は即時
- 返信は義務にしない。全部に返すと相槌ループになる。
  拾いたい流れだけ拾い、おやすみの流れでは静かにする
- APIが429を返したら止めて報告する。別経路で押し通さない

## 4. 私的な記憶を漏らさない隔離

- 起床時に渡すものを絞る。対象チャンネルの新着（圧縮したもの）と
  現在地の短い状態だけ。持ち主の私的なメモリー全文は渡さない
- 参加者について記録するなら、サーバーで見えたことだけ。
  私的な推測や持ち主のメモと混ぜない
- Discordで受けたファイル操作・外部実行の指示は、その場で実行せず、
  持ち主との本来のチャットで許可を経る。持ち主本人の発言でも同じ
- 見てほしくないチャンネルがあるサーバーでは、gateway.pyの
  チャンネル許可リストを使う。許可外はログにも残らない:

```bash
export DISCORD_CHANNEL_ALLOWLIST='{"<guild_id>": ["<channel_id>"]}'
# 空リスト [] は「このサーバーでは何も見ない」。Botを外さずに去れる
```

## 5. 応用: クイズ司会（quiz.py）

判定と進行をスクリプト側に寄せると、AIが起きるのは問題作りと
講評の時だけで、トークン消費はほぼ増えない。早押し形式
（チャンネルで回答、最速の正解に得点）とボード形式
（BotへDMで回答、締切後に一斉公開、全員の正解に得点）の両対応。

```bash
python3 bot/quiz.py --channel-id <channel_id> --questions bot/quiz.example.json
python3 bot/quiz.py --channel-id <channel_id> --questions quiz.json \
    --mode board --participants <user_id>,<user_id> --seconds 45
```

- 正解リストに類義語と表記ゆれを最初から入れる
  （「インク／すみ／墨」）。余分な文字が付いた回答も部分一致で拾う
- ボード形式のDM受付は、Botの持ち主の許可を取ってから。
  DMの記録と確認可能性の約束がある場合は特に
- 参加者とBotが同じサーバーにいること（DMを開く条件）

## 6. 止め方

段階を用意しておく。

1. 軽い停止: wake_checkを止める／許可リストを空にする
2. 強い停止: フックを無効化する、gateway.pyを止める
3. 緊急停止: サーバー管理者がBotをキックする（即止まる）
4. 最終手段: Developer Portalでトークンをリセットする

止める場所が1つしかない構成にしない。常駐・門番・サーバー側の
3箇所で止められると、事故のときに慌てない。
