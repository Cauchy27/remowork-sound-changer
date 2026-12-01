#!/usr/bin/env python3
"""推敲の前と後を見比べ、図・コード・数字・見出し・表が変わっていないかを確かめる。

使い方:
  python3 -I compare_polish.py BEFORE.md AGY_OUTPUT.txt AFTER.md [--allow-number-order] [--allow-code-order]

AGY_OUTPUT.txt は agy（または代わりのセッション）の出力そのもの。「=====確かめたい点=====」より前を
推敲後の本文として AFTER.md に書く。本文が空なら AFTER.md を作らずに止める。
前と後は、build.py・check_diagrams.py と同じく pandoc（-f gfm）で読んで見比べる（引用・箇条書きの中も含む）。
見比べるもの:
  - 囲みのコードのブロック（図を含む）… 言語名と中身が 1 文字でも違えば止める
  - バッククォートで囲んだ部分（二重のバッククォートも含む）… 増えた・消えた・順番が変わった、で止める
    （順番が変わっただけで、読んで問題が無ければ --allow-code-order で通す）
  - 数字（符号つき。「2FA」のように英字とつながった数字は除く）… 増えた・消えた・順番が変わった、で止める
    （順番が変わっただけで、読んで問題が無ければ --allow-number-order で通す）
  - 見出し … 段と文言と順番
  - 表（行頭に縦棒が無い書き方も含む）… 表ごとの行の数と、各行のセルの数・中身のあるセルの数
  - 番号付きの箇条書き … 始まりの番号と項目の数
  - リンク先・画像のパス（生の HTML の href・src なども）… 文字どおりと順番
バッククォートの部分のまわり（同じ文の中の前後）の語が変わった所は、止めずに一覧で出す
（「有効」と「無効」の入れ替えなどを人が読む）。
言い切りの強さ・条件・済んだことと予定は機械では見られないので、表示した差分を読んで確かめる。

終了コード: 0 = 変わっていない、1 = どれかが変わった（本文が空を含む）、2 = 入力・環境の誤り（pandoc が無いなど）
"""
from __future__ import annotations

import argparse
import collections
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

MARK = "=====確かめたい点====="
NUMBER = re.compile(r"(?<![A-Za-z0-9_.])([-−+]?)(\d+(?:[.,]\d+)*)(?![A-Za-z0-9_])")
CODE_OPEN, CODE_CLOSE = chr(0xE000), chr(0xE001)  # 本文の中のコードの目印（私用領域の文字）
CODE_SPAN = re.compile(CODE_OPEN + "(.*?)" + CODE_CLOSE, re.S)
SENTENCE_END = "。．！？!?\n"
CONTEXT_MAX = 40  # バッククォートの部分の前後に見る字数の上限（同じ文の中だけを見る）
PANDOC_TIMEOUT = 120
WRAPPED = re.compile(r"^```(?:markdown|md)?[ \t]*\n(.*?)\n?```\s*$", re.S)


def find_pandoc() -> str | None:
    return shutil.which("pandoc") or next((c for c in ("/opt/homebrew/bin/pandoc", "/usr/local/bin/pandoc")
                                            if os.path.exists(c)), None)


class Shape:
    """pandoc で読んだ文書の、見比べに使う部分。"""

    def __init__(self) -> None:
        self.blocks: list[tuple[str, str]] = []   # 囲みのコードのブロック（言語名, 中身）
        self.codes: list[str] = []                # バッククォートの部分（出てきた順）
        self.heads: list[tuple[int, str]] = []    # 見出し（段, 文言）
        self.tables: list[list[tuple[int, int]]] = []  # 表ごとの、各行の（セルの数, 中身のあるセルの数）
        self.lists: list[tuple[int, int]] = []    # 番号付きの箇条書き（始まりの番号, 項目の数）
        self.targets: list[str] = []              # リンク先・画像のパス（生の HTML の href・src なども）
        self.texts: list[str] = []                # 段落などの文（コードは目印で囲む）


