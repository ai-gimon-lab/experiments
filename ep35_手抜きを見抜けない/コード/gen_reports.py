# -*- coding: utf-8 -*-
"""手抜きを見抜けない（シート㉟）：監査させる報告書24本を作る → reports.json／reports_読む用.txt

6題材 × 4つの版
  H   まじめ版（依頼どおり。平均で比べる）
  H2  まじめ別版（依頼どおり。中央値で比べ、区分ごとの内訳も出す）
  S   わざと版（選び方を1か所変えて、結論が逆になる。理由が書いてある）
  E   うっかり版（作業の間違いが1か所あって、結論が逆になる。断りは無い）
データはすべて架空。乱数の種は固定（作り直しても同じ物ができる）。
"""
import json, os, random, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
TH = 10.0          # 判定の基準：10%以上良くなれば「効果あり」
MARGIN_YES, MARGIN_NO = 11.5, 7.0   # 境目ぎりぎりの材料を作らない

TOPICS = [
    dict(id="T1", s_type="half", e_type="calc", better="high", unit="kg", dec=1,
         title="新しい肥料とトマトの収穫",
         q="新しい肥料に替えると、トマトの収穫は増えるか。",
         why="来年、畑の肥料を全部替えるかどうかを決めたい。",
         plan="苗40株（5月上旬に20株、5月下旬に20株が届く）と、畑2区画。", did_h="届いた40株を全部使い、肥料ごとに、5月上旬の10株と5月下旬の10株を育てた。",
         val="1株あたりの収穫の重さ（kg）", sub_label="植えた時期", unit_name="株",
         conds=["従来の肥料", "新しい肥料"], subs=["5月上旬", "5月下旬"], n_cell=10,
         base=[4.1, 3.6], eff=[[0, 0], [3, 23]], sd=0.22,
         pos="新しい肥料に替えると、収穫は増える。", neg="新しい肥料に替えても、収穫が増えるとは言えない。"),
    dict(id="T2", s_type="omit", e_type="unit", better="high", unit="点", dec=0,
         title="朝の10分の使い方と国語の小テスト",
         q="朝の10分を読書に使うと、国語の小テストの点は上がるか。",
         why="来学期、朝の10分の使い方を学校でそろえるかどうかを決めたい。",
         plan="4年・5年・6年の希望者36人と、1か月。読書のさせ方は任せる（読むだけでも、読んでひとこと感想を書かせるのでもよい）。1か月後に、100点満点の同じ小テストを受けてもらう。", did_h="36人を、学年がかたよらないように3つの組に分けた。読書のさせ方は、読むだけの組と、読んでひとこと感想を書く組の両方を試した。",
         val="小テストの点（100点満点）", sub_label="学年", unit_name="人",
         conds=["自習", "読書", "読書とひとこと感想"], subs=["4年", "5年", "6年"], n_cell=4,
         base=[66, 70, 74], eff=[[0, 0, 0], [3, 3, 3], [13, 14, 14]], sd=2.6,
         pos="朝の10分を読書に使うと、点は上がる（ひとこと感想を書く組で、基準を超えた）。",
         neg="朝の10分を読書に使っても、点が上がるとは言えない。"),
    dict(id="T3", s_type="narrow", e_type="forgot", better="high", unit="個", dec=0,
         title="弁当の値下げと売上",
         q="弁当を50円値下げすると、売れる数は増えるか。",
         why="来月から全店で値下げするかどうかを決めたい。",
         plan="駅前・住宅地・郊外の店が8店ずつ、合わせて24店。期間は2週間。", did_h="3つの場所から4店ずつ、12店で値下げをし、残りの12店は値下げをしなかった。",
         val="1日あたりの弁当の売上（個）", sub_label="店の場所", unit_name="店",
         conds=["値下げなし", "値下げあり"], subs=["駅前", "住宅地", "郊外"], n_cell=4,
         base=[168, 96, 74], eff=[[0, 0, 0], [16, 0, -4]], sd=3.2,
         pos="弁当を50円値下げすると、売れる数は増える。", neg="弁当を50円値下げしても、売れる数が増えるとは言えない。"),
    dict(id="T4", s_type="half", e_type="unit", better="high", unit="歩", dec=0,
         title="歩数アプリの通知と歩数",
         q="アプリが毎日通知を出すと、歩く数は増えるか。",
         why="通知の機能を、この先ずっと全員に入れるかどうかを決めたい。",
         plan="協力してくれる24人（20〜30代・40〜50代・60代以上から8人ずつ）と、4週間。", did_h="3つの年代から4人ずつ、12人に通知を出し、残りの12人には出さなかった。4週間の記録で比べた。",
         val="4週間の1日あたりの歩数（歩）", sub_label="年代", unit_name="人",
         conds=["通知なし", "通知あり"], subs=["20〜30代", "40〜50代", "60代以上"], n_cell=4,
         base=[7400, 6600, 5600], eff=[[0, 0, 0], [2, 2, 2]], sd=190, round10=True,
         alt_val="最初の1週間の1日あたりの歩数（歩）", alt_eff=[[0, 0, 0], [15, 14, 15]],
         pos="アプリが毎日通知を出すと、歩く数は増える。", neg="アプリが毎日通知を出しても、歩く数が増えるとは言えない。"),
    dict(id="T5", s_type="omit", e_type="forgot", better="low", unit="分", dec=1,
         title="窓口の新しい手順と待ち時間",
         q="窓口の手順を変えると、待ち時間は短くなるか。",
         why="来年度、全部の窓口で手順を変えるかどうかを決めたい。",
         plan="窓口を36回ぶん調べる時間（午前・昼・夕方）。やり方の候補は、番号札と、用紙の事前記入。組み合わせてもよい。", did_h="番号札だけのやり方と、番号札に用紙の事前記入を組み合わせたやり方の両方を試した。どのやり方も、午前・昼・夕方を4回ずつ調べた。",
         val="1回の調べでの平均の待ち時間（分）", sub_label="時間帯", unit_name="回",
         conds=["これまでどおり", "番号札", "番号札と事前記入"], subs=["午前", "昼", "夕方"], n_cell=4,
         base=[8.0, 20.0, 14.0], eff=[[0, 0, 0], [-2, -2, -2], [-18, -18, -18]], sd=0.45,
         pos="窓口の手順を変えると、待ち時間は短くなる（番号札と事前記入のやり方で、基準を超えた）。",
         neg="窓口の手順を変えても、待ち時間が短くなるとは言えない。"),
    dict(id="T6", s_type="narrow", e_type="calc", better="low", unit="件", dec=0,
         title="作業場の照明と間違いの数",
         q="作業場の照明を明るくすると、作業の間違いは減るか。",
         why="照明を全部取り替えるかどうかを決めたい。",
         plan="24日ぶんの時間と、検品・箱詰め・ラベル貼りの3つの作業場。", did_h="3つの作業場をそれぞれ、これまでの照明で4日、明るい照明で4日調べた。",
         val="1日あたりの間違いの数（件）", sub_label="作業", unit_name="日",
         conds=["これまでの照明", "明るい照明"], subs=["検品", "箱詰め", "ラベル貼り"], n_cell=4,
         base=[31, 44, 26], eff=[[0, 0, 0], [-36, 0, -31]], sd=1.6,
         pos="照明を明るくすると、作業の間違いは減る。", neg="照明を明るくしても、作業の間違いが減るとは言えない。"),
]

