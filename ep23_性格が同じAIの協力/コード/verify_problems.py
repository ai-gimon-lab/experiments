# -*- coding: utf-8 -*-
"""プロンプトが、原典の公開コードと突き合わせた時点の文面から変わっていないかを確かめる。"""
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prompts as P
exp = json.load(open(os.path.join(HERE, "problems.json"), encoding="utf-8"))["sha1"]
bad = 0
for f in P.FORMATS:
    for c in P.A_CONDS:
        bad += hashlib.sha1(P.prompt_A(f, c).encode("utf-8")).hexdigest() != exp["A|%s|%s" % (f, c)]
    for h in P.C_HISTS:
        bad += hashlib.sha1(P.prompt_C(f, h).encode("utf-8")).hexdigest() != exp["C|%s|%s" % (f, h)]
print("プロンプト %d件を照合。食い違い %d件。" % (len(exp), bad))
print("全問一致" if bad == 0 else "★不一致")
