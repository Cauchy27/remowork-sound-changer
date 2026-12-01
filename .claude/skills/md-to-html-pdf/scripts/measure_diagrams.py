#!/usr/bin/env python3
"""build.py で作った HTML の図の大きさを測り、PDF で字が小さくなる図を知らせる。

使い方:
  python3 -I measure_diagrams.py OUTPUT.html [--chrome PATH]

PDF では、図を本文の幅（およそ 700px）と高さ 756px（200mm）の両方に収まるよう縮める。
その縮みの割合が 0.6 より小さい図は、字が小さくて読みにくいので知らせる。
  - 幅で縮む … 横に広すぎる。TB にする・ラベルを短くする・箱をまとめる
  - 高さで縮む … 縦に長すぎる。図を 2 つに分ける・箱をまとめる
assets/template.html の余白（@page）や図の高さの上限（.mermaid svg の max-height）を変えたら、
下の CONTENT_WIDTH・MAX_HEIGHT も合わせて直す。

終了コード: 0 = 気になる図なし、1 = 気になる図がある、2 = 測れなかった（入力・環境の誤り）
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]
CHROME_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]
CONTENT_WIDTH = 700
MAX_HEIGHT = 756
MIN_SCALE = 0.6

JS = (
    "<script>window.addEventListener('load',()=>{const r=[...document.querySelectorAll('.mermaid svg')]"
    ".map(s=>{const v=s.viewBox.baseVal;return Math.round(v.width)+'x'+Math.round(v.height)});"
    "document.body.setAttribute('data-m',r.join(','))})</script></body>"
)


def find_chrome(explicit: str | None) -> str | None:
    if explicit:
        return explicit if os.path.exists(explicit) else None
    for c in [os.environ.get("CHROME_PATH"), *CHROME_CANDIDATES, *(shutil.which(n) for n in CHROME_NAMES)]:
        if c and os.path.exists(c):
            return c
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("html")
    ap.add_argument("--chrome")
    a = ap.parse_args()
    src = Path(a.html)
    if not src.is_file():
        print(f"入力が見つかりません: {src}", file=sys.stderr)
        return 2
    chrome = find_chrome(a.chrome)
    if not chrome:
        print("Chrome が見つかりません。--chrome か環境変数 CHROME_PATH で場所を指定してください。", file=sys.stderr)
        return 2
    doc = src.read_text(encoding="utf-8")
    if "</body>" not in doc:
        print("HTML が途中で切れています（</body> がありません）。build.py で作り直してください。", file=sys.stderr)
        return 2
    tmp = Path(tempfile.mkdtemp(prefix="md-measure-"))
    try:
        p = tmp / "m.html"
        p.write_text(doc.replace("</body>", JS, 1), encoding="utf-8")
        dom = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-first-run",
                              f"--user-data-dir={tmp / 'profile'}", "--virtual-time-budget=5000",
                              "--dump-dom", p.as_uri()], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=180).stdout
    except (subprocess.TimeoutExpired, OSError) as e:
        print(f"Chrome で測れませんでした: {e}", file=sys.stderr)
        return 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    m = re.search(r'data-m="([^"]*)"', dom)
    if not m:
        print("測れませんでした。", file=sys.stderr)
        return 2
    if not m.group(1):
        print("図はありません。")
        return 0
    flagged = 0
    print("| 図 | もとの大きさ | PDF での縮みの割合 | PDF での大きさ | 気になる点 |")
    print("|---|---|---|---|---|")
    for i, wh in enumerate(m.group(1).split(","), 1):
        w, h = (int(x) for x in wh.split("x"))
        by_width = CONTENT_WIDTH / w if w else 1.0
        by_height = MAX_HEIGHT / h if h else 1.0
        scale = min(1.0, by_width, by_height)
        note = "なし"
        if scale < MIN_SCALE:
            flagged += 1
            note = ("横に広すぎて字が小さい。TB にする・ラベルを短くする・箱をまとめる" if by_width <= by_height
                    else "縦に長すぎて字が小さい。図を 2 つに分ける・箱をまとめる")
        print(f"| {i} | {w}x{h} | {scale:.2f} | {round(w * scale)}x{round(h * scale)}px | {note} |")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main())