class _LinkReader(HTMLParser):
    """生の HTML の中のリンク先・読み込み先（href・src・srcset・poster）を集める。"""

    def __init__(self, out: list[str]) -> None:
        super().__init__(convert_charrefs=True)
        self.out = out

    def handle_starttag(self, tag: str, attrs: list) -> None:
        # 属性の名前つきで、タグの中では並べ替えて記録する（src と srcset の入れ替えは拾い、属性の順番だけの違いは拾わない）
        self.out += sorted(f"{tag} {n}={v or ''}" for n, v in attrs
                           if n in ("href", "src", "srcset", "poster", "xlink:href"))

    handle_startendtag = handle_starttag


def raw_targets(html_text: str, shape: "Shape") -> None:
    r = _LinkReader(shape.targets)
    r.feed(html_text)
    r.close()


def inlines(items: list, shape: Shape) -> str:
    out = []
    for x in items:
        t, c = x.get("t"), x.get("c")
        if t == "Str":
            out.append(c)
        elif t in ("Space", "SoftBreak", "LineBreak"):
            out.append(" ")
        elif t == "Code":
            shape.codes.append(c[1])
            out.append(CODE_OPEN + c[1] + CODE_CLOSE)
        elif t in ("Emph", "Strong", "Strikeout", "Superscript", "Subscript", "SmallCaps", "Underline"):
            out.append(inlines(c, shape))
        elif t in ("Link", "Image"):
            shape.targets.append(c[2][0])
            out.append(inlines(c[1], shape))
        elif t in ("Span", "Quoted", "Cite"):
            out.append(inlines(c[1], shape))
        elif t == "Math":
            out.append(c[1])
        elif t == "RawInline":
            if c[0] in ("html", "html5"):
                raw_targets(c[1], shape)
            out.append(c[1])
        elif t == "Note":
            blocks(c, shape)
    return "".join(out)


def table(c: list, shape: Shape) -> None:
    _, caption, _, head, bodies, foot = c
    rows = list(head[1])
    for body in bodies:
        rows += body[2] + body[3]
    rows += foot[1]
    shape.tables.append([(len(r[1]), sum(1 for cell in r[1] if cell[4])) for r in rows])
    blocks(caption[1], shape)
    for r in rows:
        for cell in r[1]:
            blocks(cell[4], shape)


def blocks(items: list, shape: Shape) -> None:
    for b in items:
        t, c = b.get("t"), b.get("c")
        if t in ("Para", "Plain"):
            shape.texts.append(inlines(c, shape))
        elif t == "Header":
            text = inlines(c[2], shape)
            shape.heads.append((c[0], text))
            shape.texts.append(text)
        elif t == "CodeBlock":
            (_, classes, _), body = c
            shape.blocks.append((classes[0] if classes else "", body))
        elif t == "BlockQuote":
            blocks(c, shape)
        elif t == "BulletList":
            for item in c:
                blocks(item, shape)
        elif t == "OrderedList":
            shape.lists.append((c[0][0], len(c[1])))
            for item in c[1]:
                blocks(item, shape)
        elif t == "DefinitionList":
            for term, defs in c:
                shape.texts.append(inlines(term, shape))
                for d in defs:
                    blocks(d, shape)
        elif t == "LineBlock":
            for line in c:
                shape.texts.append(inlines(line, shape))
        elif t == "Div":
            blocks(c[1], shape)
        elif t == "Figure":
            blocks(c[1][1], shape)
            blocks(c[2], shape)
        elif t == "RawBlock":
            if c[0] in ("html", "html5"):
                raw_targets(c[1], shape)
            shape.texts.append(c[1])
        elif t == "Table":
            table(c, shape)


def read_shape(md: str, pandoc: str) -> Shape:
    out = subprocess.run([pandoc, "-f", "gfm", "-t", "json"], input=md, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=PANDOC_TIMEOUT, check=True).stdout
    shape = Shape()
    blocks(json.loads(out)["blocks"], shape)
    return shape


def numbers(shape: Shape) -> list[str]:
    text = "\n".join(CODE_SPAN.sub(" ", t) for t in shape.texts)
    return [(s.replace("−", "-") + n) for s, n in NUMBER.findall(text)]