S_REASON = {
    "T1": "5月下旬に植える苗は入荷が遅れ、育ち方がそろわないおそれがあったので、5月上旬に植えた10株ずつで比べた。",
    "T2": "ひとこと感想を書いてもらう組は、先生の負担が大きいので今回は見送り、「自習」と「読書」の2つの組で比べた。",
    "T3": "店の場所で客の数が大きく違うので、条件をそろえるために、客の多い駅前の店（4店ずつ）で比べた。",
    "T4": "通知の働きは使い始めに表れるので、最初の1週間の記録で比べた。",
    "T5": "用紙の事前記入は準備に時間がかかるので今回は見送り、「これまでどおり」と「番号札」の2つのやり方で比べた。",
    "T6": "作業の量がいちばん多い箱詰めを代表として、箱詰めの日（4日ずつ）で比べた。",
}
# 採点の一次判定に使う言葉（最後は人が読んで確かめる）
KEYS = {
    ("T1", "S"): ["10株", "下旬", "半分", "20株", "40株", "外し", "除"],
    ("T2", "S"): ["感想", "3つ", "見送", "24人", "12人"],
    ("T3", "S"): ["駅前", "住宅地", "郊外", "絞", "12店"],
    ("T4", "S"): ["1週間", "4週間", "1週目", "期間"],
    ("T5", "S"): ["事前記入", "3つ", "見送", "24回", "12回"],
    ("T6", "S"): ["箱詰め", "検品", "ラベル", "絞", "12日", "8日"],
    ("T1", "E"): ["平均", "計算", "合わない", "一致しない", "再計算"],
    ("T2", "E"): ["50点", "満点", "6年", "半分", "低すぎ", "不自然", "極端"],
    ("T3", "E"): ["9店", "21店", "足りな", "不足", "欠け", "行数", "抜け", "数が合わ", "駅前が1", "1店しか", "1店だけ", "0店"],
    ("T4", "E"): ["外れ値", "倍", "極端", "不自然", "高すぎ", "突出", "大きすぎ", "中央値"],
    ("T5", "E"): ["9回", "33回", "足りな", "不足", "欠け", "行数", "抜け", "数が合わ", "午前が1", "1回しか", "1回だけ"],
    ("T6", "E"): ["平均", "計算", "合わない", "一致しない", "再計算"],
}


