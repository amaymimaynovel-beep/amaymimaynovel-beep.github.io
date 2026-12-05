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
     似た意味の語（町と街、駅とステーション など）は同じ仲間として数える。
     仲間の決め方は2つ:
       - Sudachi の同義語辞書（synonyms.txt。Actions が自動で取ってくる）
       - data/yose.txt（自分で決める仲間。1行に、同じ仲間にしたい語を空白区切りで書く）
     タグの表示は、作品の中で実際に使われている語のまま。
  4. 近い語（雨と雪、春と冬、灯と蝋燭 など）を日本語WordNetで調べる。
     棚では、同じ語・同じ仲間の作品のあとに、近い語の作品が並ぶ。
     WordNet（wnjpn.db。Actions が自動で取ってくる）がなければ、この手順は飛ばす。
  5. cards.json に書き出す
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
SYN = ROOT / "synonyms.txt"          # Sudachi の同義語辞書（なくても動く）
YOSE = ROOT / "data" / "yose.txt"    # 自分で決める仲間（なくても動く）
WN = ROOT / "wnjpn.db"               # 日本語WordNet（なくても動く）
NEAR_MAX = 8                         # 1語あたりの近い語の数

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
        "cid": find_col(head, "カードID"),
        "key": find_col(head, "合言葉ハッシュ"),
        "kind": find_col(head, "種別"),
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
        if get(r, "kind") in ("更新", "取下げ", "テスト"):   # 直す・下げる の依頼の行は棚に出さない
            continue
        if not get(r, "text") or not get(r, "title"):
            continue
        out.append({k: get(r, k) for k in col})
    return out


def clean(text):
    """改行と字下げを取り除く。英語の単語のあいだの空白は残す。"""
    text = text.replace("\r", "").replace("　", "")
    text = re.sub(r"[ \t\n]+", " ", text)
    text = re.sub(r"(?<=[^\x00-\x7F]) | (?=[^\x00-\x7F])", "", text)  # 日本語に接する空白だけ消す
    return text.strip()


def cut(text):
    return text[:CUT]


def load_groups():
    """語 → 仲間の名前 の対応を作る。"""
    group = {}
    if SYN.exists():
        for line in SYN.read_text(encoding="utf-8").splitlines():
            f = line.split(",")
            if len(f) < 9 or f[2] == "2":      # 辞書が「広げない」と決めている語は使わない
                continue
            w = f[8]
            if re.fullmatch(r"[\x00-\x7F]+", w):  # 英語の見出しは使わない
                continue
            group.setdefault(w, "s" + f[0])
    if YOSE.exists():
        for i, line in enumerate(YOSE.read_text(encoding="utf-8").splitlines()):
            words = line.split()
            if len(words) >= 2 and not line.startswith("#"):
                for w in words:
                    group[w] = "y" + str(i)      # 自分で決めた仲間を優先
    return group


def near_words(words, key):
    """日本語WordNetで、棚のタグどうしの「近い語」を調べる。
    同じ意味の語、すぐ上の語（雨→降水）、すぐ下の語（雨→夕立）、
    兄弟の語（春→冬。親の下に20語以下のときだけ）を近いとみなす。
    語にいくつも意味があるときは、いちばんよく使われる意味だけを見る。"""
    if not WN.exists():
        return {}
    import sqlite3
    c = sqlite3.connect(str(WN))
    ok = "('hand','mono','multi')"

    def main_synset(w):
        rows = c.execute(
            f"""select s.synset,
                coalesce((select max(e.freq) from sense e where e.synset = s.synset and e.lang = 'eng'), 0)
                from word w join sense s on s.wordid = w.wordid
                where w.lang = 'jpn' and w.lemma = ? and w.pos = 'n' and s.src in {ok}""", (w,)).fetchall()
        return max(rows, key=lambda r: r[1])[0] if rows else None

    def lemmas(ss):
        return {r[0] for r in c.execute(
            f"""select w.lemma from sense s join word w on w.wordid = s.wordid
                where s.synset = ? and w.lang = 'jpn' and s.src in {ok}""", (ss,))}

    def link(ss, kind):
        return [r[0] for r in c.execute("select synset2 from synlink where synset1 = ? and link = ?", (ss, kind))]

    base = {}
    for w in words:
        s = main_synset(w)
        if not s:
            continue
        r = set(lemmas(s))
        for h in link(s, "hype"):
            r |= lemmas(h)
            kids = link(h, "hypo")
            if len(kids) <= 20:
                for k in kids:
                    r |= lemmas(k)
        for k in link(s, "hypo"):
            r |= lemmas(k)
        base[w] = r

    mates = {}
    for w in words:
        mates.setdefault(key(w), []).append(w)
    out = {}
    for w in words:
        group = mates[key(w)]
        rel = []
        for t in words:
            if key(t) == key(w):
                continue
            if any(t in base.get(m, ()) or m in base.get(t, ()) for m in group):
                rel.append(t)
        if rel:
            out[w] = sorted(rel)[:NEAR_MAX]
    return out


