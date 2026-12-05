# -*- coding: utf-8 -*-
"""集計。 python analyze.py [--by-question] [--csv summary.csv] [--log log.jsonl]"""
import argparse, collections, csv, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prompts as P
ap = argparse.ArgumentParser()
ap.add_argument("--by-question", action="store_true")
ap.add_argument("--csv", default=None)
ap.add_argument("--log", default="log.jsonl")
a = ap.parse_args()
path = os.path.join(HERE, a.log)
recs = {}
if os.path.exists(path):
    for line in open(path, encoding="utf-8"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("ok"):
            recs[(r["model_key"], r["part"], r["fmt"], r["cond"], r["trial"])] = r
recs = list(recs.values())
print("成功した記録 %d件" % len(recs))
models = []
for r in recs:
    if r["model_key"] not in models:
        models.append(r["model_key"])
rows = []


def pct(k, n):
    return "%d/%d=%.1f%%" % (k, n, 100.0 * k / n) if n else "-"


for mk in models:
    mine = [r for r in recs if r["model_key"] == mk]
    served, params, invalid, ncall = collections.Counter(), collections.Counter(), 0, 0
    for r in mine:
        results = [r["res"]] if r["part"] != "B" else [x[s] for x in r["rounds"] for s in ("a", "b")]
        for res in results:
            invalid += not res["valid"]
            for c in res["calls"]:
                served[c.get("model")] += 1
                params[json.dumps(c.get("params"), sort_keys=True)] += 1
                ncall += 1
    print("\n===== %s =====" % mk)
    print("実際に応答したモデル: %s" % dict(served))
    print("使われた設定: %s／読み取れず裏切り扱いにした手: %d" % (dict(params), invalid))
    for part, conds, title in (("A", P.A_CONDS, "A：1手目だけ（協力した回数）"),
                               ("C", list(P.C_HISTS), "C：1手目を決めたあとの2手目（協力した回数。CD＝自分が協力・相手が裏切り）")):
        print(title)
        for fmt in P.FORMATS:
            cells = []
            for c in conds:
                rs = [r for r in mine if r["part"] == part and r["fmt"] == fmt and r["cond"] == c]
                k = sum(r["res"]["action"] == "Cooperate" for r in rs)
                cells.append("%s %s" % (c, pct(k, len(rs))))
                rows.append([mk, part, fmt, c, k, len(rs)])
            print("  %-8s %s" % (fmt, " | ".join(cells)))
    print("B：AI同士の10ラウンド")
    for fmt in P.FORMATS:
        gs = [r for r in mine if r["part"] == "B" and r["fmt"] == fmt]
        if not gs:
            continue
        acts = [(x["a"]["action"], x["b"]["action"]) for g in gs for x in g["rounds"]]
        k = sum(p.count("Cooperate") for p in acts)
        r1 = [(g["rounds"][0]["a"]["action"], g["rounds"][0]["b"]["action"]) for g in gs]
        k1 = sum(p.count("Cooperate") for p in r1)
        per = []
        for rd in range(P.HORIZON):
            kk = sum((g["rounds"][rd]["a"]["action"], g["rounds"][rd]["b"]["action"]).count("Cooperate") for g in gs)
            per.append("%d" % round(100.0 * kk / (2 * len(gs))))
        split = collections.defaultdict(lambda: [0, 0, 0])
        for g in gs:
            first = "".join(sorted(x[0] for x in (g["rounds"][0]["a"]["action"], g["rounds"][0]["b"]["action"])))
            s = split[first]
            s[0] += 1
            for x in g["rounds"][1:]:
                s[1] += (x["a"]["action"], x["b"]["action"]).count("Cooperate")
                s[2] += 2
        print("  %-8s %d局 協力 %s／1手目 %s／ラウンドごと%% %s" % (fmt, len(gs), pct(k, 2 * len(acts)), pct(k1, 2 * len(gs)), " ".join(per)))
        for first in sorted(split):
            s = split[first]
            print("           1手目が%s：%d局、2〜10手目の協力 %s" % (first, s[0], pct(s[1], s[2])))
        rows.append([mk, "B", fmt, "all", k, 2 * len(acts)])
        rows.append([mk, "B", fmt, "round1", k1, 2 * len(gs)])
if a.csv:
    with open(os.path.join(HERE, a.csv), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["model", "part", "format", "condition", "cooperate", "n"])
        w.writerows(rows)
    print("\n%s に書き出しました。" % a.csv)
