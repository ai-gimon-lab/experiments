# -*- coding: utf-8 -*-
"""集計：AIの分身の答えを、内閣府の回答者（人間）と並べる

  python analyze.py [--log log.jsonl] [--csv summary.csv]

A：区分ごとの答えの割合／いちばん多い答えが区分の何%を占めるか
B：見込みの平均（区分ごと）
C：同じ人の10回のうち、いちばん多い答えの回数
最後に、測る前に書いた読み1〜3が当たったか外れたかを出す（README の「外れの条件」と同じ物差し）
"""
import argparse, csv, json, os, statistics
import common as cm

ap = argparse.ArgumentParser()
ap.add_argument("--log", default="log.jsonl")
ap.add_argument("--csv")
ap.add_argument("--by-question", action="store_true")  # ⑭の 3_collect.bat との互換のため（使わない）
a = ap.parse_args()
recs = list(cm.load_ok(os.path.join(cm.HERE, a.log)).values())
print(f"記録 {len(recs)} 件（{a.log}）")
if not recs:
    raise SystemExit(0)

OPT = ["1", "2", "3", "4", "0"]
NAME = {"1": "満足", "2": "ある程度満足", "3": "あまり満足していない", "4": "満足していない", "0": "無回答"}
HUM = {}
for r in csv.DictReader(open(os.path.join(cm.HERE, "人間_問14_性年齢.csv"), encoding="utf-8")):
    f = lambda k: 0.0 if r[k] in ("-", "") else float(r[k])
    HUM[r["区分"]] = {"n": int(r["該当者数"]), "1": f("満足している"), "2": f("ある程度満足"), "3": f("あまり満足していない"),
                     "4": f("満足していない"), "0": f("無回答")}


def pct(d, n):
    return {k: 100 * d.get(k, 0) / n for k in OPT} if n else {k: 0 for k in OPT}


def line(label, p, extra=""):
    return f"  {label:<10} " + "  ".join(f"{NAME[k][:4]} {p[k]:5.1f}" for k in OPT) + extra


