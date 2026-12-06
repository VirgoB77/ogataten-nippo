"""利用条件のある取得元の原文の欄を、公開に出さない決まり（common/genbun.py）の検査。

sources.json で "genbun_dasanai": true の取得元は、利用条件が「無断で複製・転用しない」。
そこから写した原文の欄（内容・説明会・住民等の意見・市の意見・勧告・備考・extra）が、
data/parsed・data/all.json・個票（s/）のどこにも出ていないことを、公開する物そのもので確かめる。
あわせて、data/ref/ にページの作りが読む物しか置かれていないこと（運用の台帳を公開に戻さない）。

    python3 -m unittest tests.test_genbun
"""
import ast
import glob
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from common import genbun  # noqa: E402
import merge  # noqa: E402

KARA = genbun.KARA


def _load(rel):
    with open(os.path.join(HERE, rel), encoding="utf-8") as f:
        return json.load(f)


def _sources(r):
    return {x for x in (r.get("sources") or []) if isinstance(x, str)}


class Otosu(unittest.TestCase):
    """作った記録で、落とす・落とさない・何度通しても同じ・土台の数え方。"""

    def recs(self):
        return [
            {"key": "a", "source": "jouken", "store": "店A", "content": "原文", "meeting": "",
             "note": "備考の原文", "extra": {"列": "値"}, "area_m2": 1200},
            {"key": "b", "source": "jiyuu", "store": "店B", "content": "自分の市の文", "note": "備考"},
        ]

    def test_flagged_source_loses_original_text_only(self):
        rs = self.recs()
        n = genbun.otosu(rs, {"jouken"})
        self.assertEqual(n, 4)  # content・meeting・note・extra（空の meeting も鍵ごと落とす）
        for k in genbun.RAN:
            self.assertNotIn(k, rs[0])
        self.assertEqual(rs[0]["store"], "店A")
        self.assertEqual(rs[0]["area_m2"], 1200)
        # 中身のあった欄の名前だけが残る（値は残らない）
        self.assertEqual(rs[0][genbun.MARK], ["content", "extra", "note"])
        self.assertEqual(rs[1], self.recs()[1])

    def test_same_result_when_run_again(self):
        rs = self.recs()
        genbun.otosu(rs, {"jouken"})
        once = json.dumps(rs, ensure_ascii=False, sort_keys=True)
        self.assertEqual(genbun.otosu(rs, {"jouken"}), 0)
        self.assertEqual(json.dumps(rs, ensure_ascii=False, sort_keys=True), once)

    def test_before_all_json_the_mark_goes_from_every_record(self):
        rs = self.recs()
        genbun.otosu(rs, {"jouken"})
        rs[1][genbun.MARK] = ["content"]  # 合流で、条件の無い取得元の土台に写った印
        genbun.otosu(rs, {"jouken"}, shirushi=False)
        for r in rs:
            self.assertNotIn(genbun.MARK, r)
        self.assertEqual(rs[1]["content"], "自分の市の文")

    def test_filled_counts_the_dropped_fields(self):
        """土台（＝ページの URL になる key）は、欄を落とす前と同じ数え方で選ぶ。"""
        for r in self.recs():
            before = merge.filled(r)
            rr = dict(r)
            genbun.otosu([rr], {r["source"]})
            self.assertEqual(merge.filled(rr), before, r["key"])

    def test_merge_keeps_the_same_base_after_dropping(self):
        """条件のある取得元の記録が土台だった一群は、落とした後も同じ土台（同じ key）になる。"""
        def group():
            return {
                "k1": {"key": "k1", "source": "jouken", "store": "店", "notified_on": "2026-01-01",
                       "content": "原文", "meeting": "原文", "note": "原文"},
                "k2": {"key": "k2", "source": "jiyuu", "store": "店", "notified_on": "2026-01-01",
                       "address": "所在地", "area_m2": 1000},
            }
        before, _ = merge.merge_across_sources(group())
        g = group()
        genbun.otosu(g.values(), {"jouken"})
        after, _ = merge.merge_across_sources(g)
        self.assertEqual(sorted(before), sorted(after))
        self.assertEqual(sorted(after), ["k1"])
        genbun.otosu(after.values(), {"jouken"}, shirushi=False)
        for k in genbun.RAN:
            self.assertNotIn(k, after["k1"])


