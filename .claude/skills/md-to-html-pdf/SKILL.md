---
name: md-to-html-pdf
description: |
  Markdown の技術資料を図入りの HTML と A4 の PDF にする。
  Mermaid の図を含む技術仕様書・実装の解説・調査の報告を、図つきの資料にして残す・渡すときに使う。チャットで説明するだけの依頼には使わない。「技術の資料を PDF に」「MD を HTML と PDF に」「MD → HTML → PDF」「図つきの解説資料」「実装の解説資料」「技術仕様書を PDF に」「Mermaid の図つき PDF」で発動。経営層向けのプレゼン用 HTML は html-spec-generator を使う。
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, Agent
execution_type: hybrid
version: 1.1.0
updated: 2026-12-01
---

# MD → HTML → PDF（技術仕様書）

## 目的

Markdown（Mermaid の図を含む）で書いた技術仕様書・実装の解説・調査の報告を、図を SVG で描き込んだ HTML（外から何も読み込まない 1 ファイル）と、A4 の PDF にする。見た目（字・色・枠・表・章ごとの改ページ）は `assets/template.html` で決まっているので、どの資料も同じ見た目になる。中身の型は `assets/tech-spec-template.md`（技術仕様書のひな形）、図の型は `assets/diagram-patterns.md` から写す。

開発者が読む技術の資料を作るスキルで、経営層向けのプレゼン用 HTML（確認書類・テスト手順書）は html-spec-generator スキルが受け持つ。

## 入力と前提

入力は、自分たちで書いた MD と、書く材料になるコード・コミット・テストの結果。`<script>` などの HTML は build.py が止める。

| ファイル | 中身 |
|---|---|
| `scripts/build.py` | MD → HTML（図と画像を埋め込む）→ PDF |
| `scripts/check_diagrams.py` | 図を 1 枚ずつ文法チェックし、誤りのある図の行を出す |
| `scripts/measure_diagrams.py` | PDF で字が小さくなる図を知らせる |
| `scripts/make_polish_prompt.py`・`scripts/compare_polish.py` | Antigravity での推敲の依頼文を作る・推敲の前後を見比べる |
| `assets/template.html` | ページの見た目（pandoc のテンプレート） |
| `assets/tech-spec-template.md` | 技術仕様書のひな形（章立て・表・図の置き場所） |
| `assets/diagram-patterns.md` | 図の型の見本 8 つ（全体の構成・やり取り・判定・状態など） |

- 要るもの：`python3`・`pandoc`・Google Chrome（または Chromium）。macOS で確かめた。ほかの OS では `CHROME_PATH` と日本語の字体（Noto Sans CJK JP）が要る。
- 図を描く間だけ Chrome が `cdn.jsdelivr.net` から Mermaid を読み込む。でき上がった HTML は外から何も読み込まない。
- 推敲（手順 6）は `.claude/docs/plain-terms.md` の 5 章に従う（`agy` の起動の手順は、ai-cli-execution スキルがあればその reference.md）。
- pandoc・Mermaid の書き方で迷ったら、記憶に頼らず、使えるときは Context7 MCP で確かめる。Mermaid は版 11.4.1 に固定している（替えるときは `build.py` と `check_diagrams.py` の両方に `--mermaid-version` を渡し、図の見本で描けるかを確かめる）。
- 調べるコードが 3 ファイル以上・リポジトリが複数あるときは、担当（Agent）に分けて「事実の一覧」（`ファイル:行` つき）をファイルに書かせ、返答は要約だけにさせる。起動の書き方は [reference.md](./reference.md) 4 章。

## 手順

以下の `{S}` は、このスキルのフォルダの絶対パス（例：`S="$(git rev-parse --show-toplevel)/.claude/skills/md-to-html-pdf"`）。スクリプトは `python3 -I` で動かす。

