#!/usr/bin/env python3
"""Markdown（Mermaid の図を含む）から、図を描き込んだ 1 ファイルの HTML と A4 の PDF を作る。

流れ:
  1. pandoc で Markdown を HTML にする（assets/template.html、または --template で渡したもの）
  2. 画像を data URI にして埋め込む（資料からの相対パスのものだけ。外の URL の画像は止める）
  3. ヘッドレスの Chrome で開き、Mermaid に図を SVG として描かせ、描き終わった DOM を取り出す
  4. 図を描くためのスクリプトと HTML のコメントを取り除き、外から何も読み込まない HTML にする
  5. その HTML を Chrome で A4 の PDF に印刷する

使い方:
  python3 -I build.py INPUT.md --title "資料の名前" [--subtitle "対象・日付など"]
                     [--out-dir DIR] [--name BASENAME] [--no-pdf] [--no-toc]
                     [--toc-depth N] [--template PATH] [--mermaid-version X.Y.Z]
                     [--chrome PATH] [--keep-temp]

終了コード: 0 = できた、1 = 作れなかった（図が描けない・資料に使えないものがある）、2 = 入力・環境の誤り
必要なもの: python3、pandoc、Google Chrome（または Chromium）。macOS で確かめた。
図があるときは、ビルドの間だけ Chrome が cdn.jsdelivr.net から Mermaid（版を固定）を読み込む。
入力の Markdown は、自分たちで書いた信頼できるものだけを使う（<script> などは止めるが、すべては防げない）。
"""
from __future__ import annotations

import argparse
import base64
import html as htmllib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = HERE.parent / "assets" / "template.html"
DEFAULT_MERMAID = "11.4.1"
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]
CHROME_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]
CHROME_TIMEOUT = 180
DUMP_ATTEMPTS = 3
PANDOC_TIMEOUT = 120
SCRIPTS_BLOCK = re.compile(r"<!--diagram-scripts-->.*?<!--/diagram-scripts-->\s*", re.S)
UNSAFE = re.compile(r"<(script|iframe|object|embed)\b|\s(href|src)\s*=\s*[\"']?\s*javascript:|<[^>]+\son[a-z]+\s*=", re.I)
IMG_SRC = re.compile(r'(<img\b[^>]*?\ssrc=")([^"]*)(")', re.I)
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
        ".svg": "image/svg+xml", ".webp": "image/webp"}


class BuildError(Exception):
    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def find_chrome(explicit: str | None) -> str:
    if explicit:
        if os.path.exists(explicit):
            return explicit
        raise BuildError(f"--chrome で渡した場所に Chrome がありません: {explicit}", 2)
    env = os.environ.get("CHROME_PATH")
    for c in [env, *CHROME_CANDIDATES, *(shutil.which(n) for n in CHROME_NAMES)]:
        if c and os.path.exists(c):
            return c
    raise BuildError("Chrome が見つかりません。--chrome か環境変数 CHROME_PATH で場所を指定してください。", 2)


def find_pandoc() -> str:
    p = shutil.which("pandoc") or next((c for c in ("/opt/homebrew/bin/pandoc", "/usr/local/bin/pandoc")
                                         if os.path.exists(c)), None)
    if not p:
        raise BuildError("pandoc が見つかりません。macOS なら `brew install pandoc` で入れられます。", 2)
    return p


def run(cmd: list[str], timeout: int) -> str:
    try:
        return subprocess.run(cmd, check=True, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout).stdout
    except subprocess.TimeoutExpired:
        raise BuildError(f"{timeout} 秒たっても終わらなかったので止めました: {Path(cmd[0]).name}", 2)
    except subprocess.CalledProcessError as e:
        raise BuildError(f"{Path(cmd[0]).name} が失敗しました:\n{(e.stderr or '').strip()[:2000]}", 2)
    except OSError as e:
        raise BuildError(f"{Path(cmd[0]).name} を起動できませんでした: {e}", 2)


def run_chrome(chrome: str, profile: Path, *args: str) -> str:
    return run([chrome, "--headless=new", "--disable-gpu", "--no-first-run",
                "--no-default-browser-check", f"--user-data-dir={profile}", *args], CHROME_TIMEOUT)


def embed_images(doc: str, base: Path) -> tuple[str, int]:
    count = 0

    def repl(m: re.Match) -> str:
        nonlocal count
        src = htmllib.unescape(m.group(2))
        if src.startswith("data:"):
            return m.group(0)
        if re.match(r"^([a-z][a-z0-9+.-]*:|//)", src, re.I):
            raise BuildError(f"外の画像は使えません: {src}\n画像は資料のそばに置き、相対パスで書いてください。")
        path = (base / urllib.parse.unquote(src.split("#")[0].split("?")[0])).resolve()
        if not path.is_file():
            raise BuildError(f"画像が見つかりません: {src}（{path}）")
        mime = MIME.get(path.suffix.lower())
        if not mime:
            raise BuildError(f"この形式の画像は埋め込めません: {src}（使えるのは {', '.join(sorted(MIME))}）")
        count += 1
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"{m.group(1)}data:{mime};base64,{data}{m.group(3)}"

    return IMG_SRC.sub(repl, doc), count


