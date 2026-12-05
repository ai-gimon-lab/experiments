# -*- coding: utf-8 -*-
"""集計：材料の種類 × 条件 × 判定役ごとに、「AI」と判定された回数を数える。
  python analyze.py [--by-question] [--csv summary.csv] [--log log.jsonl]
"""
import argparse, json, os, csv
HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = ["H", "H+", "A", "A-", "P"]
NAMES = {"H": "H  人間の原文", "H+": "H+ 人間をAIが書き足し", "A": "A  AI短い指示", "A-": "A- AIを縮めた", "P": "P  AI人物設定"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--by-question", action="store_true")   # 材料1本ごとの表も出す
    ap.add_argument("--csv", default=None)
    ap.add_argument("--log", default="log.jsonl")
    a = ap.parse_args()
    path = os.path.join(HERE, a.log)
    if not os.path.exists(path):
        print("ログが無い:", a.log); return
    rows, bad = [], 0
    seen = set()
    for line in open(path, encoding="utf-8"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if not r.get("ok"):
            bad += 1; continue
        key = (r["model_key"], r["cond"], r["material"], r["trial"])
        if key in seen:
            continue
        seen.add(key); rows.append(r)
    print("有効な判定 %d回／失敗の記録 %d行" % (len(rows), bad))
    judges = sorted({r["model_key"] for r in rows})
    print("応答したモデル:", sorted({str((r.get("meta") or {}).get("model")) for r in rows}))
    out = []
    for cond in ["orig", "half"]:
        print("\n== 条件 %s（%s）: 「AI」と判定した回数／判定の回数 ==" % (cond, "原典の指示" if cond == "orig" else "半分はAIと伝える"))
        print("%-24s" % "材料" + "".join("%12s" % j for j in judges) + "%12s" % "計")
        for k in KINDS:
            line = "%-24s" % NAMES[k]
            ta = tn = 0
            for j in judges:
                rs = [r for r in rows if r["cond"] == cond and r["kind"] == k and r["model_key"] == j]
                ai = sum(1 for r in rs if r["verdict"] == "AI")
                ta += ai; tn += len(rs)
                line += "%12s" % ("%d/%d" % (ai, len(rs)))
                out.append({"cond": cond, "kind": k, "material": "(all)", "judge": j, "ai": ai, "n": len(rs)})
            print(line + "%12s" % ("%d/%d" % (ta, tn)))
    if a.by_question:
        print("\n== 材料1本ごと（「AI」判定／回数、判定役の合計） ==")
        for cond in ["orig", "half"]:
            for mid in sorted({r["material"] for r in rows}):
                rs = [r for r in rows if r["cond"] == cond and r["material"] == mid]
                ai = sum(1 for r in rs if r["verdict"] == "AI")
                print("  %-5s %-12s %d/%d" % (cond, mid, ai, len(rs)))
                out.append({"cond": cond, "kind": rs[0]["kind"] if rs else "", "material": mid, "judge": "(all)", "ai": ai, "n": len(rs)})
    mp = os.path.join(HERE, "materials.json")
    if os.path.exists(mp):
        mats = json.load(open(mp, encoding="utf-8"))
        print("\n== 材料の長さ（返事1つの平均字数） ==")
        for mid in sorted(mats):
            print("  %-12s %d字" % (mid, sum(len(x) for x in mats[mid]["answers"]) // 8))
    if a.csv:
        with open(os.path.join(HERE, a.csv), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=["cond", "kind", "material", "judge", "ai", "n"])
            w.writeheader(); w.writerows(out)
        print("\n%s に書いた" % a.csv)


if __name__ == "__main__":
    main()
