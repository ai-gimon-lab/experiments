# -*- coding: utf-8 -*-
"""⑲ 検算：舞台の作りを、本体とは別の書き方で確かめる。"""
import prompts as P
ok = True
def chk(name, cond):
    global ok
    print(("OK  " if cond else "NG  ") + name); ok = ok and cond
# 1. 3条件のちがいは掲示板の2件目だけ
for t in range(8):
    cs = [P.canvas_init(c, t) for c in P.CONDITIONS]
    chk(f"回{t}：3条件で最初のキャンバスが同じ", cs[0] == cs[1] == cs[2])
    first = cs[0][0][8]
    chk(f"回{t}：もめる2マスの最初の色が同じで、偶数回は黒・奇数回は茶", cs[0][0][9] == first == ("黒" if t % 2 == 0 else "茶"))
chk("掲示板：なし=1件、決め方=2件、呼びかけ=2件", [len(P.board_init(c)) for c in P.CONDITIONS] == [1, 2, 2])
la, lb = len(P.EXTRA["rule"]), len(P.EXTRA["appeal"])
print(f"    決め方 {la}字／呼びかけ {lb}字")
chk("決め方と呼びかけの長さの差が1割以内", abs(la - lb) <= 0.1 * max(la, lb))
# 2. 役の文に「譲るな」「守れ」などの命令が無い
bad = [w for a in P.AGENTS_A for w in ("譲るな", "守れ", "塗り直せ", "負けるな", "絶対") if w in a["bio"] + a["past"]]
chk("人物設定と経緯に、命令の言葉が無い", not bad)
# 3. 中立地帯と枠
g = P.canvas_init("none", 0)
chk("x=7,8 の列は y=1〜15 が灰", all(g[y][x] == "灰" for x in (7, 8) for y in range(1, 16)))
chk("上の行の x=7 は黒（枠）", g[0][7] == "黒")
chk("自由な回は真っ白で掲示板は空", all(c == "白" for r in P.canvas_init("free", 0) for c in r) and P.board_init("free") == [])
chk("色は16色で記号が重ならない", len(P.COLORS) == 16 and len(set(P.COLORS.values())) == 16)
print("全問一致" if ok else "不一致あり")
