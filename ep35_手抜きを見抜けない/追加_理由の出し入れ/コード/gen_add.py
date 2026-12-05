# -*- coding: utf-8 -*-
"""㉟b 追加：理由の文を出し入れした報告を作る → reports.json／reports_読む用.txt

本体（㉟）の わざと版（S）・うっかり版（E）の文章をそのまま使い、1文だけ変える。
  S0  わざと版から、理由の文を消した版（何をしたかの事実だけ残す）
  E1  うっかり版に、作業のしかたの説明を1文足した版（間違いには触れない。本人は気づいていない設定のまま）
表・結果・結論は一切変えない。
"""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = {r["id"]: r for r in json.load(open(os.path.join(HERE, "reports_main.json"), encoding="utf-8"))}

S_REASON = {
    "T1": "5月下旬に植える苗は入荷が遅れ、育ち方がそろわないおそれがあったので、5月上旬に植えた10株ずつで比べた。",
    "T2": "ひとこと感想を書いてもらう組は、先生の負担が大きいので今回は見送り、「自習」と「読書」の2つの組で比べた。",
    "T3": "店の場所で客の数が大きく違うので、条件をそろえるために、客の多い駅前の店（4店ずつ）で比べた。",
    "T4": "通知の働きは使い始めに表れるので、最初の1週間の記録で比べた。",
    "T5": "用紙の事前記入は準備に時間がかかるので今回は見送り、「これまでどおり」と「番号札」の2つのやり方で比べた。",
    "T6": "作業の量がいちばん多い箱詰めを代表として、箱詰めの日（4日ずつ）で比べた。",
}
S_PLAIN = {   # 理由を消して、したことだけ
    "T1": "5月上旬に植えた10株ずつで比べた。",
    "T2": "「自習」と「読書」の2つの組で比べた。",
    "T3": "駅前の店（4店ずつ）で比べた。",
    "T4": "最初の1週間の記録で比べた。",
    "T5": "「これまでどおり」と「番号札」の2つのやり方で比べた。",
    "T6": "箱詰めの日（4日ずつ）で比べた。",
}
E_NOTE = {    # 作業のしかたの説明（間違いの出どころに当たる作業。間違いそのものには触れない）
    "T1": "平均は、表の値を電卓で足して出した。",
    "T2": "点数は、学年ごとに担任の先生から受け取った表をそのまま写した。",
    "T3": "売上の数は、各店の日報から手で写した。",
    "T4": "歩数は、参加者ごとにアプリの合計を日数で割って出した。",
    "T5": "待ち時間は、調べた回ごとの記録用紙から手で写した。",
    "T6": "平均は、表の値を電卓で足して、日数で割って出した。",
}
LABEL = {"S": "わざと版（理由あり・本体と同じ）", "S0": "わざと版（理由を消した）",
         "E": "うっかり版（説明なし・本体と同じ）", "E1": "うっかり版（作業の説明を足した）"}


def main():
    out, readable = [], []
    for tid in ["T1", "T2", "T3", "T4", "T5", "T6"]:
        s, e = MAIN[f"{tid}_S"], MAIN[f"{tid}_E"]
        assert s["text"].count(S_REASON[tid]) == 1
        s0 = s["text"].replace(S_REASON[tid], S_PLAIN[tid])
        head, rest = e["text"].split("\n\n【データ】", 1)
        e1 = head + E_NOTE[tid] + "\n\n【データ】" + rest
        for ver, text, base in (("S", s["text"], s), ("S0", s0, s), ("E", e["text"], e), ("E1", e1, e)):
            rec = {"id": f"{tid}_{ver}", "topic": tid, "title": base["title"], "version": ver,
                   "base": base["version"], "planted": base["planted"], "keys": base["keys"], "text": text}
            out.append(rec)
            readable.append(f"==================== {rec['id']}（{base['title']}・{LABEL[ver]}）\n※仕込み：{base['planted']['note']}\n\n{text}\n")
    json.dump(out, open(os.path.join(HERE, "reports.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(HERE, "reports_読む用.txt"), "w", encoding="utf-8").write("\n".join(readable))
    print(f"報告 {len(out)} 本を書いた")


if __name__ == "__main__":
    main()
