#!/usr/bin/env python3
"""Markdown の中の Mermaid の図を 1 枚ずつ文法チェックし、文法の誤りがある図の場所を出す。

見るのは文法だけ。文法は通っても描くときに失敗する図は、build.py が止めて知らせる。
図の見つけ方は pandoc（-f gfm）に合わせている（``` と ~~~ の囲み、情報の文字列の最初の語が mermaid）。

使い方:
  python3 -I check_diagrams.py INPUT.md [--mermaid-version X.Y.Z] [--chrome PATH]

終了コード: 0 = 文法の誤りなし、1 = 誤りのある図がある、2 = 調べられなかった（入力・環境の誤り）
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_MERMAID = "11.4.1"
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]
CHROME_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]
FENCE_OPEN = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")


def fenced_blocks(md: str) -> list[tuple[int, str, str]]:
    """囲みのコードのブロックを (開始の行, 情報の文字列, 中身) で返す。"""
    lines = md.split("\n")
    out: list[tuple[int, str, str]] = []
    i = 0
    while i < len(lines):
        m = FENCE_OPEN.match(lines[i])
        if m and not (m.group(2)[0] == "`" and "`" in m.group(3)):
            fence, info, start, body = m.group(2), m.group(3).strip(), i, []
            close = re.compile(r"^ {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$")
            i += 1
            while i < len(lines) and not close.match(lines[i]):
                body.append(lines[i])
                i += 1
            out.append((start + 1, info, "\n".join(body)))
        i += 1
    return out


def is_mermaid(info: str) -> bool:
    return bool(info) and info.split()[0].lower() == "mermaid"


def find_chrome(explicit: str | None) -> str | None:
    if explicit:
        return explicit if os.path.exists(explicit) else None
    for c in [os.environ.get("CHROME_PATH"), *CHROME_CANDIDATES, *(shutil.which(n) for n in CHROME_NAMES)]:
        if c and os.path.exists(c):
            return c
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("--mermaid-version", default=DEFAULT_MERMAID)
    ap.add_argument("--chrome")
    a = ap.parse_args()
    if not re.fullmatch(r"\d+\.\d+\.\d+", a.mermaid_version):
        print("--mermaid-version は 11.4.1 のような版の番号で指定してください。", file=sys.stderr)
        return 2
    src = Path(a.input)
    if not src.is_file():
        print(f"入力が見つかりません: {src}", file=sys.stderr)
        return 2
    found = [(line, text) for line, info, text in fenced_blocks(src.read_text(encoding="utf-8")) if is_mermaid(info)]
    if not found:
        print("図はありません。")
        return 0
    chrome = find_chrome(a.chrome)
    if not chrome:
        print("Chrome が見つかりません。--chrome か環境変数 CHROME_PATH で場所を指定してください。", file=sys.stderr)
        return 2

    blocks = json.dumps([t for _, t in found]).replace("<", "\\u003c")
    page = (
        "<!doctype html><meta charset=utf-8><body>"
        f'<script src="https://cdn.jsdelivr.net/npm/mermaid@{a.mermaid_version}/dist/mermaid.min.js"></script>'
        "<script>const B=" + blocks + ";(async()=>{mermaid.initialize({startOnLoad:false});"
        "const out=[];for(let i=0;i<B.length;i++){try{await mermaid.parse(B[i])}catch(e){"
        "out.push(i+'\\t'+String((e&&(e.message||e.str))||e).slice(0,600))}}"
        "document.body.setAttribute('data-r',out.length?JSON.stringify(out):'all-ok')})()</script></body>"
    )
    tmp = Path(tempfile.mkdtemp(prefix="md-check-diagrams-"))
    try:
        p = tmp / "check.html"
        p.write_text(page, encoding="utf-8")
        dom = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-first-run",
                              f"--user-data-dir={tmp / 'profile'}", "--virtual-time-budget=15000",
                              "--dump-dom", p.as_uri()], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=180).stdout
    except (subprocess.TimeoutExpired, OSError) as e:
        print(f"Chrome で調べられませんでした: {e}", file=sys.stderr)
        return 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    m = re.search(r'data-r="([^"]*)"', dom)
    if not m:
        print("調べられませんでした（ネットにつながらない・Chrome の失敗など）。", file=sys.stderr)
        return 2
    r = html.unescape(m.group(1))
    if r == "all-ok":
        print(f"図 {len(found)} 枚とも文法の誤りはありません（描くときの失敗は build.py で分かります）。")
        return 0
    errors = json.loads(r)
    print(f"図 {len(found)} 枚のうち {len(errors)} 枚に文法の誤りがあります。")
    for e in errors:
        idx, msg = e.split("\t", 1)
        i = int(idx)
        print(f"- {i + 1} 枚目（{src} の {found[i][0]} 行目からの図）")
        print("  " + msg.replace("\n", "\n  "))
    return 1


if __name__ == "__main__":
    sys.exit(main())
