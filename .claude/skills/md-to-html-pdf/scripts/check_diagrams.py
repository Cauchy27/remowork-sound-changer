#!/usr/bin/env python3
"""Markdown の中の Mermaid の図を 1 枚ずつ文法チェックし、文法の誤りがある図の場所を出す。

見るのは文法だけ。文法は通っても描くときに失敗する図は、build.py が止めて知らせる。
図は build.py と同じく pandoc（-f gfm）で読んで見つける（引用・箇条書きの中の図も含む）。
言語名が小文字の mermaid の囲みだけが図になる。Mermaid のように大文字を含むものと、生の HTML で書いた
図（<pre class="mermaid"> や <div class="mermaid"> など、class に mermaid を含むタグ）は図として扱わないので、誤りとして知らせる（Chrome を使う前に 1 で止まる）。

使い方:
  python3 -I check_diagrams.py INPUT.md [--list] [--mermaid-version X.Y.Z] [--chrome PATH]
  --list を付けると、文法は見ずに、見つけた図の場所だけを出す（Chrome とネットを使わない）。

終了コード: 0 = 文法の誤りなし、1 = 誤りのある図・言語名の誤り・生の HTML で書いた図がある、2 = 調べられなかった（入力・環境の誤り）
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
from html.parser import HTMLParser
from pathlib import Path

DEFAULT_MERMAID = "11.4.1"
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]
CHROME_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]
PANDOC_TIMEOUT = 120


class _ClassReader(HTMLParser):
    """生の HTML の中に、class に mermaid を含むタグがあるかを見る（コメントの中は読まない・文字参照は展開する）。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if any(n == "class" and any(c.lower() == "mermaid" for c in (v or "").split()) for n, v in attrs):
            self.found = True

    handle_startendtag = handle_starttag


def raw_diagram(html_text: str) -> bool:
    r = _ClassReader()
    r.feed(html_text)
    r.close()
    return r.found


def find_pandoc() -> str | None:
    return shutil.which("pandoc") or next((c for c in ("/opt/homebrew/bin/pandoc", "/usr/local/bin/pandoc")
                                            if os.path.exists(c)), None)


def code_blocks(src: Path, pandoc: str) -> tuple[list[tuple[int, str, str]], int]:
    """pandoc（build.py と同じ gfm）で読んだ囲みのコードのブロックを (開始の行, 言語名, 中身) で返す。
    あわせて、生の HTML で書いた <pre class="mermaid"> の数を返す。"""
    out = subprocess.run([pandoc, "-f", "gfm+sourcepos", "-t", "json", str(src)], capture_output=True,
                         text=True, encoding="utf-8", errors="replace", timeout=PANDOC_TIMEOUT, check=True).stdout
    found: list[tuple[int, str, str]] = []
    raw = 0

    def walk(x: object) -> None:
        nonlocal raw
        if isinstance(x, dict):
            if x.get("t") in ("RawBlock", "RawInline") and x["c"][0] in ("html", "html5") \
                    and raw_diagram(x["c"][1]):
                raw += 1
            if x.get("t") == "CodeBlock":
                (_, classes, attrs), text = x["c"]
                pos = [v for k, v in attrs if k == "data-pos"]
                line = int(pos[-1].rsplit("@", 1)[-1].split(":", 1)[0]) if pos else 0
                found.append((line, classes[0] if classes else "", text))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(json.loads(out))
    return found, raw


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
    ap.add_argument("--list", action="store_true", help="見つけた図の場所だけを出す（文法は見ない）")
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
    pandoc = find_pandoc()
    if not pandoc:
        print("pandoc が見つかりません。macOS なら `brew install pandoc` で入れられます。", file=sys.stderr)
        return 2
    try:
        blocks, raw = code_blocks(src, pandoc)
    except (subprocess.SubprocessError, OSError, ValueError) as e:
        print(f"pandoc で読めませんでした: {e}", file=sys.stderr)
        return 2
    found = [(line, text) for line, lang, text in blocks if lang == "mermaid"]
    misnamed = [line for line, lang, _ in blocks if lang.lower() == "mermaid" and lang != "mermaid"]
    for line in misnamed:
        print(f"- {src} の {line} 行目からの囲み: 言語名に大文字があるので図になりません。小文字の mermaid にしてください。")
    if raw:
        print(f"- {src} に生の HTML で書いた図（class に mermaid を含むタグ）が {raw} 個あります。図は ```mermaid の囲みで書いてください。")
    wrong = bool(misnamed or raw)
    if a.list:
        print(f"図 {len(found)} 枚" + ("" if not found else "（" + "・".join(f"{line} 行目" for line, _ in found) + "）"))
        return 1 if wrong else 0
    if wrong:
        print("図の書き方の誤りを直してから、もう一度流してください（文法はまだ見ていません）。")
        return 1
    if not found:
        print("図はありません。")
        return 0
    chrome = find_chrome(a.chrome)
    if not chrome:
        print("Chrome が見つかりません。--chrome か環境変数 CHROME_PATH で場所を指定してください。", file=sys.stderr)
        return 2

    payload = json.dumps([t for _, t in found]).replace("<", "\\u003c")
    page = (
        "<!doctype html><meta charset=utf-8><body>"
        f'<script src="https://cdn.jsdelivr.net/npm/mermaid@{a.mermaid_version}/dist/mermaid.min.js"></script>'
        "<script>const B=" + payload + ";(async()=>{mermaid.initialize({startOnLoad:false});"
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
