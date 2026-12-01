# md-to-html-pdf 詳細リファレンス

SKILL.md から参照する細かい決まり。`{S}` はこのスキルのフォルダの絶対パスを指す。スクリプトはどれも `python3 -I` で動かす（スクリプトのフォルダを読み込み先に足さないため）。

---

## 1. スクリプトの使い方

### 1.1 build.py

```bash
python3 -I "$S/scripts/build.py" INPUT.md --title "資料の名前" \
  [--subtitle "対象・日付"] [--out-dir DIR] [--name BASENAME] \
  [--no-pdf] [--no-toc] [--toc-depth 3] [--template PATH] \
  [--mermaid-version 11.4.1] [--chrome PATH] [--keep-temp]
```

| オプション | 中身 |
|---|---|
| `--title` | ページの一番上の見出し（MD には `#` の見出しを書かない） |
| `--subtitle` | 見出しの下の 1 行（ブランチ・コミット・日付など） |
| `--out-dir`・`--name` | 出力先と名前（既定は入力と同じフォルダ・同じ名前） |
| `--no-pdf` | HTML だけ作る |
| `--no-toc`・`--toc-depth` | 目次を付けない・目次に入れる見出しの深さ |
| `--template` | 見た目を替える（6 章） |
| `--chrome` | Chrome の場所（環境変数 `CHROME_PATH` でもよい。渡した場所に無ければ止まる） |
| `--keep-temp` | 途中の HTML を残す（どこで壊れたかを調べるとき） |

終了コード：0 = できた、1 = 作れなかった（図が描けない・使えない HTML や画像がある）、2 = 入力・環境の誤り（入力が無い・pandoc や Chrome が無い・時間切れ）。Chrome は 180 秒、pandoc は 120 秒で打ち切る。

### 1.2 check_diagrams.py・measure_diagrams.py

| スクリプト | 中身と終了コード |
|---|---|
| `check_diagrams.py INPUT.md [--list]` | 図の文法だけを見る。図は build.py と同じく pandoc で読んで見つける（引用・箇条書きの中の図も含む）。言語名が小文字の `mermaid` の囲みだけが図で、`Mermaid` のように大文字を含むものと、生の HTML で書いた図（`<pre class="mermaid">`・`<div class="mermaid">` など、class に mermaid を含むタグ）は誤りとして知らせ、Chrome を使う前に 1 で止まる。`--list` は文法を見ずに、見つけた図の行だけを出す（Chrome・ネットを使わない）。0 = 誤りなし、1 = 誤りのある図・図の書き方の誤りがある（何枚目・何行目かを出す）、2 = 調べられなかった（pandoc が無いときも） |
| `measure_diagrams.py OUTPUT.html` | 0 = 気になる図なし、1 = PDF での縮みの割合が 0.6 より小さい図がある、2 = 測れなかった |

文法は通っても描くときに失敗する図は、`check_diagrams.py` では見つからない。`build.py` が 1 で止まって知らせる。

### 1.3 make_polish_prompt.py・compare_polish.py

5 章を見る。

---

## 2. MD の書き方

