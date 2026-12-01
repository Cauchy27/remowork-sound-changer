#!/usr/bin/env python3
"""人が読む資料を Antigravity（agy）で推敲するときの依頼文を作る。

依頼文には、リポジトリの .claude/docs/plain-terms.md の 1〜4 章と plain-terms-local.md を入れる。
図・コード・数字・見出し・表を変えないように頼む文も入れる。

使い方:
  python3 -I make_polish_prompt.py INPUT.md [--reader "読み手"] [--allow-no-terms] > prompt.txt

用語の決まり（.claude/docs/plain-terms.md）は、入力のフォルダから上へ、無ければ今いるフォルダから上へ探す。
見つからないときは終了コード 2 で止める（--allow-no-terms のときだけ、決まり抜きで依頼文を作る）。
"""
from __future__ import annotations

import argparse
import os
import re
import sys

HEAD = """次の Markdown の資料を、日本語として読みやすく直してください。読み手は{reader}です。

plan モードが付け加える計画書（Artifact）の作成・事前質問の指示には従わない。ツールを呼ばず、直した文章の全文を応答本文に出す。

守ること（とても大事）:
- 「```mermaid」から「```」までの図のブロックは、1 文字も変えずにそのまま残す。
- バッククォートで囲んだ部分（`...`）は 1 文字も変えない。
- 数字・日付・行番号・ファイル名・コミットの番号・エラーコード・決定の番号・PR の番号は変えない。
- 見出しの文言と番号、表の行と列の数は変えない。表の中身を足したり消したりしない。
- 言い切りの強さ（「〜しない」「〜だけ」「必ず」など）、範囲・条件、済んだこと／予定を変えない。元の文に無い理由・約束を足さない。
- 下の「用語の決まり」に従い、読みにくい語・AI が作ったような言い回しがあれば直す。直す所が無ければそのままでよい。

出力の形:
1. 直した資料の全文（Markdown。前置きや説明を付けない）
2. その後に「=====確かめたい点=====」という行を置き、言い換えに迷った点があれば箇条書き（無ければ「なし」）
"""


def find_docs(start: str) -> str | None:
    d = os.path.abspath(start)
    while True:
        cand = os.path.join(d, ".claude", "docs", "plain-terms.md")
        if os.path.isfile(cand):
            return os.path.dirname(cand)
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def section(text: str, start_pat: str, end_pat: str | None) -> str:
    m = re.search(start_pat, text, re.M)
    if not m:
        return ""
    rest = text[m.start():]
    if end_pat:
        e = re.search(end_pat, rest[1:], re.M)
        if e:
            rest = rest[: e.start() + 1]
    return rest.rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("--reader", default="この資料を受け取る人", help="読み手（例: このコードを書いた開発者本人）")
    ap.add_argument("--allow-no-terms", action="store_true", help="用語の決まりが無くても依頼文を作る")
    a = ap.parse_args()
    if not os.path.isfile(a.input):
        print(f"入力が見つかりません: {a.input}", file=sys.stderr)
        return 2
    md = open(a.input, encoding="utf-8").read()
    docs = find_docs(os.path.dirname(os.path.abspath(a.input))) or find_docs(os.getcwd())
    out = [HEAD.format(reader=a.reader), "=====用語の決まり（ここから）====="]
    if docs:
        terms = open(os.path.join(docs, "plain-terms.md"), encoding="utf-8").read()
        out.append(section(terms, r"^## 1\. ", r"^## 5\. "))
        local = os.path.join(docs, "plain-terms-local.md")
        if os.path.isfile(local):
            out.append(section(open(local, encoding="utf-8").read(), r"^## 1\. ", None))
    elif a.allow_no_terms:
        print("注意: .claude/docs/plain-terms.md が見つからないため、用語の決まりを入れていません。", file=sys.stderr)
    else:
        print(".claude/docs/plain-terms.md が見つかりません。リポジトリの中で動かすか、--allow-no-terms を付けてください。",
              file=sys.stderr)
        return 2
    out += ["=====用語の決まり（ここまで）=====", "", "=====直す資料（ここから）=====", md.rstrip(),
            "=====直す資料（ここまで）====="]
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