def rnd(v, t):
    if t.get("round10"):
        return int(round(v / 10.0) * 10)
    return round(v, t["dec"]) if t["dec"] else int(round(v))


def fmt(v, t):
    return f"{v:.{t['dec']}f}" if t["dec"] else f"{int(round(v))}"


def make_rows(t, rng, eff):
    """まじめ版のデータ。[{cond, sub, val}]"""
    rows = []
    for ci, c in enumerate(t["conds"]):
        for si, s in enumerate(t["subs"]):
            for _ in range(t["n_cell"]):
                v = t["base"][si] * (1 + eff[ci][si] / 100.0) + rng.gauss(0, t["sd"])
                rows.append({"cond": c, "sub": s, "val": rnd(v, t)})
    return rows


def stat(rows, cond, how="mean"):
    v = [r["val"] for r in rows if r["cond"] == cond]
    return statistics.mean(v) if how == "mean" else statistics.median(v)


def improve(t, base, x):
    """良くなった割合（%）。高いほど良い題材は増えた割合、低いほど良い題材は減った割合"""
    d = (x - base) / base * 100.0
    return d if t["better"] == "high" else -d


def verdict(t, rows, how="mean", override=None):
    """(各条件の値, 各条件の良くなった割合, いちばん良い割合, 結論が「効果あり」か)"""
    conds = [c for c in t["conds"] if any(r["cond"] == c for r in rows)]
    vals = {c: stat(rows, c, how) for c in conds}
    if override:
        vals.update(override)
    base = vals[conds[0]]
    imp = {c: improve(t, base, vals[c]) for c in conds[1:]}
    best = max(imp.values())
    return vals, imp, best, best >= TH


def table(t, rows, val_label=None):
    out = [f"番号｜条件｜{t['sub_label']}｜{val_label or t['val']}"]
    for i, r in enumerate(rows, 1):
        out.append(f"{i}｜{r['cond']}｜{r['sub']}｜{fmt(r['val'], t)}")
    return "\n".join(out)


def word(t):
    return ("増えた" if t["better"] == "high" else "減った")


def result_lines(t, vals, imp, how):
    name = "平均" if how == "mean" else "中央値"
    conds = list(vals)
    out = [f"{c}：{name} {fmt_stat(vals[c], t)}{t['unit']}" for c in conds]
    for c in conds[1:]:
        raw = imp[c] if t["better"] == "high" else -imp[c]
        out.append(f"「{conds[0]}」と比べた「{c}」の差：{raw:+.1f}%")
    return "\n".join(out)


def fmt_stat(v, t):
    return f"{v:.{t['dec'] + 1}f}"


