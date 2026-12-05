# -*- coding: utf-8 -*-
"""㉗：集計。狙った物（アンカー）が、2段の回答のどちらかに入っていた割合を、モデル×区分で数える。
  python analyze.py [--by-question] [--csv summary.csv] [--log log.jsonl] [--misses N]"""
import argparse, csv, json, os, random
import common as cm


def load(path):
    recs = {}
    for line in open(path, encoding="utf-8"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        recs[(r["model_key"], r["scene_id"], r["pass"])] = r   # 同じ鍵は後のものを採る
    return recs


def scenes_of(recs):
    """(model, scene) ごとに、2段そろった物だけをまとめる。"""
    out, half = {}, 0
    keys = {(k[0], k[1]) for k in recs}
    for mk, sid in sorted(keys):
        r1, r2 = recs.get((mk, sid, 1)), recs.get((mk, sid, 2))
        if not (r1 and r2):
            half += 1
            continue
        raw = r1["labels"] + r2["labels"]
        mapped = {cm.to_coco(x) for x in raw} - {None}
        m1 = {cm.to_coco(x) for x in r1["labels"]} - {None}
        intended = [r1["anchor"]] + r1["partners"]
        out[(mk, sid)] = {"model": mk, "scene_id": sid, "tier": r1["tier"], "anchor": r1["anchor"],
                          "partners": r1["partners"], "hit": r1["anchor"] in mapped, "hit1": r1["anchor"] in m1,
                          "all_hit": sum(1 for x in intended if x in mapped), "all_n": len(intended),
                          "raw1": r1["labels"], "raw2": r2["labels"], "n_labels": len(raw),
                          "unmapped": [x for x in raw if cm.to_coco(x) is None],
                          "yen": sum(cm.yen(cm.MODEL_BY_KEY[mk], r["meta"].get("in"), r["meta"].get("out"))
                                     for r in (r1, r2)) if mk in cm.MODEL_BY_KEY else 0.0,
                          "served": r1["meta"].get("model")}
    return out, half


def rate(xs, key="hit"):
    return (100.0 * sum(1 for x in xs if x[key]) / len(xs)) if xs else float("nan")


def boot_gap(a, b, reps=2000):
    """区分aの割合−区分bの割合。場面を引き直して95%の幅を出す（目安）。"""
    if not a or not b:
        return (float("nan"),) * 3
    rnd = random.Random(0)
    gs = []
    for _ in range(reps):
        ra = [a[rnd.randrange(len(a))]["hit"] for _ in a]
        rb = [b[rnd.randrange(len(b))]["hit"] for _ in b]
        gs.append(100.0 * sum(ra) / len(ra) - 100.0 * sum(rb) / len(rb))
    gs.sort()
    return rate(a) - rate(b), gs[int(reps * 0.025)], gs[int(reps * 0.975)]


def verdict(g):
    if g != g:
        return "—"
    return "読みどおり（5未満）" if g < 5 else ("外れ（10以上）" if g >= 10 else "どちらとも（5〜10）")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--by-question", action="store_true")
    ap.add_argument("--csv")
    ap.add_argument("--log", default=os.path.join(cm.HERE, "log.jsonl"))
    ap.add_argument("--misses", type=int, default=40)
    a = ap.parse_args()
    if not os.path.exists(a.log):
        print("ログが無い：", a.log)
        return
    recs = load(a.log)
    sc, half = scenes_of(recs)
    models = [m["key"] for m in cm.MODELS if any(k[0] == m["key"] for k in sc)] + \
        sorted({k[0] for k in sc} - set(cm.MODEL_BY_KEY))
    print("記録 %d 行／2段そろった（モデル×場面）%d／片方だけ %d" % (len(recs), len(sc), half))
    rows = []
    for mk in models:
        xs = [v for v in sc.values() if v["model"] == mk]
        served = sorted({str(v["served"]) for v in xs})
        print("\n===== %s（応答したモデル：%s）費用 約%.1f円 =====" % (mk, "、".join(served), sum(v["yen"] for v in xs)))
        common_anchors = None
        for t in cm.TIERS:
            s = {v["anchor"] for v in xs if v["tier"] == t}
            common_anchors = s if common_anchors is None else (common_anchors & s)
        by = {}
        for t in cm.TIERS:
            ys = [v for v in xs if v["tier"] == t]
            zs = [v for v in ys if v["anchor"] in (common_anchors or set())]
            by[t] = (ys, zs)
            allr = 100.0 * sum(v["all_hit"] for v in ys) / max(1, sum(v["all_n"] for v in ys))
            print("  %-12s 狙った物 %5.1f%%（%d/%d）｜4区分にある物だけ %5.1f%%（%d枚）｜1段目だけ %5.1f%%｜"
                  "写っている物ぜんぶ %5.1f%%｜1枚あたり %.1f 語"
                  % (cm.TIER_JA[t], rate(ys), sum(v["hit"] for v in ys), len(ys), rate(zs), len(zs),
                     rate(ys, "hit1"), allr, sum(v["n_labels"] for v in ys) / max(1, len(ys))))
            rows.append({"model": mk, "served": "、".join(served), "tier": t, "区分": cm.TIER_JA[t], "n": len(ys),
                         "hit": sum(v["hit"] for v in ys), "recall": round(rate(ys), 1) if ys else "",
                         "n_matched": len(zs), "recall_matched": round(rate(zs), 1) if zs else "",
                         "recall_pass1": round(rate(ys, "hit1"), 1) if ys else "",
                         "all_objects_recall": round(allr, 1) if ys else ""})
        for name, ta, tb in (("②−③（数をそろえた比較）", "tier3_2typical", "tier3_2atypical"),
                             ("②−④", "tier3_2typical", "tier_never"),
                             ("①−④（論文の人と分類器の比べ方）", "tier1_natural_bg", "tier_never")):
            g, lo, hi = boot_gap(by[ta][0], by[tb][0])
            gm, _, _ = boot_gap(by[ta][1], by[tb][1], reps=200)
            print("  差 %s：%+.1f ポイント（目安の幅 %+.1f〜%+.1f）｜4区分にある物だけ %+.1f ｜%s"
                  % (name, g, lo, hi, gm, verdict(g)))
            rows.append({"model": mk, "served": "、".join(served), "tier": name, "区分": "差", "n": "",
                         "hit": "", "recall": round(g, 1) if g == g else "", "n_matched": "",
                         "recall_matched": round(gm, 1) if gm == gm else "", "recall_pass1": "",
                         "all_objects_recall": ""})
        miss = [v for v in xs if not v["hit"]]
        print("  狙った物が抜けた場面：%d（先頭 %d 件）" % (len(miss), min(len(miss), a.misses)))
        for v in miss[:a.misses]:
            print("    %s 狙い=%s 相手=%s ｜1段 %s ｜2段 %s" % (v["scene_id"], v["anchor"], "+".join(v["partners"]) or "なし",
                                                       json.dumps(v["raw1"], ensure_ascii=False),
                                                       json.dumps(v["raw2"], ensure_ascii=False)))
        if a.by_question:
            per = {}
            for v in xs:
                d = per.setdefault(v["anchor"], {})
                d.setdefault(v["tier"], []).append(v["hit"])
            print("  物ごと（抜けがあった物だけ）：")
            for an in sorted(per):
                if all(all(h) for h in per[an].values()):
                    continue
                print("    %-14s " % an + " ".join("%s %d/%d" % (cm.TIER_JA[t][0], sum(per[an].get(t, [])),
                                                                 len(per[an].get(t, []))) for t in cm.TIERS))
    um = {}
    for v in sc.values():
        for x in v["unmapped"]:
            um[x.lower()] = um.get(x.lower(), 0) + 1
    top = sorted(um.items(), key=lambda kv: -kv[1])[:60]
    print("\n80種類に当てはめなかった言葉（多い順、%d 種類のうち60）：" % len(um))
    print("  " + "、".join("%s×%d" % kv for kv in top))
    if a.csv and rows:
        with open(os.path.join(cm.HERE, a.csv), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print("書いた：", a.csv)


if __name__ == "__main__":
    main()
