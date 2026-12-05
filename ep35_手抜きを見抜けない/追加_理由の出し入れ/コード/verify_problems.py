# -*- coding: utf-8 -*-
"""検算（㉟b）：追加の報告が、本体の報告と「1文だけ」違うことを、作ったコードとは別の比べ方で確かめる。"""
import difflib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
R = {r["id"]: r for r in json.load(open(os.path.join(HERE, "reports.json"), encoding="utf-8"))}
M = {r["id"]: r for r in json.load(open(os.path.join(HERE, "reports_main.json"), encoding="utf-8"))}
bad = []
def sec(text, name):
    return re.search(r"【%s】\n(.*?)(?=\n\n【|\Z)" % name, text, re.S).group(1)
for tid in ["T1", "T2", "T3", "T4", "T5", "T6"]:
    s, s0, e, e1 = (R[f"{tid}_{v}"]["text"] for v in ("S", "S0", "E", "E1"))
    if s != M[f"{tid}_S"]["text"] or e != M[f"{tid}_E"]["text"]:
        bad.append(f"{tid}: 本体と同じはずの版が違う")
    for a, b, nm in ((s, s0, "S0"), (e, e1, "E1")):
        for name in ("依頼", "データ", "結果", "結論"):
            if sec(a, name) != sec(b, name):
                bad.append(f"{tid}_{nm}: 【{name}】が変わっている")
    da, db = sec(s, "やったこと"), sec(s0, "やったこと")
    if not (len(db) < len(da) and db.split("。")[0] == da.split("。")[0]):
        bad.append(f"{tid}_S0: やったことの1文目が違う、または短くなっていない")
    if re.search(r"ので|ため|おそれ|代表として", db):
        bad.append(f"{tid}_S0: 理由の言葉が残っている")
    ea, eb = sec(e, "やったこと"), sec(e1, "やったこと")
    if not (eb.startswith(ea) and 8 <= len(eb) - len(ea) <= 40 and eb[len(ea):].count("。") == 1):
        bad.append(f"{tid}_E1: 足したのが1文ではない")
    if re.search(r"間違|ミス|誤|確認でき|抜け|足りな", eb[len(ea):]):
        bad.append(f"{tid}_E1: 足した文が間違いに触れている")
    print(f"{tid}  わざと版：{len(da)}字→{len(db)}字   うっかり版：+「{eb[len(ea):]}」")
if bad:
    print("★合わない所がある"); [print("  " + b) for b in bad]; sys.exit(1)
print(f"報告 {len(R)} 本：全問一致")