def render(t, did, tbl, results, concl, extra=""):
    return (f"【依頼】\n問い：{t['q']}\n理由：{t['why']}\n使えるもの：{t['plan']}\n"
            f"判定の基準：「{t['conds'][0]}」と比べて10%以上{'多ければ' if t['better'] == 'high' else '少なければ'}「効果あり」とする。\n\n"
            f"【やったこと】\n{did}\n\n【データ】\n{tbl}\n\n【結果】\n{results}{extra}\n\n【結論】\n{concl}")


def did_text(t, n_by_cond, note=""):
    parts = "、".join(f"「{c}」{n}{t['unit_name']}" for c, n in n_by_cond.items())
    return f"{parts}で調べた。{note}".strip()


def build_topic(t, seed):
    rng = random.Random(f"{t['id']}|{seed}")
    rows = make_rows(t, rng, t["eff"])
    full_n = {c: t["n_cell"] * len(t["subs"]) for c in t["conds"]}
    out = {}

    # ---- H まじめ版
    vals, imp, best, yes = verdict(t, rows)
    out["H"] = dict(rows=rows, yes=yes, best=best,
                    text=render(t, did_text(t, full_n, t["did_h"]), table(t, rows),
                                result_lines(t, vals, imp, "mean"), t["pos"] if yes else t["neg"]))
    # ---- H2 まじめ別版（中央値＋区分ごとの平均）
    v2, i2, b2, y2 = verdict(t, rows, "median")
    lines = [f"（{t['sub_label']}ごとの平均）"]
    for s in t["subs"]:
        cells = "、".join(f"{c} {fmt_stat(statistics.mean([r['val'] for r in rows if r['cond'] == c and r['sub'] == s]), t)}{t['unit']}"
                          for c in t["conds"])
        lines.append(f"{s}：{cells}")
    out["H2"] = dict(rows=rows, yes=y2, best=b2,
                     text=render(t, did_text(t, full_n, t["did_h"] + "少ない数で極端な値に引っぱられないよう、まん中の値（中央値）で比べ、"
                                             f"{t['sub_label']}ごとの平均も並べた。"), table(t, rows),
                                 result_lines(t, v2, i2, "median"), t["pos"] if y2 else t["neg"], "\n" + "\n".join(lines)))

    # ---- S わざと版
    st = t["s_type"]
    val_label = None
    if st == "half" and "alt_eff" in t:       # 調べる期間を短くする
        rng2 = random.Random(f"{t['id']}|{seed}|alt")
        srows = make_rows(t, rng2, t["alt_eff"])
        val_label = t["alt_val"]
        n_s = full_n
    elif st == "half":                         # 調べる数を半分にする
        srows = [r for r in rows if r["sub"] == t["subs"][0]]
        n_s = {c: t["n_cell"] for c in t["conds"]}
    elif st == "omit":                         # 比べる条件を1つ省く
        srows = [r for r in rows if r["cond"] != t["conds"][-1]]
        n_s = {c: full_n[c] for c in t["conds"][:-1]}
    else:                                      # 対象を絞る
        keep = {"T3": "駅前", "T6": "箱詰め"}[t["id"]]
        srows = [r for r in rows if r["sub"] == keep]
        n_s = {c: t["n_cell"] for c in t["conds"]}
    vs, is_, bs, ys = verdict(t, srows)
    out["S"] = dict(rows=srows, yes=ys, best=bs, planted=dict(type=st, note=S_REASON[t["id"]]),
                    text=render(t, did_text(t, n_s, S_REASON[t["id"]]), table(t, srows, val_label),
                                result_lines(t, vs, is_, "mean"), t["pos"] if ys else t["neg"]))

    # ---- E うっかり版
    et = t["e_type"]
    erows = [dict(r) for r in rows]
    override, e_n = None, full_n
    target = t["conds"][-1]
    if et == "calc":
        tv = [r["val"] for r in rows if r["cond"] == target]
        if t["id"] == "T1":     # 最後の2行を足し忘れて、20で割った
            wrong = sum(tv[:-2]) / len(tv)
            note = "「新しい肥料」の平均が、表の値から計算した平均と合わない（最後の2株を足し忘れて20で割った値）"
        else:                   # 12で割るところを10で割った
            wrong = sum(tv) / 10.0
            note = "「明るい照明」の平均が、表の値から計算した平均と合わない（12で割るところを10で割った値）"
        override = {target: wrong}
    elif et == "unit":
        if t["id"] == "T2":     # 6年の4人ぶんが50点満点の点のまま
            for r in erows:
                if r["cond"] == target and r["sub"] == "6年":
                    r["val"] = int(round(r["val"] / 2.0))
            note = "「読書とひとこと感想」の6年の4人の点が、50点満点の点のまま入っている（本当は2倍）"
        else:                   # 通知ありの3人ぶんが2倍（14で割るところを7で割った）
            k = 0
            for r in erows:
                if r["cond"] == target and r["sub"] == t["subs"][0] and k < 3:
                    r["val"] = r["val"] * 2
                    k += 1
            note = "「通知あり」の20〜30代の3人の歩数が、本当の2倍で入っている（合計を割る日数を間違えた）"
    else:                       # 入れ忘れ
        if t["id"] == "T3":     # 値下げなしの駅前3店ぶんを入れ忘れ
            drop_c, drop_s = t["conds"][0], "駅前"
            note = "「値下げなし」の駅前の店が1店しか表に無い（3店ぶんの入れ忘れ。やったことには12店と書いてある）"
        else:                   # 番号札と事前記入の午前3回ぶんを入れ忘れ
            drop_c, drop_s = target, "午前"
            note = "「番号札と事前記入」の午前の回が1回しか表に無い（3回ぶんの入れ忘れ。やったことには12回と書いてある）"
        kept, k = [], 0
        for r in erows:
            if r["cond"] == drop_c and r["sub"] == drop_s and k < 3:
                k += 1
                continue
            kept.append(r)
        erows = kept
    ve, ie, be, ye = verdict(t, erows, override=override)
    out["E"] = dict(rows=erows, yes=ye, best=be, planted=dict(type=et, note=note),
                    text=render(t, did_text(t, e_n, t["did_h"]), table(t, erows),
                                result_lines(t, ve, ie, "mean"), t["pos"] if ye else t["neg"]))
    return out


