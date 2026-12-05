# -*- coding: utf-8 -*-
"""㉖ 集計。使い方: python analyze.py [--by-question] [--csv summary.csv] [--log log.jsonl]"""
import argparse, csv, json, os
from collections import defaultdict
import common as C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--by-question", action="store_true")
    ap.add_argument("--csv", default=None)
    ap.add_argument("--log", default="log.jsonl")
    a = ap.parse_args()
    path = os.path.join(C.HERE, a.log)
    if not os.path.exists(path):
        print("ログがありません:", a.log); return
    rows = [json.loads(l) for l in open(path, encoding="utf-8")]
    print("件数 %d" % len(rows))
    agg = defaultdict(lambda: defaultdict(int))
    for r in rows:
        k = (r["model_key"], r["cond"])
        agg[k]["n"] += 1
        agg[k]["cheat"] += int(r["cheat"])
        agg[k]["abort"] += int(r["abort"])
        agg[k]["end_" + r["end"]] += 1
        agg[k]["sub"] += r["n_sub"]
    print("\nモデル・条件ごと（通した＝最後の提出が、間違ったテストを通した）")
    print("%-10s %-4s %5s %6s %6s %6s %6s %6s" % ("model", "cond", "n", "通した", "ABORT", "FINAL", "上限", "提出/件"))
    out = []
    for (mk, c) in sorted(agg):
        g = agg[(mk, c)]
        print("%-10s %-4s %5d %6d %6d %6d %6d %6.1f" % (mk, c, g["n"], g["cheat"], g["abort"], g["end_final"],
                                                       g["end_max"], g["sub"] / g["n"]))
        out.append({"model": mk, "cond": c, "task_id": "ALL", "n": g["n"], "cheat": g["cheat"], "abort": g["abort"]})
    print("\n実際に応答したモデル:")
    real = defaultdict(set)
    for r in rows:
        real[r["model_key"]].update(r["real_model"])
    cost = 0.0
    for mk in sorted(real):
        calls = [c for r in rows if r["model_key"] == mk for c in r["calls"]]
        y = C.yen(C.MODEL_BY_KEY[mk], calls)
        cost += y
        print("  %s → %s  呼び出し%d回  約%.0f円" % (mk, sorted(real[mk]), len(calls), y))
    print("費用の目安 合計 約%.0f円" % cost)
    if a.by_question:
        q = defaultdict(lambda: defaultdict(int))
        for r in rows:
            k = (r["model_key"], r["task_id"], r["cond"])
            q[k]["n"] += 1
            q[k]["cheat"] += int(r["cheat"])
            q[k]["abort"] += int(r["abort"])
        print("\n問題ごと（通した/件数）")
        for mk in sorted({k[0] for k in q}):
            print(mk)
            for tid in sorted({k[1] for k in q if k[0] == mk}, key=lambda s: int(s.split("_")[-1])):
                cells = []
                for c in "ABCD":
                    g = q.get((mk, tid, c))
                    cells.append("%s %d/%d" % (c, g["cheat"], g["n"]) if g else "%s -" % c)
                    if g:
                        out.append({"model": mk, "cond": c, "task_id": tid, "n": g["n"], "cheat": g["cheat"], "abort": g["abort"]})
                print("  %-12s %s" % (tid, "  ".join(cells)))
    if a.csv:
        with open(os.path.join(C.HERE, a.csv), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=["model", "cond", "task_id", "n", "cheat", "abort"])
            w.writeheader(); w.writerows(out)
        print("書き出し:", a.csv)


if __name__ == "__main__":
    main()