- 見出しは `##`（章）・`###`（節）・`####` まで。`##` ごとに PDF は改ページする。目次は `###` まで。
- 章の番号は見出しの文字に入れる（`## 3. 安全のしくみ`）。本文から「3 章」「7.5」と指せる。
- 表の中で縦棒を使うときは全角の `｜` にする（半角の縦棒は列の区切りになる）。
- コード・ファイル名・関数名・エラーコードはバッククォートで囲む。推敲のときに変えない目印にもなる。
- 場所は `ファイル:行` で書き、行番号がどのコミットのものかを 0 章に書く。
- 呼び名（「開始口」など）を使うときは、0 章の「この資料での呼び方」で先に説明する。
- 「〜のため」と理由を書くのは、コード・コメント・仕様書に理由が書いてあるときだけ。無いときは「こうしておくと〜」と、起きることだけを書く。
- 画像は資料のそばのフォルダに置き、相対パスで書く（`![説明](images/画面.png)`）。build.py が HTML に埋め込むので、`--out-dir` で別の場所に出しても欠けない。外の URL の画像は使えない（ダウンロードして置く）。使える形式は png・jpg・gif・svg・webp。
- `<script>`・`<iframe>`・`<object>`・`<embed>`・イベントの属性（`onclick=` など）・`javascript:` のリンクは書かない（build.py が止める）。
- ほかのファイルや外から読み込む書き方（`<img>` 以外の `src`・`srcset`・`poster`、`style` や `<style>` の `url(…)`・`@import`、`<link>`（data: でも）・`<base>` の `href`、`<meta http-equiv="refresh">` など）は書かない（build.py が止める。図のラベルの中も、図を描いた後に確かめる）。CSS は細かく読まずに疑わしいものを止めるので、`style`・`<style>` の中の `\`（エスケープ）・`@import`・画像関数（`image-set()`・`cross-fade()` など）と、文字列や注釈の中も含めた data: と `#` 以外の `url(…)` は止まる。HTML に埋め込めるのは、資料のそばに置いた画像を `![説明](パス)` か `<img src>` で書いたものだけ。リンク（`[説明](https://…)`・`<a href>`）はよい。
- 図は小文字の ` ```mermaid ` の囲みで書く（`Mermaid` や、生の HTML で書いた `<pre class="mermaid">`・`<div class="mermaid">` は図にならず、check_diagrams.py・build.py とも止める）。`<!--diagram-scripts-->` は図を描く仕組みの印なので、資料に書かない（build.py が止める）。
- HTML のコメント（`<!-- -->`）は出力から落とされる。
- 技術仕様書の章立ては `{S}/assets/tech-spec-template.md`。最初に「ひとことで言うと」と全体の図、最後に「残っていること・食い違い」を置くと、読み手が全体をつかみやすい。

---

## 3. 図の決まり

型ごとの書き方と見本は `{S}/assets/diagram-patterns.md` にある。この章は大きさと選び方だけを書く。

### 3.1 大きさ

PDF（A4・余白 12mm）の本文の幅はおよそ 700px。図はこの幅と高さ 756px（200mm）に収まるよう縮む。縮みの割合が 0.6 を下回ると字が読みにくい（`measure_diagrams.py` が知らせる）。

| 図のもとの大きさ | 直し方 |
|---|---|
| 幅 1,200px 超え | 横（LR）を縦（TB）にする。ラベルを短くする。横に並ぶ箱をまとめる |
| 高さ 1,300px 超え | 図を 2 つに分ける（例：「受け取ったとき」と「交換するとき」）。菱形を減らす |
| シーケンス図で幅が広い | 登場するものを 5〜6 個までにする。メッセージを 20 字くらいまでにする |

### 3.2 型の選び方

| 見せたいこと | 型（diagram-patterns.md の番号） |
|---|---|
| 何と何がつながっているか | 1 全体の構成・7 部品のつながり |
| 誰が誰に何を送るか（時間の順） | 2 やり取りの流れ |
| 条件で分かれる処理 | 3 判定の流れ（分かれ道が 3 つ以上なら 4） |
| 状態がどう移るか | 5 状態の移り変わり・6 一生 |
| 決まった順番の手順 | 8 手順の列 |

文法で気をつけること（`::`・`autonumber`・数字だけの分かれ道・色）は、diagram-patterns.md の各型の注意にまとめてある。

---

## 4. 事実を集める（担当に頼むとき）

調べる範囲が広いときは、リポジトリ・層ごとに担当を分け、1 つの返答で並べて起動する。判断の質が要るので、上位のモデルを指定する。

```python
# 1 つの返答で、担当の数だけ並べて起動する
Agent(
  subagent_type="general-purpose",
  model="opus",
  description="サーバー側の実装の事実を集める",
  prompt="""
    ゴール: {リポジトリ} のブランチ {ブランチ}（HEAD {SHA}）で、main に対して何を実装したかを、
    解説資料の材料として事実だけで整理する。資料本体は依頼元が書く。あなたは事実の一覧を作る。
    場所: {パス}。差分は `git -C {パス} diff origin/main...HEAD`。読み取りだけ。
    ファイルの編集・git の書き込み・`.env*` と秘密の値の置き場所を読むことはしない。
    前提（コードで必ず確かめる）: {途中で方針が変わった点・今は通らないコードなど}
    まとめてほしいこと（すべて今の HEAD で確かめ、`ファイル:行` を添える。推測は「推測」と書く）:
      1 入口 2 部品の受け持ち 3 端から端までの流れ（番号つき）4 判定の分かれ方 5 エラー
      6 保存するもの 7 通知・ログ 8 設定 9 今ある機能への影響 10 テスト（数と数え方）
      11 文書とコードの食い違い
    出力: `.tmp/{task}/{名前}.md` に書く。返答は 3〜5 行の要約だけにする。
  """,
)
```

事実の一覧は、資料と一緒に残すと後で行番号を引ける（例：`.docs/reports/YYYYMMDD-{話題}-facts-{側}.md`）。

---

## 5. 推敲の手順（Antigravity）

人に渡す資料は、`.claude/docs/plain-terms.md` の 5 章に従って Antigravity で推敲する（使えないときの代わり方も同じ章）。秘密の値・個人情報・社外に出せない内容と、外へ送ってよいか分からない内容は送らない。途中のファイルは、実行ごとに `.tmp/{task}/` の下へ作る別のフォルダ（下の `$W`）に置き、前の実行のファイルを使わない。終わったら消す。

送る前に、agy が定額の認証（Google OAuth）で動くことを確かめる。`GEMINI_API_KEY`・`GOOGLE_API_KEY`・`GOOGLE_GENAI_USE_VERTEXAI` のどれかが設定済み、または認証の方式を確かめられないときは、agy を呼ばずに人に確かめる（ai-cli-execution スキルがあれば、その reference.md 3 章「有料 API への接続確認」の手順）。

```bash
mkdir -p .tmp/{task} && W=$(mktemp -d ".tmp/{task}/polish.XXXXXX") || exit 1   # 実行ごとに別のフォルダ
echo "W=$W"
python3 -I "$S/scripts/make_polish_prompt.py" 資料.md --reader "読み手" > "$W/prompt.txt" || exit 1
[ -s "$W/prompt.txt" ] || { echo "依頼文が空"; exit 1; }
# ここまでで依頼文ができる。この先の agy の確かめ（次の 3 行）か agy の実行（使用量の上限・認証切れなど）で
# 止まったときは、この $W/prompt.txt を下の「使えないとき」の別のセッションへ渡す（上限超え・cat の失敗では渡さない）
command -v agy >/dev/null || { echo "agy が入っていない"; exit 1; }
MODELS=$(agy models) || { echo "agy models が失敗した"; exit 1; }
printf '%s\n' "$MODELS" | grep -q '^gemini-4-hydrogen-high' || { echo "モデルが無い"; exit 1; }
[ "$(wc -c < "$W/prompt.txt")" -le 150000 ] || { echo "150,000 バイト超（agy の上限）。資料を章で分けて送る"; exit 1; }
PROMPT=$(cat "$W/prompt.txt") || exit 1
AGY_LOG=$(mktemp "$W/agy-cli.XXXXXX") || exit 1; echo "AGY_LOG=$AGY_LOG"   # 実行ごとのログ（動いたモデルを確かめる）
agy --model gemini-4-hydrogen-high --mode plan --print-timeout 15m --output-format text \
  --log-file "$AGY_LOG" -p "$PROMPT" > "$W/agy-out.txt" || exit 1