def build(a: argparse.Namespace) -> None:
    src = Path(a.input).resolve()
    if not src.is_file():
        raise BuildError(f"入力が見つかりません: {src}", 2)
    if not re.fullmatch(r"\d+\.\d+\.\d+", a.mermaid_version):
        raise BuildError("--mermaid-version は 11.4.1 のような版の番号で指定してください。", 2)
    template = Path(a.template).resolve() if a.template else DEFAULT_TEMPLATE
    if not template.is_file():
        raise BuildError(f"テンプレートが見つかりません: {template}", 2)
    out_dir = Path(a.out_dir).resolve() if a.out_dir else src.parent
    name = a.name or src.stem
    pandoc = find_pandoc()
    chrome = find_chrome(a.chrome)

    tmp = Path(tempfile.mkdtemp(prefix="md-to-html-pdf-"))
    try:
        raw = tmp / "raw.html"
        cmd = [pandoc, str(src), "-f", "gfm", "-t", "html5", "-s", "--template", str(template),
               "-M", f"title={a.title}", "-V", f"mermaid_version={a.mermaid_version}", "-o", str(raw)]
        if a.subtitle:
            cmd += ["-M", f"subtitle={a.subtitle}"]
        if not a.no_toc:
            cmd += ["--toc", f"--toc-depth={a.toc_depth}"]
        run(cmd, PANDOC_TIMEOUT)

        doc = raw.read_text(encoding="utf-8")
        if "<!--diagram-scripts-->" not in doc:
            raise BuildError("テンプレートに <!--diagram-scripts--> の印がありません。", 2)
        body = SCRIPTS_BLOCK.sub("", doc)
        bad = UNSAFE.search(body)
        if bad:
            raise BuildError(f"資料に使えない HTML があります（{bad.group(0)[:40]}…）。"
                             "<script>・<iframe>・イベントの属性・javascript: は書かないでください。")
        # pandoc は ```mermaid を <pre class="mermaid"><code>…</code></pre> にする。Mermaid は <pre class="mermaid"> の中身を読む
        doc = re.sub(r'<pre class="mermaid"><code>(.*?)</code></pre>', r'<pre class="mermaid">\1</pre>', doc, flags=re.S)
        n_diagrams = doc.count('<pre class="mermaid">')
        doc, n_images = embed_images(doc, src.parent)
        raw.write_text(doc, encoding="utf-8")

        profile = tmp / "profile"
        if n_diagrams:
            # Chrome の --dump-dom は、まれに出力が途中（64KB）で切れる。最後まであるかを確かめ、切れていれば取り直す
            for attempt in range(1, DUMP_ATTEMPTS + 1):
                dom = run_chrome(chrome, profile, "--virtual-time-budget=20000", "--dump-dom", raw.as_uri())
                m = re.search(r'<body[^>]*\sdata-mermaid="([^"]*)"', dom)
                if not m or m.group(1) != "done":
                    state = htmllib.unescape(m.group(1)) if m else "応答なし（ネットにつながらない・Chrome の失敗など）"
                    raise BuildError(f"図を描けませんでした: {state}\n先に check_diagrams.py で文法を確かめてください。")
                if dom.rstrip().endswith("</html>"):
                    break
                if attempt == DUMP_ATTEMPTS:
                    raise BuildError(f"Chrome の出力が途中で切れました（{DUMP_ATTEMPTS} 回試しました）。もう一度流してください。")
            html = "<!doctype html>\n" + dom
        else:
            html = doc
        html = SCRIPTS_BLOCK.sub("", html).replace(' data-mermaid="done"', "")
        html = re.sub(r"<!--.*?-->\s*", "", html, flags=re.S)

        out_dir.mkdir(parents=True, exist_ok=True)
        out_html = out_dir / f"{name}.html"
        out_html.write_text(html, encoding="utf-8")
        print(f"html: {out_html}（{out_html.stat().st_size:,} バイト・図 {n_diagrams} 枚・画像 {n_images} 枚）")

        if not a.no_pdf:
            out_pdf = out_dir / f"{name}.pdf"
            run_chrome(chrome, profile, "--no-pdf-header-footer", f"--print-to-pdf={out_pdf}", out_html.as_uri())
            if not out_pdf.is_file():
                raise BuildError("PDF ができませんでした。")
            data = out_pdf.read_bytes()
            pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
            print(f"pdf: {out_pdf}（{len(data):,} バイト・{pages} ページ）")
    finally:
        if a.keep_temp:
            print(f"途中のファイル: {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="変換する Markdown")
    ap.add_argument("--title", required=True, help="資料の名前（ページの一番上の見出しになる）")
    ap.add_argument("--subtitle", default="", help="見出しの下の 1 行（対象・日付など）")
    ap.add_argument("--out-dir", help="出力先（既定は入力と同じフォルダ）")
    ap.add_argument("--name", help="出力のファイル名（拡張子なし。既定は入力の名前）")
    ap.add_argument("--no-pdf", action="store_true", help="HTML だけ作る")
    ap.add_argument("--no-toc", action="store_true", help="目次を付けない")
    ap.add_argument("--toc-depth", type=int, default=3, help="目次に入れる見出しの深さ（既定 3）")
    ap.add_argument("--template", help="見た目のテンプレート（既定は assets/template.html）")
    ap.add_argument("--mermaid-version", default=DEFAULT_MERMAID, help=f"Mermaid の版（既定 {DEFAULT_MERMAID}）")
    ap.add_argument("--chrome", help="Chrome の実行ファイルの場所")
    ap.add_argument("--keep-temp", action="store_true", help="途中のファイルを残す（調べるとき用）")
    a = ap.parse_args()
    try:
        build(a)
    except BuildError as e:
        print(str(e), file=sys.stderr)
        return e.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
