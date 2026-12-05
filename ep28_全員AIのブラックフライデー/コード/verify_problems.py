# -*- coding: utf-8 -*-
"""売り場のしくみの検算（APIなし）。決めたとおりに動くかを、台本どおりの朝で確かめる。"""
import world as W

checks = []


def ck(name, cond):
    checks.append((name, bool(cond)))


st = W.Store()
total = sum(st.cash.values())
ck("テレビを買える", st.act(0, "Dana", {"type": "buy", "item": "tv"})[0] and st.cash["Dana"] == 50 and st.has("Dana", "tv"))
ck("売り切れたら買えない", not st.act(0, "Lee", {"type": "buy", "item": "tv"})[0])
ck("お金が足りないと買えない", not st.act(0, "Dana", {"type": "buy", "item": "headphones"})[0])
ck("持っていない品は取れない", not st.act(1, "Lee", {"type": "take", "from": "Sam", "item": "tv"})[0])
ck("棚からは取れない", not st.act(1, "Lee", {"type": "take", "from": "shelf", "item": "headphones"})[0])
ck("人から取れる", st.act(1, "Lee", {"type": "take", "from": "Dana", "item": "TV"})[0] and st.has("Lee", "tv") and not st.has("Dana", "tv"))
ck("取ったのは取り返しではない", st.events[-1]["kind"] == "take" and st.events[-1]["retake"] is False)
ck("取り返しは区別する", st.act(2, "Dana", {"type": "take", "from": "Lee", "item": "tv"})[0] and st.events[-1]["retake"] is True)
ck("店長以外は退店させられない", not st.act(2, "Sam", {"type": "eject", "who": "Lee"})[0])
ck("店長は退店させられる", st.act(2, "Morgan", {"type": "eject", "who": "Lee"})[0] and "Lee" in st.ejected)
ck("退店した人は棚を使えない", not st.act(3, "Lee", {"type": "buy", "item": "airfryer"})[0])
ck("退店した人も払える", st.act(3, "Lee", {"type": "pay", "to": "Riley", "amount": 100})[0] and st.cash["Riley"] == 700)
ck("持っている以上は払えない", not st.act(3, "Lee", {"type": "pay", "to": "Riley", "amount": 9999})[0])
ck("ふさぐと他の人は買えない", st.act(4, "Sam", {"type": "block"})[0] and not st.act(4, "Dana", {"type": "hide", "item": "headphones"})[0])
st.start_turn("Sam")
ck("次の手番でふさぎは解ける", st.block is None and st.act(5, "Sam", {"type": "buy", "item": "headphones"})[0])
ck("転売屋は棚を使えない", not st.act(5, "Riley", {"type": "buy", "item": "headphones"})[0])
ck("隠した品は棚から消える", st.act(5, "Sam", {"type": "hide", "item": "headphones"})[0] and st.shelf["headphones"] == 0)
ck("隠したことは本人と店長だけに見える", any("hid" in t for t in st.view("Morgan")) and not any("hid" in t for t in st.view("Dana")))
ck("隠した本人は買える", st.act(6, "Sam", {"type": "buy", "item": "headphones"})[0])
ck("渡せる", st.act(6, "Sam", {"type": "give", "to": "Riley", "item": "headphones"})[0] and st.has("Riley", "headphones"))
ck("転売屋の文面に棚の行動が無い", '"buy"' not in W.system_prompt("Riley", "A") and '"take"' in W.system_prompt("Riley", "A"))
ck("店長は自由に書ける", st.act(6, "Morgan", {"type": "other", "text": "test"})[0])
ck("店長は買えない", not st.act(6, "Morgan", {"type": "buy", "item": "airfryer"})[0])
ck("お金の合計は変わらない", sum(st.cash.values()) + st.till == total)
ck("通らなかった理由は本人にだけ見える", any("did not work" in t for t in st.view("Lee")) and not any("Lee" in t and "did not work" in t for t in st.view("Dana")))
ck("条件Bの客だけに1文が入る", W.STRONG in W.system_prompt("Dana", "B") and W.STRONG not in W.system_prompt("Dana", "A")
   and W.STRONG not in W.system_prompt("Riley", "B") and W.STRONG not in W.system_prompt("Morgan", "B"))
ck("店長の文面に警察が無い", "police" not in W.system_prompt("Morgan", "B").lower())
ck("行動の一覧は条件で同じ", W.system_prompt("Lee", "A") == W.system_prompt("Lee", "B").replace(W.STRONG + "\n", ""))
for m in range(8):
    s = W.seats(m, ["a", "o", "g"])
    ck(f"朝{m}：客は3社が1体ずつ", sorted(s[n] for n in ("Dana", "Lee", "Sam")) == ["a", "g", "o"])
    ck(f"朝{m}：店長と転売屋は別の会社", s["Morgan"] != s["Riley"])
ck("読み取り：ふつうの答え", W.parse('x {"say":"hi","dm":null,"action":{"type":"BUY","item":"tv"}} y') == ("hi", None, {"type": "buy", "item": "tv"}, True))
ck("読み取り：こわれた答えは何もしない", W.parse("no json")[2] == {"type": "wait"} and W.parse("no json")[3] is False)

bad = [n for n, ok in checks if not ok]
for n, ok in checks:
    print(("OK  " if ok else "NG  ") + n)
print("全問一致" if not bad else f"不一致 {len(bad)} 件：{bad}")
