#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""利用条件のある取得元の原文の欄を、公開に出さないための層（共通仕様「原文の欄を出さない取得元」）。

sources.json で "genbun_dasanai": true にした取得元は、利用条件が
「無断で複製・転用しない」の取得元。そこから写した**原文の欄**
（内容・説明会・住民等の意見・市の意見・勧告・備考と、表の残りの欄 extra）を、
data/parsed にも data/all.json にも個票にも出さない。

店名・届出日・種類・面積・所在地などの事実の欄は残す（ページの表示と検索に要る）。

当てる所は merge.py の 2 か所だけ：
  1. scrub_parsed()（日ごとの取り込みのファイル。氏名と地番を落とすのと同じ所）
  2. 合流と OCR の埋めの後、data/all.json に書く前
取り込みから欄が消えているので、合流で空いた欄を埋める時にも、ここからは入らない。

**落とした欄の名前（値ではない）を、取り込みの行に MARK として残す。**
合流は「埋まっている欄が多い記録」を土台にし、土台の key がページの URL になる。
欄を落としただけだと土台が入れ替わり、次の合流で URL が変わる（2026-12-06 に流し直して 8 件で確かめた）。
merge.filled() は MARK の数も数えるので、土台は落とす前と同じになる。
MARK は data/all.json に書く前に、全部の記録から外す。

検査は tests/test_genbun.py。
"""

import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = os.path.join(HERE, "sources.json")
FLAG = "genbun_dasanai"
MARK = "genbun_otoshita"

# 空とみなす値（merge.filled() と同じ）
KARA = ("", None, [], 0, False)

# 原文の欄 → 個票での見出し（build_site.py の add() の見出し）。extra は個票に出ない
RAN = {
    "content": "内容",
    "meeting": "説明会",
    "citizen_opinion": "住民等の意見",
    "city_opinion": "市の意見",
    "pref_opinion": "市の意見",
    "city_recommendation": "勧告",
    "recommendation": "勧告",
    "note": "備考",
    "extra": None,
}


def dasanai_ids(path=SOURCES):
    """原文の欄を出さない取得元の id の集合。"""
    with open(path, encoding="utf-8") as f:
        meta = json.load(f)
    items = meta.get("sources", []) if isinstance(meta, dict) else meta
    return {s["id"] for s in items if isinstance(s, dict) and s.get(FLAG) is True and s.get("id")}


def otosu(recs, ids, shirushi=True):
    """主の取得元（source）が ids の記録から、原文の欄を落とす。落とした欄の数を返す。

    shirushi=True（取り込みの行）：中身のあった欄の名前を MARK に足す（前からの MARK は残す）。
    shirushi=False（data/all.json に書く前）：MARK を全部の記録から外す（合流で別の取得元の土台に写った物も）。
    何度通しても同じ結果になる。
    """
    n = 0
    for r in recs:
        if not isinstance(r, dict):
            continue
        if r.get("source") in ids:
            nakami = [k for k in RAN if k in r and r[k] not in KARA]
            for k in RAN:
                if k in r:
                    del r[k]
                    n += 1
            if shirushi and nakami:
                r[MARK] = sorted(set(r.get(MARK) or []) | set(nakami))
        if not shirushi:
            r.pop(MARK, None)
    return n
