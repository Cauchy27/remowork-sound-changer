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

# Md To Html Pdf

Codex / Cursor / Antigravity (Gemini) 共通の参照ラッパー。

**詳細な手順と運用ルールは、Claude 側の正本である `.claude/skills/md-to-html-pdf/SKILL.md` に記載されています。**
エージェントは、必ずファイル読み込みツール（`view_file` など）を使って上記正本を読み込んでから作業を開始してください。

Claude 固有のツール名（サブエージェント起動など）は、ツールごとに読み替えが必要です。
Cursor は独立サブエージェントを起動できないため、参照先エージェント定義の判断軸・手順を同一セッションで手動適用してください。Codex / Antigravity は利用可能な実行手段（コマンド実行・サブタスク等）があればそれを使い、なければ同様に手動適用してください。
