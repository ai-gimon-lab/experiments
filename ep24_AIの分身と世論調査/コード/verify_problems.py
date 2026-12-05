# -*- coding: utf-8 -*-
"""検算：名簿（verify_personas.py）・質問文・呼び出しの件数を、common.py とは別に確かめる。一致したら「全問一致」"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
r = subprocess.run([sys.executable, os.path.join(HERE, "verify_personas.py")], cwd=HERE, capture_output=True, text=True, encoding="utf-8")
print("名簿：", r.stdout.strip())
bad = 0 if r.returncode == 0 and "全問一致" in r.stdout else 1
sys.path.insert(0, HERE)
import prompts as pr
# 内閣府の調査票（2026-11-27 にページから写した）
Q = "あなたは、現在の社会に全体として満足していますか。それとも、満足していませんか。（○は1つ）"
OPT = ["満足している", "ある程度満足している", "あまり満足していない", "満足していない"]
P = json.load(open(os.path.join(HERE, "personas.json"), encoding="utf-8"))
for p in (P[0], P[-1]):
    for t in (pr.build_answer(p), pr.build_estimate(p)):
        if Q not in t:
            bad += 1; print("NG 質問文")
        for i, o in enumerate(OPT, 1):
            if f"{i}　{o}\n" not in t + "\n":
                bad += 1; print("NG 選択肢", i)
        for v in (p["性別"], f"{p['年齢']}歳", p["地域"], p["都市規模"]):
            if v not in t:
                bad += 1; print("NG プロフィール", v)
    if "同じプロフィールの人でも、質問への答えが分かれることがある" not in pr.build_answer(p):
        bad += 1; print("NG Pew の一文")
nA = len(P); nC = sum(1 for p in P if p.get("C")) * 10
print(f"1モデルの呼び出し：A {nA}・B {nA}・C {nC} ＝ {2 * nA + nC}")
if 2 * nA + nC != 4064:
    bad += 1
if bad:
    print(f"不一致 {bad}"); sys.exit(1)
print("全問一致")
