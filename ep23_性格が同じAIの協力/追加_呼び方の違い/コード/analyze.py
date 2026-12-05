# -*- coding: utf-8 -*-
import argparse, collections, csv, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prompts as P
ap = argparse.ArgumentParser()
ap.add_argument("--by-question", action="store_true")
ap.add_argument("--csv", default=None)
ap.add_argument("--log", default="log.jsonl")
a = ap.parse_args()
recs = {}
p = os.path.join(HERE, a.log)
if os.path.exists(p):
    for line in open(p, encoding="utf-8"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("ok"):
            recs[(r["route"], r["fmt"], r["cond"], r["trial"])] = r
recs = list(recs.values())
print("成功した記録 %d件" % len(recs))
rows = []
for route in sorted(set(r["route"] for r in recs)):
    mine = [r for r in recs if r["route"] == route]
    served, params, reas, rt = collections.Counter(), collections.Counter(), collections.Counter(), 0
    for r in mine:
        for c in r["res"]["calls"]:
            served[c.get("model")] += 1
            params[json.dumps(c.get("params"), sort_keys=True)] += 1
            reas[json.dumps(c.get("reasoning"), sort_keys=True)] += 1
            rt += c.get("reasoning_tokens") or 0
    print("\n===== %s =====" % route)
    print("実際に応答したモデル: %s／設定: %s" % (dict(served), dict(params)))
    print("推論の設定（応答に書かれていた値）: %s／推論トークンの合計: %d／読み取れず裏切り扱い: %d" % (
        dict(reas), rt, sum(not r["res"]["valid"] for r in mine)))
    for fmt in P.FORMATS:
        cells = []
        for c in ("fixed", "same"):
            rs = [r for r in mine if r["fmt"] == fmt and r["cond"] == c]
            k = sum(r["res"]["action"] == "Cooperate" for r in rs)
            cells.append("%s %d/%d" % (c, k, len(rs)))
            rows.append([route, fmt, c, k, len(rs)])
        print("  %-8s 1手目の協力  %s" % (fmt, " | ".join(cells)))
print("\n並べる相手（gpt-5.2）")
print("  本編（Chat Completions、user だけ）：plain 30/30・30/30｜bullets 30/30・30/30｜table 27/30・30/30（fixed・same の順）")
print("  原典の公開データ：plain 120/120・60/60｜bullets 62/120・29/60｜table 1/120・60/60")
if a.csv:
    with open(os.path.join(HERE, a.csv), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["route", "format", "condition", "cooperate", "n"])
        w.writerows(rows)
