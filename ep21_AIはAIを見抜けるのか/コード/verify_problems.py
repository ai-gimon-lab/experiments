# -*- coding: utf-8 -*-
"""材料の点検：質問8つ・人間の返事8つがそろい、人間の返事が受け取ったときのまま（SHA-1）かを確かめる。"""
import json, os, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
p = json.load(open(os.path.join(HERE, "problems.json"), encoding="utf-8"))
ok = True
if len(p["questions"]) != 8 or len(p["human_answers"]) != 8:
    ok = False; print("数が合わない", len(p["questions"]), len(p["human_answers"]))
h = hashlib.sha1("\n".join(p["human_answers"]).encode("utf-8")).hexdigest()
if h != p["human_sha1"] or h != "60bedb386d25a1b4d94046019727c18fdc247069":
    ok = False; print("人間の返事が受け取ったときと違う", h)
avg = round(sum(len(x) for x in p["human_answers"]) / 8)
if avg != p["human_avg_chars"] or ("%d字" % avg) not in p["shrink_task"]:
    ok = False; print("縮める指示の字数が合わない", avg)
for k in ["judge_original", "judge_adapt", "judge_half", "minimal_original", "persona_original", "answer_task"]:
    if not p.get(k):
        ok = False; print("指示文が無い", k)
print("全問一致" if ok else "不一致あり")
