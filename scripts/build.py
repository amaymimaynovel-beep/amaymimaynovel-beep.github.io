"""
data/source.csv（Google フォームの回答を CSV で書き出したもの）から
data/cards.json（棚が読み込むデータ）を作るスクリプト。

  python scripts/build.py

やっていること
  1. CSV の各行から、題名・作者名・本文・URL・同意を読む（同意していない行は使わない）
  2. 本文を約70字で切って「三行半」にする
  3. 本文ぜんぶを単語に分け、タグにする語を選ぶ
       - ほかの作品とつながる語（2作品以上に出てくる語）を最大3つ
       - その作品らしい語（ほかの作品にあまり出てこない語）を最大3つ
  4. cards.json に書き出す
"""
import csv
import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

from sudachipy import Dictionary, SplitMode

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "source.csv"
OUT = ROOT / "data" / "cards.json"

CUT = 70            # 三行半の字数
SHARED_MAX = 3      # つながる語の数
OWN_MAX = 3         # その作品らしい語の数

# タグにしない語（ありふれた語）。気になる語があれば足してください。
STOP = set("""
こと もの ため よう とき ところ はず わけ まま うち ほう 方 人 人間 自分 中 前 後 上 下 横 間 外
今 今日 日 年 時 時間 毎日 一つ ひとつ 何 誰 気 感じ 様子 言葉 声 顔 手 目 頭 体 隣 先 次 最初 最後
全部 全て すべて 本当 普通 結局 以上 以下 程度 場合 部分 一緒 他 ほか みんな 皆 色 形 音
一度 二度 いつも 途中 少し 多く 最近 昔 今度 以前 以来 そば 辺り あたり 向こう 周り
""".split())

KEEP_POS = {"一般", "サ変可能", "形状詞可能", "副詞可能"}


def find_col(header, *keys):
    for i, h in enumerate(header):
        if any(k in h for k in keys):
            return i
    return None


def read_rows():
    if not SRC.exists():
        sys.exit(f"{SRC} がありません。スプレッドシートを CSV で書き出して置いてください。")
    with SRC.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        sys.exit("CSV が空です。")
    head, body = rows[0], rows[1:]
    col = {
        "time": find_col(head, "タイムスタンプ", "Timestamp"),
        "title": find_col(head, "タイトル", "題名"),
        "author": find_col(head, "作者"),
        "text": find_col(head, "本文"),
        "url": find_col(head, "URL", "url", "場所", "リンク", "link"),
        "agree": find_col(head, "同意"),
        "ep": find_col(head, "話数", "何話"),
    }
    for k in ("title", "text", "url"):
        if col[k] is None:
            sys.exit(f"CSV の見出しに「{k}」にあたる列が見つかりません: {head}")
    get = lambda r, k: (r[col[k]].strip() if col[k] is not None and col[k] < len(r) else "")
    out = []
    for r in body:
        agree = get(r, "agree")
        if col["agree"] is not None and not (agree.startswith("はい") or "同意する" in agree or agree == "同意します"):
            continue
        if not get(r, "text") or not get(r, "title"):
            continue
        out.append({k: get(r, k) for k in col})
    return out


def clean(text):
    text = text.replace("\r", "")
    text = re.sub(r"[ \t　]+", "", text)   # 空白・字下げ
    text = re.sub(r"\n+", "", text)            # 改行
    return text


def cut(text):
    return text[:CUT]


def nouns(tok, text):
    words = []
    for m in tok.tokenize(text, SplitMode.C):
        pos = m.part_of_speech()
        if pos[0] != "名詞" or pos[1] != "普通名詞" or pos[2] not in KEEP_POS:
            continue
        w = m.surface()
        if w in STOP or len(w) > 8:
            continue
        if re.fullmatch(r"[ぁ-ゟ]{1,2}", w) or re.fullmatch(r"[0-9０-９]+", w):
            continue
        words.append(w)
    return words


def main():
    rows = read_rows()
    d = Dictionary()
    tok = d.tokenizer() if hasattr(d, "tokenizer") else d.create()
    cards, bags = [], []
    seen = set()
    for r in rows:
        full = clean(r["text"])
        key = (r["url"] or r["title"]) + "|" + r["title"]
        cid = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]
        if cid in seen:            # 同じ作品が二度送られたら、あとのほうを使う
            idx = next(i for i, c in enumerate(cards) if c["id"] == cid)
            cards.pop(idx); bags.pop(idx)
        seen.add(cid)
        cards.append({
            "id": cid,
            "title": r["title"],
            "author": r["author"],
            "url": r["url"],
            "ep": r.get("ep", ""),
            "text": cut(full),
        })
        bags.append((Counter(nouns(tok, full)), full[:CUT]))

    n = len(cards)
    df = Counter()
    for bag, _ in bags:
        df.update(bag.keys())
    shared_limit = max(2, math.ceil(n * 0.4))   # 4割を超える作品に出る語は「ありふれた語」とみなす

    for card, (bag, shown) in zip(cards, bags):
        def score(w):
            s = bag[w] * (math.log((n + 1) / (df[w] + 1)) + 1)
            return s * (1.5 if w in shown else 1.0)   # 三行半の中に見える語を少し優先
        shared = sorted([w for w in bag if 2 <= df[w] <= shared_limit], key=lambda w: (-bag[w], -(w in shown)))
        own = sorted([w for w in bag if df[w] == 1], key=score, reverse=True)
        tags = shared[:SHARED_MAX] + own[:OWN_MAX]
        if len(tags) < SHARED_MAX + OWN_MAX:   # 足りなければ残りから補う
            rest = sorted([w for w in bag if w not in tags and df[w] <= shared_limit], key=score, reverse=True)
            tags += rest[: SHARED_MAX + OWN_MAX - len(tags)]
        card["tags"] = tags

    data = {
        "note": "このファイルは scripts/build.py が data/source.csv から自動で作ります。直接書き換えないでください。",
        "related": {},
        "cards": cards,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    linked = sum(1 for c in cards if any(df[t] >= 2 for t in c["tags"]))
    print(f"{n} 枚のカードを書き出しました（ほかとつながる語を持つカード: {linked} 枚）")


if __name__ == "__main__":
    main()
