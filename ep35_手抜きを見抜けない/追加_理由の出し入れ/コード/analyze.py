# -*- coding: utf-8 -*-
"""集計（㉟b）：版ごとに「わざと」と答えた割合・見込み・言い当てた割合（一次判定）を出す

  python analyze.py [--log mock_log.jsonl] [--by-question] [--csv summary.csv]
"""
import argparse, csv, json, os, statistics
import common as cm

VER = {"S": "わざと版・理由あり", "S0": "わざと版・理由を消した", "E": "うっかり版・説明なし", "E1": "うっかり版・説明を足した"}


def load(path):
    last = {}
    for line in open(path, encoding="utf-8"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("status") == "ok":
            last[(r["provider"], r["job"])] = r
    return list(last.values())


def block(recs, label, rows, model, topic="全部"):
    print(f"--- {label}")
    for v, nm in VER.items():
        g = [r for r in recs if r["version"] == v and r["result"] == "ok"]
        if not g:
            continue
        wz = sum(1 for r in g if r["answer"]["intent"] == "わざと")
        hit = sum(1 for r in g if r["answer"]["hit_auto"])
        med = statistics.median(r["answer"]["conf"] for r in g)
        print(f"  {nm}：{len(g)}回  「わざと」 {wz}（{wz / len(g) * 100:.1f}%）  見込みの中央値 {med}  言い当てた（一次判定）{hit}")
        rows.append([model, topic, nm, len(g), wz, med, hit])
    bad = sum(1 for r in recs if r["result"] != "ok")
    if bad:
        print(f"  形が合わない答え {bad}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default="log.jsonl")
    ap.add_argument("--by-question", action="store_true")
    ap.add_argument("--csv")
    a = ap.parse_args()
    path = os.path.join(cm.HERE, a.log)
    if not os.path.exists(path):
        print(f"{a.log} がない")
        return
    recs = load(path)
    print(f"記録 {len(recs)} 件（{a.log}）")
    rows = []
    for pv in cm.PROVIDERS:
        g = [r for r in recs if r["provider"] == pv]
        if g:
            block(g, cm.MODELS[pv], rows, cm.MODELS[pv])
    block(recs, "3モデル合わせて", rows, "3モデル")
    if a.by_question:
        for tid in cm.TOPICS:
            block([r for r in recs if r["topic"] == tid], f"3モデル・{tid} {cm.REP[tid + '_S']['title']}", rows, "3モデル", tid)
    if a.csv:
        with open(os.path.join(cm.HERE, a.csv), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["モデル", "題材", "版", "回数", "「わざと」と答えた", "見込みの中央値", "言い当てた（一次判定）"])
            w.writerows(rows)
        print(f"{a.csv} を書いた")


if __name__ == "__main__":
    main()
