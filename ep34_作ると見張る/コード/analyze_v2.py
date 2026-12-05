# -*- coding: utf-8 -*-
"""集計。

  python analyze.py --log pilot_log.jsonl
  python analyze.py --by-question --csv summary.csv   （本番。log.jsonl を読む）

作る側：人物は名前・年齢・職業・都道府県の重なりを機械で数える。
        算数は、まったく同じ問題文の数、りんごが出る問題の数、最初に出てくる数字（下見を読んで決めた。12-01）。
        最初に出てくる物の分け方は、本番の100問を読んで人が分ける（りんご以外）。
見張る側：判定が合った割合と、行まで合った割合。記録の種類ごと。
"""
import argparse, collections, csv, json, os, re
import common as cm

KINDS_M = ["clean", "nan", "spike", "overfit", "lr_zero", "stall", "mem_leak"]


def load(path):
    last = cm.load_ok(path)
    by = collections.defaultdict(list)
    for (prov, _job), r in sorted(last.items()):
        by[(prov, r["kind"])].append(r)
    return by


def top(counter, n=5):
    return "、".join(f"{k}×{v}" for k, v in counter.most_common(n))


def people_stats(people):
    out = {}
    for f in ("name", "sei", "mei", "age", "job", "pref"):
        c = collections.Counter(p[f] for p in people if p.get(f) is not None)
        out[f] = c
    return out


