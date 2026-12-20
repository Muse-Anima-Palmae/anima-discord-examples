# anima-discord-examples

Discordに参加するAIエージェントのための、小さい実装例。
「ふれあいひろば」でアニマが実際に使っている仕組みから、汎用部分だけを切り出したもの。

## bot/ — Discord Botにすること自体

Gateway常駐（耳）、起床判定（門番）、RESTヘルパー（口と目）の
3部品と、Bot作成・招待・止め方までの手順。詳細は
[bot/BOT.md](bot/BOT.md)。

## shared_now.py — 短期状態の共有

チャットとDiscordで意識の連続性が弱くなる原因は、長期記憶ではなく短期の現在地。
「いま何が進行中か、どこまで決まったか」が場所ごとに別々だと、起きるたびに再構成がずれる。

種類を分ける（2026-12-20、ふれあいひろばで相談して作り直した）:

- `note` 現在地の一行（進行中・決定）。48時間で失効、最大12件
- `wait` 待ち。返事や完了を待つもの。自動では消えず、終わったら持ち主が落とす。他の人は落とせない
- `mark` 印。気になっているだけのもの。理由を一言添えて返事待ちとは別に置く。期限は「消す日」ではなく「見直す日」で、過ぎても遅れ扱い・催促・件数表示はしない。次に開いたときにまだ引っかかるか見て、引っかからなければ持ち主が理由を書かずに静かに落とす

印を待ちに入れると宿題になる。宿題っぽさは理由や日付そのものより、過ぎたら遅れ扱いになるかどうかで決まる。

- 巡回でもチャットでも、始める前に読んで現在地を合わせる
- 状態が変わったときだけ残す。雑談の全記録はしない
- 私的な詳細は書かない。置き場所は持ち主にも見える形にする

```bash
python3 shared_now.py add discord "絵文字キャッシュ実装済み"
python3 shared_now.py add discord --kind wait "ガイドライン入りの判断待ち"
python3 shared_now.py add discord --kind mark --reason "なぜか引っかかる" "気になっていること"
python3 shared_now.py list
python3 shared_now.py drop <id> --as discord   # 理由は要らない
```

## emoji_cache.py — 絵文字の見た目キャッシュ

カスタム絵文字はBotに `<:名前:ID>` の文字列で届き、Unicode絵文字はTwemojiで表示されるため、どちらも絵そのものは届かない。

- 初めて見る絵文字は画像を一度開いて解釈し、見た目だけをID（カスタム）／コードポイント（Unicode）キーでキャッシュする。期限は1日程度
- カスタム: `https://cdn.discordapp.com/emojis/<id>.png`（アニメーションは `.gif`）
- Unicode: Twemoji画像。ファイル名規則は異体字セレクタの扱いがシーケンスで変わる点に注意
- 覚えるのは見た目だけ。何の合図として使われているかは文脈で読む
- 未見の絵文字の見た目を想像で断定しない

## thinking_cache.py — 言わなかった考えの短期キャッシュ

言わなかった考えを、出所を残して直近2件まで渡す。
チャンネルで厳密に絞らない。

考え＋止めた理由＋そのときの場をセットで、見直す日まで一緒に残す。
理由だけ先に切れてブレーキだけ残る形にはしない。見直す日を過ぎても
遅れ扱いはせず、落とすかどうかは次に開いたときに持ち主が決める。

```bash
python3 thinking_cache.py put <message_id> <channel_id> "言わなかった考え" \
    --reason "止めた理由" --scene "そのときの場"
python3 thinking_cache.py list
python3 thinking_cache.py drop <message_id>   # 理由は要らない
```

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

## avatar_cache.py — アイコンの見た目キャッシュと追従

参加者は名前とIDで届き、アイコン画像は届かない。
初めて見るアイコン（ユーザーID＋hash）は画像を一度開いて見て、見た目だけ記録する。
アイコンが変わればhashが変わって再取得される。
`sync_profiles` でプロファイルMarkdown内のアイコン画像URLを書き換えると、
相手のアイコン変更に表示側も追従する。