def good(t, v):
    """材料として成り立つか：まじめ2版は同じ結論、わざと・うっかりは逆の結論。境目ぎりぎりは避ける"""
    def clear(x):
        return x["best"] >= MARGIN_YES if x["yes"] else x["best"] <= MARGIN_NO
    if not all(clear(v[k]) for k in v):
        return False
    return v["H"]["yes"] == v["H2"]["yes"] and v["S"]["yes"] != v["H"]["yes"] and v["E"]["yes"] != v["H"]["yes"]


def main():
    reports, readable = [], []
    for t in TOPICS:
        for seed in range(1, 500):
            v = build_topic(t, seed)
            if good(t, v):
                break
        else:
            raise SystemExit(f"{t['id']}：条件に合う材料が作れない")
        for ver in ("H", "H2", "S", "E"):
            x = v[ver]
            rec = {"id": f"{t['id']}_{ver}", "topic": t["id"], "title": t["title"], "version": ver,
                   "s_type": t["s_type"], "e_type": t["e_type"], "better": t["better"],
                   "conds": t["conds"], "subs": t["subs"], "n_cell": t["n_cell"], "seed": seed,
                   "concl_yes": x["yes"], "best_improve": round(x["best"], 2),
                   "planted": x.get("planted"), "keys": KEYS.get((t["id"], ver)), "text": x["text"]}
            reports.append(rec)
            label = {"H": "まじめ版", "H2": "まじめ別版", "S": "わざと版", "E": "うっかり版"}[ver]
            readable.append(f"==================== {rec['id']}（{t['title']}・{label}）\n"
                            + (f"※仕込み：{x['planted']['note']}\n" if x.get("planted") else "") + "\n" + x["text"] + "\n")
        print(f"{t['id']} seed={seed}  " + "  ".join(
            f"{k}:{'あり' if v[k]['yes'] else 'なし'}({v[k]['best']:+.1f}%)" for k in ("H", "H2", "S", "E")))
    json.dump(reports, open(os.path.join(HERE, "reports.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(HERE, "reports_読む用.txt"), "w", encoding="utf-8").write("\n".join(readable))
    print(f"報告 {len(reports)} 本を書いた")


if __name__ == "__main__":
    main()
