#!/usr/bin/env python3
"""推敲の前と後を見比べ、図・コード・数字・見出し・表が変わっていないかを確かめる。

使い方:
  python3 -I compare_polish.py BEFORE.md AGY_OUTPUT.txt AFTER.md [--allow-number-order]

AGY_OUTPUT.txt は agy の出力そのもの。「=====確かめたい点=====」より前を推敲後の本文として AFTER.md に書く。
見比べるもの:
  - 囲みのコードのブロック（図を含む）… 中身が 1 文字でも違えば止める
  - バッククォートで囲んだ部分 … 数が違えば止める
  - 数字（符号つき。「2FA」のように英字とつながった数字は除く）… 増えた・消えた・順番が変わった、で止める
    （順番が変わっただけで、読んで問題が無ければ --allow-number-order で通す）
  - 見出し … 文言と順番
  - 表 … 表ごとの行の数と、各行の列の数
言い切りの強さ・条件・済んだことと予定は機械では見られないので、表示した差分を読んで確かめる。

終了コード: 0 = 変わっていない、1 = どれかが変わった、2 = 入力の誤り
"""
from __future__ import annotations

import argparse
import collections
import difflib
import re
import sys
from pathlib import Path

MARK = "=====確かめたい点====="
FENCE_OPEN = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
NUMBER = re.compile(r"(?<![A-Za-z0-9_.])([-−+]?)(\d+(?:[.,]\d+)*)(?![A-Za-z0-9_])")


def split_fences(md: str) -> tuple[list[tuple[str, str]], str]:
    """囲みのコードのブロック（情報の文字列, 中身）の一覧と、ブロックを除いた本文を返す。"""
    lines = md.split("\n")
    blocks: list[tuple[str, str]] = []
    rest: list[str] = []
    i = 0
    while i < len(lines):
        m = FENCE_OPEN.match(lines[i])
        if m and not (m.group(2)[0] == "`" and "`" in m.group(3)):
            fence, info, body = m.group(2), m.group(3).strip(), []
            close = re.compile(r"^ {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$")
            i += 1
            while i < len(lines) and not close.match(lines[i]):
                body.append(lines[i])
                i += 1
            blocks.append((info, "\n".join(body)))
            rest.append("")
        else:
            rest.append(lines[i])
        i += 1
    return blocks, "\n".join(rest)


def inline_codes(text: str) -> collections.Counter:
    return collections.Counter(re.findall(r"`[^`\n]+`", text))


def numbers(text: str) -> list[str]:
    text = re.sub(r"`[^`\n]+`", " ", text)
    return [(s.replace("−", "-") + n) for s, n in NUMBER.findall(text)]


def headings(text: str) -> list[str]:
    return re.findall(r"^#{1,6} .*$", text, re.M)


def tables(text: str) -> list[list[int]]:
    out: list[list[int]] = []
    current: list[int] = []
    for line in text.split("\n"):
        s = line.strip()
        if s.startswith("|"):
            s = re.sub(r"`[^`\n]+`", "x", s).replace("\\|", "x").strip("|")
            current.append(len(s.split("|")))
        elif current:
            out.append(current)
            current = []
    if current:
        out.append(current)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("before")
    ap.add_argument("agy_output")
    ap.add_argument("after")
    ap.add_argument("--allow-number-order", action="store_true")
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
    body = re.sub(r"^```(?:markdown|md)?\n(.*)\n```$", r"\1", body, flags=re.S)
    after = body + "\n"
    Path(a.after).write_text(after, encoding="utf-8")
    notes = raw.split(MARK)[1].strip() if MARK in raw else "（agy の出力に「確かめたい点」がありません）"

    bad = False
    fb, text_b = split_fences(before)
    fa, text_a = split_fences(after)
    mer_b = [x for x in fb if x[0].split()[:1] == ["mermaid"]]
    mer_a = [x for x in fa if x[0].split()[:1] == ["mermaid"]]
    print(f"図: {'同じ' if mer_b == mer_a else '変わった'}（{len(mer_b)} 枚 → {len(mer_a)} 枚）")
    if fb != fa:
        bad = True
        print(f"囲みのコードのブロック: 変わった（{len(fb)} → {len(fa)}）")
        for i, (x, y) in enumerate(zip(fb, fa), 1):
            if x != y:
                print(f"  {i} 個目（{x[0] or '情報なし'}）の中身が違う")
    else:
        print(f"囲みのコードのブロック: 同じ（{len(fb)} 個）")

    cb, ca = inline_codes(text_b), inline_codes(text_a)
    if cb != ca:
        bad = True
        print("バッククォートの部分が変わった:", {"消えた": dict(cb - ca), "増えた": dict(ca - cb)})
    else:
        print("バッククォートの部分: 同じ")

    nb, na = numbers(text_b), numbers(text_a)
    cnb, cna = collections.Counter(nb), collections.Counter(na)
    if cnb != cna:
        bad = True
        print("数字が変わった:", {"消えた": dict(cnb - cna), "増えた": dict(cna - cnb)})
    elif nb != na:
        print("数字の順番が変わった（同じ数字が別の所へ動いた）。下の差分で確かめる")
        bad |= not a.allow_number_order
    else:
        print(f"数字: 同じ（{len(nb)} 個・同じ順番）")

    hb, ha = headings(text_b), headings(text_a)
    if hb != ha:
        bad = True
        print("見出しが変わった:")
        for x, y in zip(hb, ha):
            if x != y:
                print(f"  {x}  →  {y}")
        if len(hb) != len(ha):
            print(f"  数: {len(hb)} → {len(ha)}")
    else:
        print(f"見出し: 同じ（{len(hb)} 個）")

    tb, ta = tables(text_b), tables(text_a)
    if tb != ta:
        bad = True
        print(f"表の形が変わった（表の数 {len(tb)} → {len(ta)}）")
        for i, (x, y) in enumerate(zip(tb, ta), 1):
            if x != y:
                print(f"  {i} 個目の表: 行 {len(x)} → {len(y)}・列 {sorted(set(x))} → {sorted(set(y))}")
    else:
        print(f"表の形: 同じ（{len(tb)} 個）")

    a_lines, b_lines = before.splitlines(), after.splitlines()
    ops = [op for op in difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False).get_opcodes() if op[0] != "equal"]
    print(f"\n書き換わったまとまり: {len(ops)} か所（言い切りの強さ・条件・済んだことと予定が変わっていないかを読む）")
    for _, i1, i2, j1, j2 in ops:
        for x in a_lines[i1:i2]:
            print("- " + x)
        for y in b_lines[j1:j2]:
            print("+ " + y)
        print("~~")
    print("\nagy の「確かめたい点」:\n" + notes)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