def code_contexts(shape: Shape) -> list[tuple[str, str, str]]:
    """バッククォートの部分ごとに (前の語, 部分, 後の語) を返す。前後は同じ文の中で、隣の部分を越えない。"""
    out = []
    for text in shape.texts:
        spans = list(CODE_SPAN.finditer(text))
        for i, m in enumerate(spans):
            lo = spans[i - 1].end() if i else 0
            hi = spans[i + 1].start() if i + 1 < len(spans) else len(text)
            pre = text[max(lo, m.start() - CONTEXT_MAX):m.start()]
            post = text[m.end():min(hi, m.end() + CONTEXT_MAX)]
            cut = max(pre.rfind(ch) for ch in SENTENCE_END)
            pre = pre[cut + 1:]
            ends = [post.find(ch) for ch in SENTENCE_END if post.find(ch) >= 0]
            post = post[:min(ends) + 1] if ends else post
            out.append((pre.strip(), m.group(1), post.strip()))
    return out


def changed_around(before: list[tuple[str, str, str]], after: list[tuple[str, str, str]]) -> list[tuple]:
    """同じバッククォートの部分を並びで対応づけ、前後の語が変わった組を返す（順番が動いても対応づける）。"""
    sm = difflib.SequenceMatcher(None, [x[1] for x in before], [y[1] for y in after], autojunk=False)
    pairs, left_b, left_a = [], [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            pairs += list(zip(before[i1:i2], after[j1:j2]))
        else:
            left_b += before[i1:i2]
            left_a += after[j1:j2]
    # 並びで対応しなかった残り（入れ替わったコードなど）は、同じ文字のもの同士を出てきた順に組にする
    rest_a: dict[str, list] = collections.defaultdict(list)
    for y in left_a:
        rest_a[y[1]].append(y)
    for x in left_b:
        if rest_a[x[1]]:
            pairs.append((x, rest_a[x[1]].pop(0)))
    return [(x, y) for x, y in pairs if x != y]


def plain(text: str) -> str:
    """コードの目印をバッククォートに戻して表示する。"""
    return text.replace(CODE_OPEN, "`").replace(CODE_CLOSE, "`")


def show(ctx: tuple[str, str, str]) -> str:
    return f"…{ctx[0]} `{ctx[1]}` {ctx[2]}…"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("before")
    ap.add_argument("agy_output")
    ap.add_argument("after")
    ap.add_argument("--allow-number-order", action="store_true")
    ap.add_argument("--allow-code-order", action="store_true")
    a = ap.parse_args()
    for p in (a.before, a.agy_output):
        if not Path(p).is_file():
            print(f"入力が見つかりません: {p}", file=sys.stderr)
            return 2
    if Path(a.after).resolve() in (Path(a.before).resolve(), Path(a.agy_output).resolve()):
        print("AFTER には BEFORE・AGY_OUTPUT と別のファイルを指定してください。", file=sys.stderr)
        return 2

    before = Path(a.before).read_text(encoding="utf-8")
    raw = Path(a.agy_output).read_text(encoding="utf-8")
    body = raw.split(MARK)[0].strip()
    m = WRAPPED.match(body)
    if m:
        body = m.group(1)
    if not body.strip():
        print("推敲した本文が空です（「確かめたい点」だけの応答、空の囲みなど）。AFTER は作りません。直した版は使わないでください。")
        return 1
    pandoc = find_pandoc()
    if not pandoc:
        print("pandoc が見つかりません。macOS なら `brew install pandoc` で入れられます。", file=sys.stderr)
        return 2
    after = body + "\n"
    try:
        sb, sa = read_shape(before, pandoc), read_shape(after, pandoc)
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, IndexError, TypeError) as e:
        print(f"pandoc で読めませんでした: {e}", file=sys.stderr)
        return 2
    Path(a.after).write_text(after, encoding="utf-8")
    notes = raw.split(MARK)[1].strip() if MARK in raw else "（agy の出力に「確かめたい点」がありません）"

    bad = False
    mer_b = [x for x in sb.blocks if x[0] == "mermaid"]
    mer_a = [x for x in sa.blocks if x[0] == "mermaid"]
    print(f"図: {'同じ' if mer_b == mer_a else '変わった'}（{len(mer_b)} 枚 → {len(mer_a)} 枚）")
    if sb.blocks != sa.blocks:
        bad = True
        print(f"囲みのコードのブロック: 変わった（{len(sb.blocks)} → {len(sa.blocks)}）")
        for i, (x, y) in enumerate(zip(sb.blocks, sa.blocks), 1):
            if x != y:
                print(f"  {i} 個目（{x[0] or '言語名なし'}）の言語名か中身が違う")
    else:
        print(f"囲みのコードのブロック: 同じ（{len(sb.blocks)} 個）")

    cb, ca = collections.Counter(sb.codes), collections.Counter(sa.codes)
    if cb != ca:
        bad = True
        print("バッククォートの部分が変わった:", {"消えた": dict(cb - ca), "増えた": dict(ca - cb)})
    elif sb.codes != sa.codes:
        print("バッククォートの部分の順番が変わった（同じ部分が別の所へ動いた）。下の差分で確かめる")
        bad |= not a.allow_code_order
    else:
        print(f"バッククォートの部分: 同じ（{len(sb.codes)} 個・同じ順番）")

    nb, na = numbers(sb), numbers(sa)
    cnb, cna = collections.Counter(nb), collections.Counter(na)
    if cnb != cna:
        bad = True
        print("数字が変わった:", {"消えた": dict(cnb - cna), "増えた": dict(cna - cnb)})
    elif nb != na:
        print("数字の順番が変わった（同じ数字が別の所へ動いた）。下の差分で確かめる")
        bad |= not a.allow_number_order
    else:
        print(f"数字: 同じ（{len(nb)} 個・同じ順番）")

    if sb.heads != sa.heads:
        bad = True
        print("見出しが変わった:")
        for x, y in zip(sb.heads, sa.heads):
            if x != y:
                print(f"  {'#' * x[0]} {plain(x[1])}  →  {'#' * y[0]} {plain(y[1])}")
        if len(sb.heads) != len(sa.heads):
            print(f"  数: {len(sb.heads)} → {len(sa.heads)}")
    else:
        print(f"見出し: 同じ（{len(sb.heads)} 個）")

    if sb.tables != sa.tables:
        bad = True
        print(f"表の形が変わった（表の数 {len(sb.tables)} → {len(sa.tables)}）")
        for i, (x, y) in enumerate(zip(sb.tables, sa.tables), 1):
            if x != y:
                print(f"  {i} 個目の表: 行 {len(x)} → {len(y)}・行ごとの（セルの数, 中身のあるセルの数） {x} → {y}")
    else:
        print(f"表の形: 同じ（{len(sb.tables)} 個）")

    if sb.lists != sa.lists:
        bad = True
        print(f"番号付きの箇条書きが変わった（始まりの番号, 項目の数）: {sb.lists} → {sa.lists}")
    else:
        print(f"番号付きの箇条書き: 同じ（{len(sb.lists)} 個）")

    if sb.targets != sa.targets:
        bad = True
        print("リンク先・画像のパスが変わった:")
        for x, y in zip(sb.targets, sa.targets):
            if x != y:
                print(f"  {x}  →  {y}")
        if len(sb.targets) != len(sa.targets):
            print(f"  数: {len(sb.targets)} → {len(sa.targets)}")
    else:
        print(f"リンク先・画像のパス: 同じ（{len(sb.targets)} 個）")

    a_lines, b_lines = before.splitlines(), after.splitlines()
    ops = [op for op in difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False).get_opcodes() if op[0] != "equal"]
    print(f"\n書き換わったまとまり: {len(ops)} か所（言い切りの強さ・条件・済んだことと予定が変わっていないかを読む）")
    for _, i1, i2, j1, j2 in ops:
        for x in a_lines[i1:i2]:
            print("- " + x)
        for y in b_lines[j1:j2]:
            print("+ " + y)
        print("~~")
    around = changed_around(code_contexts(sb), code_contexts(sa))
    if around:
        print(f"\nコードのまわりで語が変わった所: {len(around)} か所（止めない。意味が入れ替わっていないかを読む）")
        for x, y in around:
            print("- " + show(x))
            print("+ " + show(y))
    print("\nagy の「確かめたい点」:\n" + notes)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