1. **材料を集める。** コード・コミット・テストの結果で、書くことを確かめる。大きいときは担当に分けて事実の一覧を作らせる（[reference.md](./reference.md) 4 章）。
2. **MD を書く。** 技術仕様書なら `{S}/assets/tech-spec-template.md` を写し、`[角括弧]` を埋め、冒頭の注記を消す。当てはまらない章は消して番号を詰める。見出しは `##` から（資料の名前は手順 4 の `--title` で付ける）で、`##` ごとに PDF は改ページする。図は `{S}/assets/diagram-patterns.md` から近い型を写す。画像は資料のそばに置き、相対パスで書く（build.py が埋め込む。外の URL の画像は使えない）。人が読む文章なので、`.claude/docs/plain-terms.md` があればその決まりで書く。細かい決まりは [reference.md](./reference.md) 2・3 章。置き場所はリポジトリの決まりに従う（例：`.docs/reports/YYYYMMDD-{話題}.md`）。
3. **図の文法を確かめる。** `python3 -I "$S/scripts/check_diagrams.py" 資料.md`。誤りがあれば、何枚目・何行目かが出る。直してからもう一度流す。
4. **HTML と PDF を作る。** `python3 -I "$S/scripts/build.py" 資料.md --title "資料の名前" --subtitle "対象・日付"`。同じフォルダに `資料.html` と `資料.pdf` ができる（`--out-dir`・`--name` で替えられる）。止まったら、出た理由を [reference.md](./reference.md) 7 章で引く。
5. **大きさと見た目を確かめる。** `python3 -I "$S/scripts/measure_diagrams.py" 資料.html`。「気になる点」が出た図は [reference.md](./reference.md) 3 章のとおり直して手順 3 から。最後に PDF を Read の `pages` で数ページずつ開き（全ページを一度に開かない）、図・画像が欠けていないか・白いだけのページが続いていないかを目で見る。
6. **推敲する（人に渡す資料のとき）。** `make_polish_prompt.py` で依頼文を作り、Antigravity（`agy`）に直させ、`compare_polish.py` で前後を見比べる。途中のファイルは `.tmp/{task}/` に置き、終わったら消す。手順は [reference.md](./reference.md) 5 章。直した版を MD に戻したら手順 3 から作り直す。
7. **渡す。** 3 つのファイル（MD・HTML・PDF）の場所を伝える。

## 判断基準

- 書いたことはコード・コミット・テストの結果で確かめる。確かめられないことは「推測」と書く。
- 図には色を付けない（`style`・`classDef` を使わない）。見た目は template.html だけでそろえる。
- `.claude/docs/plain-terms.md` が無いリポジトリでは推敲を飛ばし、推敲していないことを伝える。`agy` が使えない・入っていないときは、plain-terms.md の 5 章の「使えないとき」「入っていないとき」に従う（Gemini の別のモデルへ切り替えず、同じ AI の会話を引き継がない別のセッションで推敲する。それも無理なら自分で直す。どの場合も Antigravity で推敲していないことと理由を書き添え、別のセッションで推敲したときはその AI の名前も添える）。
- `compare_polish.py` が 1 を返したら、直した版を使わない。0 でも、表示された差分を読み、言い切りの強さ・条件・済んだことと予定が変わっていないかを確かめる。
- 秘密の値・個人情報・社外に出せない内容は資料に書かず、推敲で外へ送る前にも確かめる。外へ送ってよいか分からない内容は推敲に出さない。有料の接続になりうる、または接続先を判定できないときは、`agy` も代わりのセッションの CLI も呼ばずに人に確かめる（plain-terms.md の 5 章「渡す内容」「有料の接続になりそうなとき」）。
- 送り先と送り方が依頼で決まっているときだけ送る。資料の置き場所が Git の管理下なら、コミットは指示があるときだけ。

## 成果物と停止条件

- 成果物：MD・HTML・PDF の 3 ファイル（置き場所はリポジトリの決まり、無ければ依頼で決めた場所）。人に渡す資料は、推敲したときは推敲した版。
- 完了：`check_diagrams.py` で文法の誤りが無く、`build.py` が 0 で終わり、`measure_diagrams.py` で気になる図が無く、PDF を目で見て図・画像の欠けと白いだけのページの続きが無い。人に渡す資料は、推敲したとき（`agy` でも別のセッションでも）は `compare_polish.py` が 0 を返し、Antigravity で推敲しなかったときはその理由を添えて伝えている。
- 停止：`build.py` が 1（図が描けない・使えない HTML や画像がある）か 2（入力・環境の誤り・時間切れ）で止まり、[reference.md](./reference.md) 7 章で直せないときは、出た理由・どの図か・試したことを伝えて止まる。pandoc・Chrome が無いときは入れるのを利用者に頼む。