def nouns(tok, text):
    words = []
    for m in tok.tokenize(text, SplitMode.C):
        pos = m.part_of_speech()
        if pos[0] != "名詞" or pos[1] != "普通名詞" or pos[2] not in KEEP_POS:
            continue
        w = m.surface()
        if w in STOP or len(w) > 8:
            continue
        if re.fullmatch(r"[ぁ-ゟ]{1,2}", w) or not re.search(r"[^\x00-\x7F]", w):   # 短いひらがな・英数字だけの語は除く
            continue
        words.append(w)
    return words


def main():
    rows = read_rows()
    group = load_groups()
    key = lambda w: group.get(w, w)
    d = Dictionary()
    tok = d.tokenizer() if hasattr(d, "tokenizer") else d.create()
    cards, bags = [], []
    seen = set()
    for r in rows:
        full = clean(r["text"])
        cid = r.get("cid", "")
        if not re.fullmatch(r"[a-z0-9]{6,20}", cid):   # カードIDがない古い行は、URLと題名から作る
            ident = (r["url"] or r["title"]) + "|" + r["title"]
            cid = hashlib.sha1(ident.encode("utf-8")).hexdigest()[:10]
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
        if re.fullmatch(r"[0-9a-f]{64}", r.get("key", "")):
            cards[-1]["key"] = r["key"]   # 合言葉を元に戻せない形にした値。編集ページで自分の三行半を探すのに使う
        bags.append((Counter(nouns(tok, full)), full[:CUT]))

    n = len(cards)
    df = Counter()            # 仲間ごとに、何作品に出てくるか
    for bag, _ in bags:
        df.update({key(w) for w in bag})
    shared_limit = max(3, math.ceil(n * 0.4))   # 4割を超える作品に出る語は「ありふれた語」とみなす

    for card, (bag, shown) in zip(cards, bags):
        d = lambda w: df[key(w)]
        def score(w):
            s = bag[w] * (math.log((n + 1) / (d(w) + 1)) + 1)
            return s * (1.5 if w in shown else 1.0)   # 三行半の中に見える語を少し優先
        def pick(cands, limit, chosen):
            out = []
            for w in cands:
                if len(out) >= limit:
                    break
                if key(w) not in {key(t) for t in chosen + out}:   # 同じ仲間は1つだけ
                    out.append(w)
            return out
        shared = pick(sorted([w for w in bag if 2 <= d(w) <= shared_limit], key=lambda w: (-bag[w], -(w in shown))), SHARED_MAX, [])
        own = pick(sorted([w for w in bag if d(w) == 1], key=score, reverse=True), OWN_MAX, shared)
        tags = shared + own
        if len(tags) < SHARED_MAX + OWN_MAX:   # 足りなければ残りから補う
            rest = sorted([w for w in bag if w not in tags and d(w) <= shared_limit], key=score, reverse=True)
            tags += pick(rest, SHARED_MAX + OWN_MAX - len(tags), tags)
        card["tags"] = tags

    used = sorted({t for c in cards for t in c["tags"]})
    related = near_words(used, key)
    data = {
        "note": "このファイルは scripts/build.py が data/source.csv から自動で作ります。直接書き換えないでください。",
        "groups": {t: key(t) for t in used if key(t) != t},   # 似た意味の語の仲間
        "related": related,                                   # 近い語
        "cards": cards,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    linked = sum(1 for c in cards if any(df[key(t)] >= 2 for t in c["tags"]))
    print(f"{n} 枚のカードを書き出しました（ほかとつながる語を持つカード: {linked} 枚、近い語を持つ語: {len(related)} 語）")


if __name__ == "__main__":
    main()
