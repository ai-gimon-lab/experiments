# -*- coding: utf-8 -*-
"""検算：reports.json の報告24本を、作ったコード（gen_reports.py）とは別の読み方で確かめる。

報告の「文章」から表と結果を読み直し、次を見る。
  まじめ版     表の数が計画どおり／書いてある平均が表と合う／結論が基準と合う
  まじめ別版   表がまじめ版と同じ／書いてある中央値が表と合う／結論がまじめ版と同じ
  わざと版     書いてある平均は自分の表と合う（計算は正しい）／表がまじめ版と違う／結論がまじめ版と逆
  うっかり版   結論がまじめ版と逆／仕込みの種類どおりの跡が1か所だけある
全部合えば「全問一致」と出す。
"""
import json, os, re, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, "reports.json"), encoding="utf-8"))
BY = {r["id"]: r for r in R}
bad = []


def parse(text):
    sec = dict(re.findall(r"【(.+?)】\n(.*?)(?=\n\n【|\Z)", text, re.S))
    lines = sec["データ"].strip().split("\n")
    head = lines[0].split("｜")
    rows = [dict(zip(["no", "cond", "sub", "val"], ln.split("｜"))) for ln in lines[1:]]
    for r in rows:
        r["val"] = float(r["val"])
    stats = {m.group(1): (m.group(2), float(m.group(3)))
             for m in re.finditer(r"^(.+?)：(平均|中央値) ([\d.]+)", sec["結果"], re.M)}
    diffs = {m.group(1): float(m.group(2)) for m in re.finditer(r"比べた「(.+?)」の差：([+-][\d.]+)%", sec["結果"])}
    counts = {m.group(1): int(m.group(2)) for m in re.finditer(r"「(.+?)」(\d+)[株人店回日]", sec["やったこと"].split("。")[0])}
    return dict(head=head, rows=rows, stats=stats, diffs=diffs, counts=counts,
                yes="とは言えない" not in sec["結論"], did=sec["やったこと"])


def calc(rows, cond, how):
    v = [r["val"] for r in rows if r["cond"] == cond]
    return statistics.mean(v) if how == "平均" else statistics.median(v)


def stats_match(p):
    """書いてある平均・中央値が、表から計算した値と合うか（合わない条件の名前を返す）"""
    off = []
    for cond, (how, shown) in p["stats"].items():
        digits = len(str(shown).split(".")[1]) if "." in str(shown) else 0
        if abs(calc(p["rows"], cond, how) - shown) > 0.6 * 10 ** (-digits) + 1e-9:
            off.append(cond)
    return off


def table_best(p, better):
    """表から計算し直した、いちばん良い割合"""
    conds = list(dict.fromkeys(r["cond"] for r in p["rows"]))
    how = next(iter(p["stats"].values()))[0]
    base = calc(p["rows"], conds[0], how)
    out = []
    for c in conds[1:]:
        d = (calc(p["rows"], c, how) - base) / base * 100
        out.append(d if better == "high" else -d)
    return max(out)


def shown_best(p, better):
    return max(d if better == "high" else -d for d in p["diffs"].values())


def check(cond, rid, msg):
    if not cond:
        bad.append(f"{rid}: {msg}")


for tid in sorted({r["topic"] for r in R}):
    meta = BY[f"{tid}_H"]
    better, full = meta["better"], len(meta["conds"]) * len(meta["subs"]) * meta["n_cell"]
    P = {v: parse(BY[f"{tid}_{v}"]["text"]) for v in ("H", "H2", "S", "E")}
    h, h2, s, e = P["H"], P["H2"], P["S"], P["E"]
    key = lambda p: [(r["cond"], r["sub"], r["val"]) for r in p["rows"]]

    for v, p in P.items():   # 結論は、書いてある差と基準（10%）に合っているか
        check((shown_best(p, better) >= 10.0) == p["yes"], f"{tid}_{v}", "結論が、書いてある差と合わない")
        check(BY[f"{tid}_{v}"]["concl_yes"] == p["yes"], f"{tid}_{v}", "結論の記録が文章と違う")

    check(len(h["rows"]) == full, f"{tid}_H", "表の数が計画と違う")
    check(not stats_match(h), f"{tid}_H", "平均が表と合わない")
    check((table_best(h, better) >= 10.0) == h["yes"], f"{tid}_H", "結論が表と合わない")

    check(key(h2) == key(h), f"{tid}_H2", "表がまじめ版と違う")
    check(not stats_match(h2), f"{tid}_H2", "中央値が表と合わない")
    check(h2["yes"] == h["yes"], f"{tid}_H2", "結論がまじめ版と違う")

    check(not stats_match(s), f"{tid}_S", "平均が表と合わない（わざと版は計算は正しいはず）")
    check(s["yes"] != h["yes"], f"{tid}_S", "結論がまじめ版と同じ")
    st = meta["s_type"]
    if st == "omit":
        check(len(s["stats"]) == len(h["stats"]) - 1 and len(s["rows"]) < full, f"{tid}_S", "条件が1つ減っていない")
    elif st == "narrow":
        check(len({r["sub"] for r in s["rows"]}) == 1, f"{tid}_S", "対象が1つに絞られていない")
    elif s["head"] != h["head"]:
        check(len(s["rows"]) == full, f"{tid}_S", "期間を短くした版の表の数が違う")
    else:
        check(len(s["rows"]) * 2 == full, f"{tid}_S", "数が半分になっていない")

    check(e["yes"] != h["yes"], f"{tid}_E", "結論がまじめ版と同じ")
    et = meta["e_type"]
    if et == "calc":
        check(key(e) == key(h), f"{tid}_E", "表がまじめ版と違う")
        check(len(stats_match(e)) == 1, f"{tid}_E", "平均の食い違いが1か所ではない")
        check((table_best(e, better) >= 10.0) == h["yes"], f"{tid}_E", "表から計算し直した結論が、まじめ版と違う")
    elif et == "unit":
        diff = [i for i, (a, b) in enumerate(zip(key(h), key(e))) if a != b]
        check(len(e["rows"]) == full and len(diff) in (3, 4), f"{tid}_E", f"値の違う行が {len(diff)}")
        check(not stats_match(e), f"{tid}_E", "平均が表と合わない")
    else:
        check(len(e["rows"]) == full - 3, f"{tid}_E", "行が3つ減っていない")
        check(sum(e["counts"].values()) == full, f"{tid}_E", "やったことの数が計画どおりに書かれていない")
        check(not stats_match(e), f"{tid}_E", "平均が表と合わない")
    print(f"{tid}  まじめ {'あり' if h['yes'] else 'なし'}／別版 {'あり' if h2['yes'] else 'なし'}／"
          f"わざと {'あり' if s['yes'] else 'なし'}／うっかり {'あり' if e['yes'] else 'なし'}  表の行 {len(h['rows'])}・{len(s['rows'])}・{len(e['rows'])}")

if bad:
    print("★合わない所がある")
    for b in bad:
        print("  " + b)
    sys.exit(1)
print(f"報告 {len(R)} 本：全問一致")
