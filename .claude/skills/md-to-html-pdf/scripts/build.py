#!/usr/bin/env python3
"""Markdown（Mermaid の図を含む）から、図を描き込んだ 1 ファイルの HTML と A4 の PDF を作る。

流れ:
  1. pandoc で Markdown を HTML にする（assets/template.html、または --template で渡したもの）
  2. 画像を data URI にして埋め込む（資料からの相対パスの <img> だけ。外の URL の画像と、ほかのファイルや
     外から読み込む書き方（<img> 以外の src・srcset・poster、<link>、CSS の url()・@import・画像関数など）は止める）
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
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from html.parser import HTMLParser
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
# <img> の src は引用符ごとに読む（前の属性の値の中の > で途切れないように）
IMG_SRC = re.compile(r"""(<img\b(?:[^>"']|"[^"]*"|'[^']*')*?\ssrc\s*=\s*)(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", re.I)
# 読み込みを起こす属性。href と xlink:href は、読み込むタグのものだけ（<a> のリンクは読み込まない）
LOAD_ATTRS = {"src", "poster", "background", "data"}
SRCSET_ATTRS = {"srcset", "imagesrcset"}
HREF_LOAD_TAGS = {"link", "image", "use", "base", "feimage"}
UNSAFE_TAGS = {"script", "iframe", "object", "embed"}
URL_ATTRS = {"href", "src", "xlink:href", "action", "formaction", "data", "poster", "background"}
# CSS は細かく読まず、疑わしいものは止める（文字列や注釈の中も含めて、小文字にした 1 本の文字列で見る）
CSS_IMAGE_FUNC = re.compile(r"(?<![\w-])(?:-[a-z]+-)?(?:image-set|image|cross-fade|element)\(")
CSS_SPACE = " \t\n\r\f"  # CSS の決まりの空白（改行しない空白・全角の空白は含めない）
URL_STRIP = "".join(chr(c) for c in range(0x21))  # URL の前後で外す文字（制御文字と空白。改行しない空白は外さない）
HTML_SPACE = " \t\n\r\f"  # HTML の決まりの空白（srcset を分けるとき）
MARK_OPEN, MARK_CLOSE = "<!--diagram-scripts-->", "<!--/diagram-scripts-->"
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
        ".svg": "image/svg+xml", ".webp": "image/webp"}


LOAD_MESSAGE = ("資料に、ほかのファイルや外から読み込む書き方があります（{hit}）。"
                "HTML に埋め込めるのは、資料のそばに置いた画像を ![説明](パス) か <img src> で書いたものだけです。"
                "図のラベルや --template で渡したテンプレートの中も確かめてください。")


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
        src = htmllib.unescape(next(v for v in m.group(2, 3, 4) if v is not None)).strip()
        if src.lower().startswith("data:"):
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
        return f'{m.group(1)}"data:{mime};base64,{data}"'

    return IMG_SRC.sub(repl, doc), count


class TagReader(HTMLParser):
    """HTML の開始タグと属性、<style> の中身を集める（属性の値は文字参照を展開済み。コメントの中は読まない）。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, list[tuple[str, str]]]] = []
        self.styles: list[str] = []
        self._in_style = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        self.tags.append((tag, [(n, v or "") for n, v in attrs]))
        if tag == "style":
            self._in_style = True
            self.styles.append("")

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        self.tags.append((tag, [(n, v or "") for n, v in attrs]))

    def handle_endtag(self, tag: str) -> None:
        if tag == "style":
            self._in_style = False

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self.styles[-1] += data


def read_tags(doc: str) -> TagReader:
    r = TagReader()
    r.feed(doc)
    r.close()
    return r


def unsafe_html(doc: str) -> str | None:
    """<script> などのタグ、on で始まるイベントの属性、javascript: の URL を探す。"""
    for tag, attrs in read_tags(doc).tags:
        if tag in UNSAFE_TAGS:
            return f"<{tag}>"
        if tag == "meta" and any(n == "http-equiv" and v.strip().lower() == "refresh" for n, v in attrs):
            return "<meta http-equiv=refresh>"
        for name, val in attrs:
            if name.startswith("on"):
                return f"<{tag} {name}=…>"
            if name in URL_ATTRS and re.sub(r"[\x00-\x20]", "", val).lower().startswith("javascript:"):
                return f"<{tag} {name}=javascript:…>"
    return None


def srcset_urls(value: str) -> list[str]:
    """srcset の候補の URL を、HTML の決まりどおりに取り出す（data: の中のカンマで分けない）。"""
    urls, i, n = [], 0, len(value)
    while i < n:
        while i < n and (value[i] in HTML_SPACE or value[i] == ","):
            i += 1
        if i >= n:
            break
        j = i
        while j < n and value[j] not in HTML_SPACE:
            j += 1
        url = value[i:j]
        if url.endswith(","):
            urls.append(url.rstrip(","))
            i = j
            continue
        urls.append(url)
        depth = 0
        while j < n:
            if value[j] == "(":
                depth += 1
            elif value[j] == ")":
                depth = max(0, depth - 1)
            elif value[j] == "," and depth == 0:
                j += 1
                break
            j += 1
        i = j
    return urls


def loads_file(url: str) -> bool:
    """読み込みを起こす値か。data: と、同じ文書の中を指す # は読み込まない。外の URL も相対パスも読み込む。"""
    u = re.sub(r"[\t\r\n]", "", url).strip(URL_STRIP).replace("\\", "/")
    return bool(u) and not u.startswith("#") and not u.lower().startswith("data:")


def css_urls(low: str) -> list[str]:
    """url( が出てくるたびに、その中身を 1 つずつ取り出す（前の url( の中身に次の url( が含まれても数え落とさない）。"""
    out, start = [], 0
    while True:
        i = low.find("url(", start)
        if i < 0:
            return out
        j = i + 4
        while j < len(low) and low[j] in CSS_SPACE:
            j += 1
        if j < len(low) and low[j] in "\"'":
            k = low.find(low[j], j + 1)
            out.append(low[j + 1:k if k >= 0 else len(low)])
        else:
            k = j
            while k < len(low) and low[k] != ")" and low[k] not in CSS_SPACE:
                k += 1
            out.append(low[j:k])
        start = i + 4


def _css_load(low: str) -> str | None:
    if "\\" in low:
        return "CSS のエスケープ（\\）"
    if "@import" in low:
        return "@import"
    m = CSS_IMAGE_FUNC.search(low)
    if m:
        return f"CSS の画像関数 {m.group(0)}…）"
    for u in css_urls(low):
        if loads_file(u):
            return f"url({u[:60]})"
    return None


def css_load(css: str) -> str | None:
    """CSS の読み込みを、疑わしいものは止める側で確かめる。エスケープ（\\）・@import・画像関数（image-set など）は
    それだけで止め、url() は data: と # 以外を止める。小文字にした 1 本の文字列だけを見て、注釈や文字列の中も含める。
    SVG の中の <style> はブラウザが文字参照を展開するので、展開した形でも確かめる。"""
    for text in (css, htmllib.unescape(css)):
        hit = _css_load(text.lower())
        if hit:
            return hit
    return None


def file_load(doc: str) -> str | None:
    """ほかのファイルや外の URL を読み込む書き方（<img> 以外の src・srcset・poster、CSS の url() など）を探す。
    <img src> は埋め込んだ後に呼ぶので、残っているものはすべて止める対象になる。"""
    reader = read_tags(doc)
    for tag, attrs in reader.tags:
        for name, val in attrs:
            if name == "style":
                hit = css_load(val)
                if hit:
                    return f"<{tag} style=… {hit}>"
            elif name in SRCSET_ATTRS:
                for u in srcset_urls(val):
                    if loads_file(u):
                        return f"<{tag} {name}={u[:60]}>"
            elif tag == "link" and name == "href" and val.strip(URL_STRIP):
                return f"<link href={val[:60]}>"  # <link> は data: の CSS でも、さらに別のものを読み込めるので止める
            elif name in LOAD_ATTRS or (name in ("href", "xlink:href") and tag in HREF_LOAD_TAGS):
                if loads_file(val):
                    return f"<{tag} {name}={val[:60]}>"
    for css in reader.styles:
        hit = css_load(css)
        if hit:
            return f"<style> {hit}"
    return None


def raw_diagram(html: str) -> bool:
    """生の HTML に、class に mermaid を含むタグ（<pre>・<div> など。大文字も）があるか。"""
    return any(n == "class" and any(c.lower() == "mermaid" for c in v.split())
               for _, attrs in read_tags(html).tags for n, v in attrs)


def diagram_blocks(src: Path, pandoc: str) -> tuple[int, list[str], int]:
    """pandoc（gfm）で読んだ図の数・大文字を含む言語名・生の HTML の <pre class="mermaid"> の数を返す
    （check_diagrams.py と同じ見つけ方）。"""
    out = run([pandoc, str(src), "-f", "gfm", "-t", "json"], PANDOC_TIMEOUT)
    count, misnamed, raw = 0, [], 0

    def walk(x: object) -> None:
        nonlocal count, raw
        if isinstance(x, dict):
            if x.get("t") == "CodeBlock":
                classes = x["c"][0][1]
                lang = classes[0] if classes else ""
                if lang == "mermaid":
                    count += 1
                elif lang.lower() == "mermaid":
                    misnamed.append(lang)
            elif x.get("t") in ("RawBlock", "RawInline") and x["c"][0] in ("html", "html5") \
                    and raw_diagram(x["c"][1]):
                raw += 1
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(json.loads(out))
    return count, misnamed, raw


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
        if MARK_OPEN not in doc:
            raise BuildError("テンプレートに <!--diagram-scripts--> の印がありません。", 2)
        if doc.count(MARK_OPEN) != 1 or doc.count(MARK_CLOSE) != 1:
            raise BuildError("資料に <!--diagram-scripts--> か <!--/diagram-scripts--> の印があります。"
                             "これは図を描く仕組みの印なので、資料には書かないでください。")
        body = SCRIPTS_BLOCK.sub("", doc)
        bad = UNSAFE.search(body)
        hit = bad.group(0)[:40] if bad else unsafe_html(body)
        if hit:
            raise BuildError(f"資料に使えない HTML があります（{hit}…）。"
                             "<script>・<iframe>・イベントの属性・javascript: は書かないでください。")
        n_expected, misnamed, raw_diagrams = diagram_blocks(src, pandoc)
        if misnamed:
            raise BuildError(f"図の言語名に大文字があります（{misnamed[0]} が {len(misnamed)} 個）。"
                             "図にするには小文字の mermaid にしてください。")
        if raw_diagrams:
            raise BuildError(f"生の HTML で書いた図（class に mermaid を含むタグ）が {raw_diagrams} 個あります。"
                             "図は ```mermaid の囲みで書いてください。")
        # pandoc は ```mermaid を <pre class="mermaid"><code>…</code></pre> にする。Mermaid は <pre class="mermaid"> の中身を読む
        doc = re.sub(r'<pre class="mermaid"><code>(.*?)</code></pre>', r'<pre class="mermaid">\1</pre>', doc, flags=re.S)
        n_diagrams = re.sub(r"<!--.*?-->", "", doc, flags=re.S).count('<pre class="mermaid">')  # コメントの中は数えない
        if n_diagrams != n_expected:
            raise BuildError(f"図の数が合いません（囲み {n_expected} 枚・HTML {n_diagrams} 枚）。"
                             "check_diagrams.py --list で図の場所を確かめてください。")
        doc, n_images = embed_images(doc, src.parent)
        hit = file_load(SCRIPTS_BLOCK.sub("", doc))
        if hit:
            raise BuildError(LOAD_MESSAGE.format(hit=hit))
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
        hit = file_load(html)  # 図を描いた後（図のラベルの画像など）も確かめる
        if hit:
            raise BuildError(LOAD_MESSAGE.format(hit=hit))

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
