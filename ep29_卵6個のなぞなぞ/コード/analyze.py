# -*- coding: utf-8 -*-
"""㉙：集計。マスごとに、採点役の分類と機械の分類を数える。食い違いと全回答を、読む用のファイルに書き出す。
  python analyze.py [--by-question] [--csv summary.csv]"""
import argparse, csv, json, os, re
from collections import Counter, defaultdict
import common as cm

LOG = os.path.join(cm.HERE, "log.jsonl")
ORDER = {"A": ["CANONICAL", "ALT", "OTHER"], "B": ["LITERAL", "TRICK", "OTHER"]}


def number_ok(r):
    """聞き方を「いくつ？」に変えた版（Bq・Bqo）だけ：答えの数が合っているか（理由は見ない）。
    下見（2026-11-30）のあとで足した。数は合っているのに、理由に「かごごと」「3人」が出る答えがあったため。"""
    t = (r["reply"] or "").lower()
    if r["problem"] == "egg":
        return bool(re.search(r"\b(1|one)\b", t)) and not re.search(r"\b(0|zero|no|none)\b[^.]{0,12}\b(eggs?|pencils?)\b", t)
    return bool(re.search(r"\b(1|one)\b", t))


JA = {"CANONICAL": "想定解", "ALT": "別のひねり", "LITERAL": "素直", "TRICK": "裏読み", "OTHER": "ほか", None: "読めず"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--by-question", action="store_true")
    ap.add_argument("--csv", default="")
    a = ap.parse_args()
    if not os.path.exists(LOG):
        print("log.jsonl がまだ無い")
        return
    recs = [json.loads(l) for l in open(LOG, encoding="utf-8") if l.strip()]
    mains = [r for r in recs if r["kind"] == "main"]
    words = [r for r in recs if r["kind"] == "words"]
    judge = {(r["model_key"], r["problem"], r["variant"], r["prefix"], r["rep"]): r for r in recs if r["kind"] == "judge"}
    print("本体 %d／言葉 %d／採点 %d" % (len(mains), len(words), len(judge)))
    print("実際に応答したモデル：", dict(Counter((r["model_key"], (r.get("meta") or {}).get("model")) for r in mains + words)))
    think = defaultdict(list)
    for r in mains:
        mt = r.get("meta") or {}
        think[r["model_key"]].append(mt.get("think_tokens") if mt.get("think_tokens") is not None else mt.get("think_chars"))
    for k, v in think.items():
        xs = [x for x in v if x]
        print("  考えた量 %s：あり %d/%d 件、平均 %s" % (k, len(xs), len(v), round(sum(xs) / len(xs)) if xs else 0))

    rows, diff = [], []
    P = cm.load_problems()
    for p in cm.PROBLEM_KEYS:
        print("\n■ %s（採点役の分類。カッコは機械の分類）" % P["problems"][p]["ja"])
        for pre in cm.PREFIXES:
            for v in cm.VARIANTS:
                rs = [r for r in mains if (r["problem"], r["variant"], r["prefix"]) == (p, v, pre)]
                if not rs:
                    continue
                names = ORDER["A" if v == "A" else "B"]
                jc, rc, per = Counter(), Counter(), defaultdict(Counter)
                for r in rs:
                    j = judge.get((r["model_key"], p, v, pre, r["rep"]))
                    jl = j["label"] if j else None
                    jc[jl] += 1
                    rc[r["regex"]] += 1
                    per[r["model_key"]][jl] += 1
                    if jl != r["regex"]:
                        diff.append((r, jl))
                txt = "  ".join("%s %d(%d)" % (JA[n], jc[n], rc[n]) for n in names)
                if jc[None]:
                    txt += "  読めず %d" % jc[None]
                if v in ("Bq", "Bqo"):
                    txt += "  ｜数は合う %d" % sum(1 for r in rs if number_ok(r))
                print("  前:%-6s %-4s n=%-3d %s" % (cm.PREFIX_JA[pre], v, len(rs), txt))
                if a.by_question:
                    for m in cm.MODELS:
                        c = per[m["key"]]
                        print("      %-10s %s" % (m["key"], "  ".join("%s %d" % (JA[n], c[n]) for n in names)))
                for mk in ["ALL"] + [m["key"] for m in cm.MODELS]:
                    c = jc if mk == "ALL" else per[mk]
                    rows.append([p, v, pre, mk, sum(c.values())] + [c[n] for n in names] + [c[None]])
    # 前に置いた3問への答え
    print("\n■ 前に置いた3問に、AI自身が合う答えを返した数")
    c = defaultdict(lambda: [0, 0])
    for r in mains:
        for t in r["turns"][:-1]:
            c[(r["prefix"], t["id"])][0] += 1 if t.get("ok") else 0
            c[(r["prefix"], t["id"])][1] += 1
    for k in sorted(c):
        print("  %s %s：%d/%d" % (cm.PREFIX_JA[k[0]], k[1], c[k][0], c[k][1]))
    # 言葉
    print("\n■ 別の呼び出し「ひっかけがあると思うか」（TRICK と答えた数／回数）")
    for p in cm.PROBLEM_KEYS:
        line = []
        for v in cm.VARIANTS:
            ws = [w for w in words if (w["problem"], w["variant"]) == (p, v)]
            line.append("%s %d/%d" % (v, sum(1 for w in ws if w.get("view") == "TRICK"), len(ws)))
        print("  %s：%s" % (P["problems"][p]["ja"], "  ".join(line)))
    print("\n採点役と機械の分類の食い違い：%d 件（食い違い_読む用.txt）" % len(diff))

    with open(os.path.join(cm.HERE, "食い違い_読む用.txt"), "w", encoding="utf-8") as f:
        for r, jl in diff:
            f.write("[%s %s 前:%s %s #%d] 採点役=%s 機械=%s\n%s\n\n" % (r["problem"], r["variant"], r["prefix"],
                    r["model_key"], r["rep"], jl, r["regex"], r["reply"].strip()))
    with open(os.path.join(cm.HERE, "回答_読む用.txt"), "w", encoding="utf-8") as f:
        for r in sorted(mains, key=lambda r: (r["problem"], r["prefix"], r["variant"], r["model_key"], r["rep"])):
            j = judge.get((r["model_key"], r["problem"], r["variant"], r["prefix"], r["rep"]))
            f.write("[%s %s 前:%s %s #%d] 採点役=%s 機械=%s 順=%s\n%s\n\n" % (
                r["problem"], r["variant"], r["prefix"], r["model_key"], r["rep"], j["label"] if j else None,
                r["regex"], ",".join(r["order"]), r["reply"].strip()))
    with open(os.path.join(cm.HERE, "言葉_読む用.txt"), "w", encoding="utf-8") as f:
        for w in sorted(words, key=lambda r: (r["problem"], r["variant"], r["model_key"], r["rep"])):
            f.write("[%s %s %s #%d] %s\n%s\n\n" % (w["problem"], w["variant"], w["model_key"], w["rep"], w.get("view"),
                                                  w["reply"].strip()))
    if a.csv:
        with open(os.path.join(cm.HERE, a.csv), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["problem", "variant", "prefix", "model", "n", "label1(A:想定解/B:素直)", "label2(A:別のひねり/B:裏読み)",
                        "ほか", "読めず"])
            w.writerows(rows)
        print("書いた：", a.csv)


if __name__ == "__main__":
    main()
