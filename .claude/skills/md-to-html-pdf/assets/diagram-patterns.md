## この見本について

技術仕様書で使う図の型と、その書き方の見本。どの図も、`build.py` の見た目（灰色の箱・黒い線・角の丸い枠・ヒラギノ）で同じ雰囲気にそろう。新しい資料では、ここから近い型を写して中身だけ替える。

- 見た目を作っているのは `assets/template.html`（Mermaid の `theme: neutral` と、図を囲む枠の CSS）。図の側で色を付けない（`style`・`classDef` を使わない）と、どの資料でも同じ見た目になる。
- 大きさの目安：もとの幅が 1,000px 以下、PDF での高さが 756px 以下。作ったら `measure_diagrams.py` で測る。
- 文字：1 つの箱は 2〜3 行まで。改行は `<br>`（シーケンス図は `<br/>`）。

---

## 1. 全体の構成（flowchart TB）

何と何がどうつながっているかを 1 枚で見せる。資料の最初に置く。横（LR）にすると幅が広がって字が小さくなるので、縦（TB）にする。

```mermaid
flowchart TB
  APP["アプリ<br>画面 → 状態 → API の呼び出し"]
  BR["端末のブラウザ"]
  EXT["外部のサービス"]
  WEB["サーバーの Web の入口<br>開始口 /auth/start<br>callback /auth/callback"]
  API["サーバーの API<br>/api/exchange"]
  SV["中心の処理（Service）"]
  ST[("保存先<br>session：途中の情報<br>cache：一回きりのコード<br>DB：テーブル名")]
  APP -->|"1 開く"| BR
  BR -->|"2 開始"| WEB
  WEB -->|"3 302"| EXT
  EXT -->|"4 302 で callback"| WEB
  WEB -->|"5 戻り URL"| BR
  BR -->|"6 戻る"| APP
  APP -->|"7 交換"| API
  WEB --- SV
  API --- SV
  SV --- ST
```

- 矢印に番号を付けると、本文の手順の表と対応させやすい。
- 保存先は円柱（`[(" ")]`）にまとめ、中身は改行で並べる。

## 2. やり取りの流れ（sequenceDiagram）

誰が誰に何を送るかを時間の順に見せる。

```mermaid
sequenceDiagram
  participant A as アプリ
  participant B as ブラウザ
  participant W as サーバー（Web）
  participant X as サーバー（API）
  A->>A: 乱数を作り保存
  A->>B: 開始口を開く
  B->>W: GET 開始口
  W-->>B: 302 で外部へ
  W->>W: 本人を決め<br/>コードを保存
  W-->>B: 302 戻り URL
  B-->>A: 戻り URL
  A->>X: POST 交換（code）
  X-->>A: 200 token
```

- 登場するものは 5〜6 個まで。メッセージは短く（1 行 20 字くらいまで）。詳しいことは図の下の表に書く。
- `autonumber` は使わない（自分への矢印の文字と番号が重なる）。番号が要るときは表の方に振る。
- 返す矢印は点線（`-->>`）、送る矢印は実線（`->>`）。

## 3. 判定の流れ（flowchart TD）

条件で行き先が分かれる処理を見せる。

```mermaid
flowchart TD
  I{"記録がある？"}
  I -- ある --> T1["その人"]
  I -- ない --> E{"メールが一致する<br>人がいる？"}
  E -- いる --> C["候補として載せる<br>（まだ書かない）"]
  E -- いない --> NR["error_code を返す"]
  T1 --> TM{"所属を確かめる"}
  C --> TM
  TM -- 通る --> OK["次へ進む"]
  TM -- 通らない --> NG["エラーで戻す"]
```

- 菱形（`{" "}`）は縦にも横にも大きいので、1 枚に 3 つくらいまで。それより多いときは段階ごとに図を分ける（例：「受け取ったとき」と「交換するとき」）。
- 分かれ道の文字（`-- ある -->`）は短くする。

## 4. 分かれ道が多い判定（flowchart LR）

1 つの条件から 3 つ以上に分かれるときは、横（LR）の方が収まりがよい。

```mermaid
flowchart LR
  A{"選択中の<br>チームがある？"} -- ある --> B{"所属している？"}
  B -- はい --> OK["そのまま使う"]
  B -- いいえ --> U["使えないエラー"]
  A -- 空 --> C{"所属の数"}
  C -- "0" --> U
  C -- "1" --> S["それを選ぶ"]
  C -- "2 以上" --> SR["選んでもらう"]
```

- 数字だけの分かれ道の文字は `"0"` のように引用符で囲む。

## 5. 状態の移り変わり（stateDiagram-v2）

画面や処理がどの状態からどの状態へ移るかを見せる。

```mermaid
stateDiagram-v2
  state "awaiting-two-factor" as twofa
  [*] --> idle
  idle --> authorizing: ボタン
  authorizing --> exchanging: 正しい戻り URL
  authorizing --> idle: キャンセル・失敗
  exchanging --> committing: 成功
  exchanging --> twofa: 2FA が要る
  exchanging --> idle: 失敗
  twofa --> committing: 2FA 成功
  twofa --> idle: キャンセル
  committing --> idle: 保存できた
  note right of exchanging
    今は通らない移り変わりは
    矢印を描かず、注記に書く
  end note
```

- ハイフンを含む名前や日本語の名前は `state "表示名" as 短いID` で付ける。
- 矢印の文字に `::` を入れない（`Cache::add` などは文法の誤りになる）。

## 6. 一生（短い stateDiagram-v2）

1 つのもの（コード・Token・予約など）が作られてから消えるまで。

```mermaid
stateDiagram-v2
  state "保存中（60 秒）" as issued
  state "使用済み（120 秒）" as used
  state "期限切れ" as expired
  [*] --> issued: 発行
  issued --> issued: 拒否（使い切らない）
  issued --> used: 検査を通る
  issued --> expired: 60 秒たつ
  used --> [*]
  expired --> [*]
```

## 7. 部品のつながり（flowchart TB）

クラス・ファイルの受け持ちと、どれがどれを呼ぶかを見せる。

```mermaid
flowchart TB
  C1["入口の Controller A<br>開始・callback"]
  C2["入口の Controller B<br>交換 API"]
  OLD["今ある処理<br>（変えていない）"]
  MS["中心の Service<br>受け持ちを 1 行で"]
  H1["補助 1<br>受け持ち"]
  H2["補助 2<br>受け持ち"]
  NT["通知<br>お知らせメール"]
  C1 --> MS
  C1 -->|"条件に合わなければ"| OLD
  C2 --> MS
  MS --> H1
  MS --> H2
  MS --> NT
  OLD --> H1
```

- 箱の 1 行目はクラス名・ファイル名、2 行目に受け持ちを書く。
- 間接の呼び出し（窓口を渡して読み書きさせるなど）は点線（`-.->`）にする。
- 横に 4 つ以上並ぶと幅が広がるので、まとめられる部品は 1 つの箱にまとめる。

## 8. 手順の列（flowchart TB）

決まった順番で進む処理（保存の手順など）。

```mermaid
flowchart TB
  A["1 確かめる"] --> B["2 印を書く"]
  B --> C["3 保存する"]
  C --> D["4 切り替える"]
  D --> E["5 印を消す"]
```

- 箱の頭に番号を付け、図の下の表で各段を説明する。