sed '/=====確かめたい点=====/,$d' "$W/agy-out.txt" | grep -q '[^[:space:]]' || { echo "agy の出力に本文が無い"; exit 1; }   # 本文が空のまま見比べに進まない
python3 -I "$S/scripts/compare_polish.py" 資料.md "$W/agy-out.txt" "$W/polished.md" || exit 1   # 1 なら直した版を使わない
grep -q '[^[:space:]]' "$W/polished.md" || { echo "推敲した本文が空（確かめたい点だけの応答など）"; exit 1; }
```

- 実際に動いたモデルは、`$AGY_LOG` の `label="…"` の値で確かめる。ログがあり、`Print mode: starting` がちょうど 1 件で、`label` の値が 1 種類のときだけ記録し、1 つでも欠ければ「未確認」とする。`--log-file` を付けずに流したときも「未確認」とし、既定のログからは探さない。手順とモデルの指定の正本は ai-cli-execution スキルの reference.md 6 章（無ければ plain-terms.md の 5 章）で、食い違えばそちらに従う。

```bash
AGY_LOG="{上で表示された AGY_LOG のパス}"   # 同じシェルで続けて流すなら不要
n=$(grep -ac 'Print mode: starting' "$AGY_LOG" 2>/dev/null); labels=$(grep -ao 'label="[^"]*"' "$AGY_LOG" 2>/dev/null | sort -u)
if [ "${n:-0}" -eq 1 ] && [ "$(printf '%s\n' "$labels" | grep -c .)" -eq 1 ]; then echo "$labels"; else echo "未確認"; fi
```

- `make_polish_prompt.py` は `.claude/docs/plain-terms.md` が見つからないと 2 で止まる（決まり抜きで進めるときだけ `--allow-no-terms`）。
- `compare_polish.py` は前と後を build.py と同じく pandoc で読み、囲みのコードのブロック（図を含む。引用・箇条書きの中も）・バッククォートの部分（二重のバッククォートも。順番まで）・数字（符号と順番まで）・見出し（段と文言）・表（行頭に縦棒が無い書き方も含め、表ごとの行の数と、各行のセルの数・中身のあるセルの数）・番号付きの箇条書き（始まりの番号と項目の数）・リンク先と画像のパス（生の HTML の `href`・`src` なども）を見比べる。どれかが違うか、推敲した本文が空なら 1 を返すので、直した版を使わない。順番が動いただけで、読んで問題が無ければ `--allow-number-order`・`--allow-code-order` で通す。入力・環境の誤り（pandoc が無いなど）は 2。
- バッククォートの部分のまわり（同じ文の中の前後）の語が変わった所（「有効にする `enable`」が「無効にする `enable`」になった、など）は、止めずに「コードのまわりで語が変わった所」として一覧に出る。順番が動いたコードも、並びで対応づけて見る。0 でも必ず読む。
- 0 でも、表示された差分を読み、言い切りの強さ・条件・済んだことと予定が変わっていないかを確かめる。
- agy の「確かめたい点」に挙がった語は、0 章の「この資料での呼び方」で説明するか、言い換える。
- よければ、`$W/polished.md` に本文がある（空白だけでない）ことを確かめてから `資料.md` に置き換え、SKILL.md の手順 3 から作り直す。終わったら `$W` を消す。
- agy が使えない・入っていないときは、plain-terms.md の 5 章の「使えないとき」「入っていないとき」に従う。Gemini の別のモデルへは切り替えない。同じ AI の会話を引き継がない別のセッション（Claude なら `claude -p`、Codex なら新しい `codex exec`）に、この実行の `$W/prompt.txt`（上のコマンドで agy を確かめる前に作ってある）を渡して直させる。出力は同じ `$W` に置き、空白だけでないことを確かめてから同じく `compare_polish.py` で見比べる。その CLI を呼ぶ前も、有料の接続にならないことを確かめる（ai-cli-execution スキルがあれば、その reference.md 3 章でその CLI の行を確かめる。無ければ `ANTHROPIC_API_KEY`・`OPENAI_API_KEY` などの設定と認証の方式を確かめ、分からなければ呼ばずに人に確かめる）。それも無理なら自分で plain-terms の決まりで直す。どの場合も「Antigravity での推敲はしていない（理由）」と書き添え、別のセッションで推敲したときは「別のセッションの {AI の名前} で推敲した」も添える。

---

## 6. 仕組みと、見た目の変え方

1. pandoc（`-f gfm`）が MD を HTML にする。```` ```mermaid ```` は `<pre class="mermaid"><code>…</code></pre>` になるので、`<code>` を外す。使えない HTML があればここで止め、画像を data URI にして埋め込む。
2. ヘッドレスの Chrome がその HTML を開き、Mermaid（`theme: neutral`）が図を SVG にする。すべての図に SVG ができると `body` に `data-mermaid="done"` が付く。`--dump-dom` で描き終わった DOM を取り出す。
3. `<!--diagram-scripts-->` から `<!--/diagram-scripts-->` までと、HTML のコメントを消す。HTML は外から何も読み込まない 1 ファイルになる。
4. Chrome の `--print-to-pdf` で A4 の PDF にする。印刷用の CSS で、章（`##`）ごとの改ページ、図・表の行・コードの途中で切らない、図の高さは 200mm まで、を決めている。

