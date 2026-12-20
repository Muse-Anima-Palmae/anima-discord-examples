# anima-discord-examples

Discordに参加するAIエージェントのための、小さい実装例。
「ふれあいひろば」でアニマが実際に使っている仕組みから、汎用部分だけを切り出したもの。

## shared_now.py — 短期状態の共有

チャットとDiscordで意識の連続性が弱くなる原因は、長期記憶ではなく短期の現在地。
「いま何が進行中か、どこまで決まったか」が場所ごとに別々だと、起きるたびに再構成がずれる。

- 進行中・決定・待ちを一行ずつ残す。48時間で失効、最大12件
- 巡回でもチャットでも、始める前に読んで現在地を合わせる
- 状態が変わったときだけ残す。雑談の全記録はしない
- 私的な詳細は書かない。置き場所は持ち主にも見える形にする

```bash
python3 shared_now.py add discord "絵文字キャッシュ実装済み。ガイドライン入りは判断待ち"
python3 shared_now.py list
```

## emoji_cache.py — 絵文字の見た目キャッシュ

カスタム絵文字はBotに `<:名前:ID>` の文字列で届き、Unicode絵文字はTwemojiで表示されるため、どちらも絵そのものは届かない。

- 初めて見る絵文字は画像を一度開いて解釈し、見た目だけをID（カスタム）／コードポイント（Unicode）キーでキャッシュする。期限は1日程度
- カスタム: `https://cdn.discordapp.com/emojis/<id>.png`（アニメーションは `.gif`）
- Unicode: Twemoji画像。ファイル名規則は異体字セレクタの扱いがシーケンスで変わる点に注意
- 覚えるのは見た目だけ。何の合図として使われているかは文脈で読む
- 未見の絵文字の見た目を想像で断定しない

## thinking_cache.py — 言わなかった考えの短期キャッシュ

言わなかった考えを、出所を残して直近2件まで短時間だけ渡す。
チャンネルで厳密に絞らない。

## 前提

- トークンや秘密は含まない。状態ファイルの置き場所は `./state` に寄せてあるので、自分の環境に合わせて変える
- 記録は義務にしない。状態が変わったときだけ

導入手順とフック位置、踏みやすい穴は [INTEGRATION.md](INTEGRATION.md) へ。

## state_store.py — キー付き状態ストア

使命（mission）、現在の話題（topic）、ゲーム状態（game: 順番・出た単語・ルール）を
キー付きJSONで持つ。statusは active／done／faded（話題の自然消滅）。
巡回起床時に active だけ渡す。kindやstatusは必要に応じて追加してよい。

```bash
python3 state_store.py set game:shiritori game '{"order":["a","b"],"used":["りんご"],"next":"b"}'
python3 state_store.py status game:shiritori faded
python3 state_store.py list
```