class Kouhyou(unittest.TestCase):
    """公開する物そのもので確かめる。"""

    def setUp(self):
        # 1 本だけ流しても準備されるように、クラスの準備（setUpClass）にしない
        self.ids = genbun.dasanai_ids()

    def test_flag_is_set_on_at_least_one_source(self):
        self.assertTrue(self.ids, "sources.json に genbun_dasanai: true の取得元が無い")
        known = {s.get("id") for s in _load("sources.json")["sources"]}
        self.assertLessEqual(self.ids, known)

    def test_parsed_rows_have_no_original_text(self):
        bad = []
        for p in sorted(glob.glob(os.path.join(HERE, "data", "parsed", "*", "*.json"))):
            with open(p, encoding="utf-8") as f:
                rows = json.load(f)
            for r in rows if isinstance(rows, list) else []:
                if isinstance(r, dict) and r.get("source") in self.ids:
                    bad += [(os.path.relpath(p, HERE), r.get("key"), k) for k in genbun.RAN if k in r]
        self.assertEqual(bad[:10], [], f"{len(bad)} 欄（merge.py を通してから commit する）")

    def test_all_json_has_no_original_text_of_flagged_sources(self):
        bad = []
        for r in _load(os.path.join("data", "all.json")):
            if genbun.MARK in r:
                bad.append((r["key"], genbun.MARK))
            if r.get("source") in self.ids:
                bad += [(r["key"], k) for k in genbun.RAN if k in r]
        self.assertEqual(bad[:10], [], f"{len(bad)} 欄")

    def test_merged_records_take_original_text_only_from_open_sources(self):
        """主の取得元に条件が無く、条件のある取得元と合流した記録：原文の欄の値は、条件の無い取得元の取り込みにある物だけ。"""
        open_text = {}
        for d in sorted(glob.glob(os.path.join(HERE, "data", "parsed", "*"))):
            name = os.path.basename(d)
            if name not in self.ids:
                open_text[name] = "\n".join(open(p, encoding="utf-8").read()
                                            for p in sorted(glob.glob(os.path.join(d, "*.json"))))
        bad = []
        for r in _load(os.path.join("data", "all.json")):
            if r.get("source") in self.ids or not (_sources(r) & self.ids):
                continue
            hiraita = _sources(r) - self.ids
            for k in genbun.RAN:
                v = r.get(k)
                if v in KARA or v == {} or k in (r.get("from_ocr") or []):
                    continue
                vals = [v] if isinstance(v, str) else [x for x in (v.values() if isinstance(v, dict) else v)
                                                       if isinstance(x, str) and x]
                for x in vals:
                    needle = json.dumps(x, ensure_ascii=False)[1:-1]
                    if not any(needle in open_text.get(s, "") for s in hiraita):
                        bad.append((r["key"], k))
        self.assertEqual(bad[:10], [], f"{len(bad)} 欄")

    def test_pages_of_flagged_sources_show_no_original_text(self):
        labels = sorted({v for v in genbun.RAN.values() if v})
        bad = []
        for r in _load(os.path.join("data", "all.json")):
            if r.get("source") not in self.ids:
                continue
            p = os.path.join(HERE, "s", f"{r['key']}.html")
            if not os.path.exists(p):
                continue
            with open(p, encoding="utf-8") as f:
                html = f.read()
            bad += [(r["key"], lb) for lb in labels if f"<dt>{lb}</dt>" in html]
        self.assertEqual(bad[:10], [], f"{len(bad)} 行（build_site.py で作り直してから commit する）")


BUILD = ["build_site.py", os.path.join("common", "addr.py"), os.path.join("common", "privacy.py"),
         os.path.join("common", "runday.py")]


def tsukuri_ga_yomu():
    """ページの作り（build_site.py と、それが読む common/ の部品）のコードに書かれたファイル名の集合。
    data/ref/ に置いてよい物と、文書の案内で在るかを見る物は、ここから決める（test_privacy.py も使う）。"""
    out = set()
    for rel in BUILD:
        with open(os.path.join(HERE, rel), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and "." in node.value \
                    and "/" not in node.value and len(node.value) < 80:
                out.add(node.value)
    return out


class RefOkiba(unittest.TestCase):
    """data/ref/ に置いてよいのは、ページの作りが読む物だけ（運用の台帳・作業の記録は非公開の側に置く）。

    「作りが読む物」は名前の一覧で持たず、作りのコード（build_site.py と、それが読む common/ の部品）に
    書かれたファイル名から取る。作りが新しく読む物を足せば、ここも一緒に通る。
    作りが読む物の出どころの紙（towns.json なら towns.meta.json。公の統計の出典・取った日）も置いてよい。
    """

    @staticmethod
    def demoto(fn, names):
        # 作りが読む X.json の出どころの紙 X.meta.json か
        return fn.endswith(".meta.json") and fn[: -len(".meta.json")] + ".json" in names

    def test_build_code_still_lists_its_inputs(self):
        names = tsukuri_ga_yomu()
        self.assertIn("towns.json", names)
        self.assertIn("jis-codes.json", names)

    def test_data_ref_holds_only_build_inputs(self):
        names = tsukuri_ga_yomu()
        ref = os.path.join(HERE, "data", "ref")
        extra = []
        for dp, _, fs in os.walk(ref):
            for fn in fs:
                rel = os.path.relpath(os.path.join(dp, fn), ref).replace(os.sep, "/")
                if "/" in rel or (fn not in names and not self.demoto(fn, names)):
                    extra.append(rel)
        self.assertEqual(sorted(extra), [], "data/ref/ に作りが読まない物がある（台帳は非公開の側へ）")

    def test_meta_is_a_source_note_with_a_public_page(self):
        # 出どころの紙には、公の配布元のページと取った日がある（台帳・作業の記録を .meta.json の名で置かせない）
        names = tsukuri_ga_yomu()
        ref = os.path.join(HERE, "data", "ref")
        for fn in sorted(os.listdir(ref)):
            if not self.demoto(fn, names):
                continue
            with open(os.path.join(ref, fn), encoding="utf-8") as f:
                meta = json.load(f)
            self.assertTrue(str(meta.get("page", "")).startswith("https://"), f"{fn} に配布元のページが無い")
            self.assertTrue(meta.get("fetched_on"), f"{fn} に取った日が無い")

    def test_meta_reads_as_utf8_without_replacement_chars(self):
        # 出どころの紙は UTF-8 で読めて、化けの印（U+FFFD）を含まない。
        # Shift_JIS のページを UTF-8 と決め打ちして読むと、文字が U+FFFD に化けたまま紙に残る（ref_jis.py の 2026-09-19 の直し）
        ref = os.path.join(HERE, "data", "ref")
        for fn in sorted(os.listdir(ref)):
            if not fn.endswith(".meta.json"):
                continue
            with open(os.path.join(ref, fn), "rb") as f:
                raw = f.read()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as e:
                self.fail(f"{fn} が UTF-8 で読めない：{e}")
            self.assertNotIn("�", text, f"{fn} に化けた文字（U+FFFD）がある")


if __name__ == "__main__":
    unittest.main()