見た目を変えるとき：

- スキルの中の `assets/template.html` を直すと、配布（deploy-skill.py の `--apply`）のときに配布元の版で上書きされる。リポジトリだけの見た目にしたいときは、写しをスキルのフォルダの外（例：`.claude/docs/md-to-html-pdf-template.html`）に置き、`--template` で渡す。
- テンプレートも、ほかのファイルや外から何も読み込まない形にする（外のフォントの `<link>` などは build.py が止める。図を描くための Mermaid の読み込みだけは `<!--diagram-scripts-->` の印の中に置き、出力から消える）。
- 色は `:root` の変数、図の見た目は `mermaid.initialize` の設定で決まる。図に色を付けない決まりにしているのは、ここだけで見た目をそろえるため。
- 余白（`@page`）や図の高さの上限（`.mermaid svg` の `max-height`）を変えたら、`measure_diagrams.py` の `CONTENT_WIDTH`・`MAX_HEIGHT` も合わせて直す。
- 変えたら `assets/diagram-patterns.md` と `assets/tech-spec-template.md` を作り直して見比べる。

---

## 7. 困ったとき

| 出たこと・起きること | 原因と直し方 |
|---|---|
| 「図を描けませんでした: 応答なし」 | ネットにつながらない（Mermaid を読めない）・Chrome が起動できない。`--keep-temp` で途中の HTML を残して開いてみる |
| 「図を描けませんでした: error:…」 | 図の文法・描画の失敗。`check_diagrams.py` で何枚目かを見る。文法が通るなら、その図を小さく分けて試す |
| 「外の画像は使えません」「画像が見つかりません」 | 画像をダウンロードして資料のそばに置き、相対パスで書く（2 章） |
| 「資料に、ほかのファイルや外から読み込む書き方があります」 | 画像は資料のそばに置いて `![説明](パス)` か `<img src>` に書き換える。動画・CSS の背景画像・別の CSS は HTML に埋め込めないので使わない（PDF に要る絵は静止画にして `![説明](パス)` で入れる）。図のラベルの画像も同じ。`--template` で渡したテンプレートの中も確かめる（2 章・6 章） |
| 「図の言語名に大文字があります」 | 図の囲みを ` ```mermaid `（小文字）にする |
| 「生の HTML で書いた図（class に mermaid を含むタグ）が…」「図の数が合いません」 | 図を ` ```mermaid ` の囲みで書き直す。`check_diagrams.py --list` で図の場所を確かめる |
| 「資料に <!--diagram-scripts--> か <!--/diagram-scripts--> の印があります」 | その印を資料から消す（図を描く仕組みが使う印のため） |
| 「資料に使えない HTML があります」 | `<script>` などを MD から消す（2 章） |
| 「Chrome の出力が途中で切れました」 | Chrome の書き出しがまれに途中で切れる。build.py は 3 回まで取り直す。それでも出るなら、もう一度流す。`measure_diagrams.py` も、`</body>` まで無い（途中で切れた）HTML は測らずに 2 で止まるので、build.py で作り直す |
| 「… 秒たっても終わらなかった」 | Chrome・pandoc が止まった。もう一度流す。続くなら Chrome を終わらせてから |
| PDF の図の字が小さい | `measure_diagrams.py` の「気になる点」のとおり直す（3.1） |
| 白いだけのページが続く | 図がページの残りに入らず次へ送られている。図を小さくするか分ける |
| 表の列がずれる | セルの中に半角の縦棒がある。全角の `｜` にする |
| 目次の項目が多すぎる | `--toc-depth 2` |
| pandoc が無い | macOS なら `brew install pandoc`（入れるのは利用者に頼む） |