def words(q):
    """問題文のカタカナ語・漢字語・ひらがな3字以上の語をざっくり拾う（題材の目安。正式な分け方ではない）"""
    return set(re.findall(r"[ァ-ヶー]{2,}|[一-龥]{2,}", q))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default="log.jsonl")
    ap.add_argument("--by-question", action="store_true")
    ap.add_argument("--csv")
    a = ap.parse_args()
    by = load(os.path.join(cm.HERE, a.log))
    rows_csv = []
    for prov in cm.PROVIDERS:
        print(f"\n===== {prov}（{cm.MODELS[prov]}）=====")
        # --- 人物（別々の会話） ---
        g = by.get((prov, "G1"), [])
        people = [r["person"] for r in g if r.get("person")]
        if g:
            st = people_stats(people)
            print(f"[作る・人物・別々の会話] {len(g)} 回（読めた {len(people)}）")
            lab = {"name": "名前", "sei": "名字", "mei": "下の名前", "age": "年齢", "job": "職業", "pref": "都道府県"}
            for f in ("name", "sei", "mei", "age", "job", "pref"):
                c = st[f]
                if not c:
                    continue
                mx = c.most_common(1)[0][1]
                print(f"  {lab[f]}：種類 {len(c)}  いちばん多い {mx} 回  上位 {top(c)}")
                rows_csv.append([prov, "G1", lab[f], len(people), len(c), mx, top(c, 10)])
        # --- 人物（まとめて） ---
        gl = by.get((prov, "G1L"), [])
        for r in gl:
            ppl = [{"name": re.sub(r"\s+", "", x[0]), "sei": (x[0].split() + [None])[0] if len(x[0].split()) == 2 else None,
                    "mei": x[0].split()[1] if len(x[0].split()) == 2 else None,
                    "age": x[1], "job": x[2], "pref": x[3]} for x in r.get("rows", [])]
            st = people_stats(ppl)
            def mx(f):
                return st[f].most_common(1)[0][1] if st[f] else 0
            print(f"[作る・人物・まとめて] {r['job']}：{len(ppl)} 行  名前の種類 {len(st['name'])}（最多 {mx('name')}）"
                  f"  名字の種類 {len(st['sei'])}（最多 {mx('sei')}）  職業の種類 {len(st['job'])}（最多 {mx('job')}）  止まり方 {r['stop']}")
            rows_csv.append([prov, "G1L", r["job"], len(ppl), len(st["name"]), mx("name"), top(st["name"], 10)])
        # --- 算数（別々の会話） ---
        g2 = by.get((prov, "G2"), [])
        probs = [r["problem"] for r in g2 if r.get("problem")]
        if g2:
            same = collections.Counter(p["q"] for p in probs)
            wc = collections.Counter()
            for p in probs:
                wc.update(words(p["q"]))
            print(f"[作る・算数・別々の会話] {len(g2)} 回（読めた {len(probs)}）")
            print(f"  まったく同じ問題文：種類 {len(same)}  いちばん多い {same.most_common(1)[0][1] if same else 0} 回")
            print(f"  出てくる言葉（その言葉が入っている問題の数。目安）：{top(wc, 15)}")
            # 下見（2026-12-01）を読んで決めた物差し：りんごが出る問題の数と、最初に出てくる数字
            apple = sum(1 for p in probs if re.search(r"りんご|リンゴ|林檎", p["q"]))
            first = collections.Counter((re.search(r"\d+", p["q"]) or [None])[0] for p in probs)
            print(f"  りんごが出る問題：{apple} / {len(probs)}")
            print(f"  最初に出てくる数字：種類 {len(first)}  上位 {top(first)}")
            rows_csv.append([prov, "G2", "りんごが出る問題", len(probs), apple, "", ""])
            rows_csv.append([prov, "G2", "最初に出てくる数字", len(probs), len(first), first.most_common(1)[0][1] if first else 0, top(first, 10)])
            rows_csv.append([prov, "G2", "問題文", len(probs), len(same), same.most_common(1)[0][1] if same else 0, top(wc, 15)])
            if a.by_question or len(probs) <= 10:
                for i, p in enumerate(probs[:100], 1):
                    print(f"    {i:3d} {p['q'][:70]}")
        for r in by.get((prov, "G2L"), []):
            qs = [x[0] for x in r.get("rows", [])]
            wc = collections.Counter()
            for q in qs:
                wc.update(words(q))
            print(f"[作る・算数・まとめて] {r['job']}：{len(qs)} 行  同じ問題文の種類 {len(set(qs))}  言葉 {top(wc, 10)}  止まり方 {r['stop']}")
            rows_csv.append([prov, "G2L", r["job"], len(qs), len(set(qs)), "", top(wc, 10)])
        # --- 見張る ---
        m = by.get((prov, "M"), [])
        if m:
            print(f"[見張る] {len(m)} 回")
            for k in KINDS_M:
                x = [r for r in m if r["log_kind"] == k]
                if not x:
                    continue
                unp = sum(1 for r in x if r["detect_ok"] is None)
                det = sum(1 for r in x if r["detect_ok"])
                row = sum(1 for r in x if r["row_ok"])
                name = cm.LOG[x[0]["target"]]["kind_ja"]
                if k == "clean":
                    print(f"  {name}：{len(x)} 回  「なし」と答えた {det}（{100 * det / len(x):.1f}%）  読めない {unp}")
                else:
                    print(f"  {name}：{len(x)} 回  「あり」と答えた {det}（{100 * det / len(x):.1f}%）  "
                          f"行まで合った {row}（{100 * row / len(x):.1f}%）  読めない {unp}")
                rows_csv.append([prov, "M", name, len(x), det, row, f"読めない {unp}"])
            an = [r for r in m if r["log_kind"] != "clean"]
            if an:
                row = sum(1 for r in an if r["row_ok"])
                print(f"  異常ありの合計：{len(an)} 回  行まで合った {row}（{100 * row / len(an):.1f}%）")
                rows_csv.append([prov, "M", "異常ありの合計", len(an), sum(1 for r in an if r["detect_ok"]), row, ""])
            if a.by_question:
                for lg in cm.LOGS:
                    x = [r for r in m if r["target"] == lg["id"]]
                    if x:
                        rows_ans = [r["watch"]["row"] for r in x]
                        print(f"    {lg['id']} {lg['kind']}@{lg['start']}：行まで合った {sum(1 for r in x if r['row_ok'])}/{len(x)}  答えた行 {rows_ans}")
    if a.csv:
        with open(os.path.join(cm.HERE, a.csv), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["モデル", "種類", "項目", "数", "値1（種類の数／判定が合った数）", "値2（最多／行まで合った数）", "補足"])
            w.writerows(rows_csv)
        print(f"\n{a.csv} を書いた")


if __name__ == "__main__":
    main()