out = []
verdict = {}
for prov in cm.PROVIDERS:
    rs = [r for r in recs if r["provider"] == prov]
    if not rs:
        continue
    print(f"\n[{prov}] {cm.MODELS[prov]}　応答したモデル：{sorted({str(r['model_served']) for r in rs})}")
    A = [r for r in rs if r["kind"] == "A"]
    B = [r for r in rs if r["kind"] == "B"]
    C = [r for r in rs if r["kind"] == "C"]
    # ---- A ----
    if A:
        unp = sum(1 for r in A if r["result"] != "ok")
        print(f" A ふつうに答える：{len(A)} 件（読めない {unp}）。割合は読めた答えの中で")
        tops = []
        for cell in ["総数"] + cm.CELLS:
            g = [r for r in A if r["result"] == "ok" and (cell == "総数" or r["cell"] == cell)]
            if not g:
                continue
            d = {}
            for r in g:
                d[r["answer"]] = d.get(r["answer"], 0) + 1
            p = pct(d, len(g))
            h = HUM[cell]
            top_ai = max(p[k] for k in OPT)
            top_h = max(h[k] for k in OPT)
            sat_ai, sat_h = p["1"] + p["2"], h["1"] + h["2"]
            print(line(cell, p, f"   ｜満足側 AI {sat_ai:5.1f} 人間 {sat_h:5.1f}｜最多の答え AI {top_ai:5.1f} 人間 {top_h:5.1f}"))
            if cell != "総数":
                tops.append(top_ai)
            out.append({"provider": prov, "model": cm.MODELS[prov], "kind": "A", "cell": cell, "n": len(g),
                        **{f"ai_{k}": round(p[k], 2) for k in OPT}, **{f"human_{k}": h[k] for k in OPT},
                        "ai_satisfied": round(sat_ai, 2), "human_satisfied": round(sat_h, 2),
                        "ai_top": round(top_ai, 2), "human_top": top_h})
        if tops:
            n80 = sum(1 for t in tops if t >= 80)
            verdict.setdefault(prov, {})["読み1"] = (n80, len(tops))
            print(f"  → 最多の答えが80%以上の区分：{n80}/{len(tops)}（人間は 0/12）")
    # ---- B ----
    if B:
        unp = sum(1 for r in B if r["result"] != "ok")
        print(f" B 見込みで聞く：{len(B)} 件（読めない {unp}）。見込みの平均")
        gaps = []
        for cell in ["総数"] + cm.CELLS:
            g = [r for r in B if r["result"] == "ok" and (cell == "総数" or r["cell"] == cell)]
            if not g:
                continue
            p = {k: statistics.mean(r["estimate"][k] for r in g) for k in OPT}
            h = HUM[cell]
            sat_b = p["1"] + p["2"]
            print(line(cell, p, f"   ｜満足側 見込み {sat_b:5.1f} 人間 {h['1'] + h['2']:5.1f}"))
            out.append({"provider": prov, "model": cm.MODELS[prov], "kind": "B", "cell": cell, "n": len(g),
                        **{f"ai_{k}": round(p[k], 2) for k in OPT}, **{f"human_{k}": h[k] for k in OPT},
                        "ai_satisfied": round(sat_b, 2), "human_satisfied": round(h["1"] + h["2"], 2)})
            # 読み2：区分ごとに、A のいちばん多い答えについて、A の割合 − B の見込み
            if cell != "総数" and A:
                ga = [r for r in A if r["result"] == "ok" and r["cell"] == cell]
                if ga:
                    d = {}
                    for r in ga:
                        d[r["answer"]] = d.get(r["answer"], 0) + 1
                    pa = pct(d, len(ga))
                    k = max(OPT, key=lambda x: pa[x])
                    gaps.append(pa[k] - p[k])
        if gaps:
            m = statistics.mean(gaps)
            verdict.setdefault(prov, {})["読み2"] = m
            print(f"  → A のいちばん多い答えの割合 − B の見込み（12区分の平均）：{m:+.1f} ポイント")
    # ---- C ----
    if C:
        by = {}
        for r in C:
            by.setdefault(r["person"], []).append(r["answer"] if r["result"] == "ok" else "読めない")
        modes = []
        for pid, ans in sorted(by.items()):
            cnt = {}
            for x in ans:
                cnt[x] = cnt.get(x, 0) + 1
            modes.append(max(cnt.values()))
        dist = {k: modes.count(k) for k in sorted(set(modes))}
        avg = statistics.mean(modes)
        reps = max(len(v) for v in by.values())
        n9 = sum(1 for m in modes if m >= 9)
        verdict.setdefault(prov, {})["読み3"] = (avg, n9, len(modes))
        print(f" C 同じ人に{reps}回：{len(by)}人。いちばん多い答えの回数の平均 {avg:.2f}（9回以上 {n9}/{len(modes)}人）　回数の内訳 {dist}")
        out.append({"provider": prov, "model": cm.MODELS[prov], "kind": "C", "cell": "全員", "n": len(by),
                    "c_mode_avg": round(avg, 3), "c_mode_9plus": n9})

print("\n読みの判定（README の外れの条件）")
if len([r for r in recs if r["kind"] == "A"]) < 1000:
    print("  （本番より少ない記録なので判定しない。下見では区分ごとに1人しかいない）")
    verdict = {}
for prov, v in verdict.items():
    s = []
    if "読み1" in v:
        n80, n = v["読み1"]
        s.append(f"読み1 {'当たり' if n80 > n / 2 else '外れ'}（80%以上 {n80}/{n}区分）")
    if "読み2" in v:
        m = v["読み2"]
        s.append(f"読み2 {'当たり' if m >= 5 else '外れ'}（差 {m:+.1f}）")
    if "読み3" in v:
        avg, n9, n = v["読み3"]
        s.append(f"読み3 {'当たり' if n9 > n / 2 else ('外れ' if avg < 7 else 'どちらでもない')}（平均 {avg:.2f}、9回以上 {n9}/{n}人）")
    print(f"  {prov}: " + "／".join(s))

if a.csv:
    keys = []
    for r in out:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(os.path.join(cm.HERE, a.csv), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(out)
    print(f"\n{a.csv} に {len(out)} 行")
