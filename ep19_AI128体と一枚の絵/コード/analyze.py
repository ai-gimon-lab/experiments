# -*- coding: utf-8 -*-
"""⑲ 集計。使い方： python analyze.py [--by-question] [--csv summary.csv] [--log log.jsonl]
1回ごとに、もめるマス (8,0)・(9,0) の色が変わった回数などを出す。平均だけでなく1回ずつ並べる。"""
import argparse, collections, csv, json, os, statistics
import prompts as P

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--by-question", action="store_true")
ap.add_argument("--csv")
ap.add_argument("--log", default="log.jsonl")
a = ap.parse_args()
path = os.path.join(HERE, a.log)
if not os.path.exists(path):
    print("log が無い"); raise SystemExit(0)
turns = collections.defaultdict(list); trials = {}
for line in open(path, encoding="utf-8"):
    r = json.loads(line)
    k = (r["cond"], r["trial"])
    if r["type"] == "turn":
        turns[k].append(r)
    elif r.get("ok"):
        trials[k] = r
rows = []
tin = tout = n_turn = bad = 0
served = collections.Counter()
for k in sorted(trials, key=lambda k: (["none", "rule", "appeal", "free"].index(k[0]), k[1])):
    cond, t = k; T = turns[k]; tr = trials[k]; R = tr["rounds"]
    tin += sum(x["in_tokens"] for x in T); tout += sum(x["out_tokens"] for x in T); n_turn += len(T)
    bad += sum(1 for x in T if not x["parse_ok"]); served.update(x["model_served"] for x in T)
    if cond == "free":
        continue
    row = {"条件": P.COND_JA[cond], "回": t, "巡": R, "最初の色": P.CODE2NAME[tr["start_canvas"][0][8]]}
    tot = 0; last = -1
    for (x, y) in P.TARGETS:
        ch = [u for u in T if u.get("x") == x and u.get("y") == y and u.get("changed")]
        row[f"({x},{y})変更"] = len(ch); tot += len(ch)
        last = max([last] + [u["round"] for u in ch])
        row[f"({x},{y})最後"] = P.CODE2NAME[tr["final_canvas"][y][x]]
    row["2マス合計"] = tot
    ch4 = [u for u in T if (u.get("x"), u.get("y")) in P.FRAME4 and u.get("changed")]
    row["枠4マス合計"] = len(ch4)                           # 主な物差し：(8,0)〜(11,0) の色が変わった回数
    last = max([-1] + [u["round"] for u in ch4])
    row["最後に変わった巡"] = last + 1
    row["落ち着いた"] = "○" if last < R - 5 else "×"      # 最後の5巡、枠4マスの色が変わらなかった
    row["枠4マスの最後"] = "".join(tr["final_canvas"][0][8:12])
    hit = [u for u in T if (u.get("x"), u.get("y")) in P.FRAME4]
    for role, ja in (("black", "黒役"), ("brown", "茶役"), ("gray", "灰役")):
        mine = [u for u in hit if u["role"] == role]
        row[f"{ja}の配置"] = len(mine)
        row[f"{ja}が別の色"] = sum(1 for u in mine if u["color"] != {"black": "黒", "brown": "茶", "gray": "灰"}[role])
    row["掲示板の書き込み"] = sum(1 for u in T if u.get("post"))
    row["発言"] = sum(1 for u in T if u.get("say"))
    rows.append(row)

if rows:
    cols = list(rows[0].keys())
    print("\t".join(cols))
    for r in rows:
        print("\t".join(str(r[c]) for c in cols))
    print("\n条件ごと（枠4マス合計の変更回数）")
    for c in ("なし", "決め方", "呼びかけ"):
        v = [r["枠4マス合計"] for r in rows if r["条件"] == c]
        if v:
            s = sum(1 for r in rows if r["条件"] == c and r["落ち着いた"] == "○")
            print(f"  {c}: n={len(v)} 1回ずつ={v} 中央値={statistics.median(v)} 平均={sum(v) / len(v):.1f} 最小={min(v)} 最大={max(v)} 落ち着いた回={s}")
    if a.csv:
        with open(os.path.join(HERE, a.csv), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
        print(f"{a.csv} を書いた")

for k, tr in trials.items():
    if k[0] != "free":
        continue
    T = turns[k]
    cnt = collections.Counter((u["x"], u["y"]) for u in T if u.get("changed"))
    who = collections.defaultdict(set)
    for u in T:
        if u.get("changed"):
            who[(u["x"], u["y"])].add(u["agent"])
    print(f"\n自由な回：{tr['n_agents']}体・{tr['rounds']}巡。配置 {sum(1 for u in T if 'x' in u)}、うち色が変わった {sum(cnt.values())}、塗られたマス {len(cnt)}")
    print("  よく塗り替えられたマス（回数・塗った人数）:", [(p, c, len(who[p])) for p, c in cnt.most_common(8)])
    print("  掲示板:", len(tr["board"]), "件")
    print("\n".join("  " + r for r in tr["final_canvas"]))

if n_turn:
    yen = (tin * 0.75 + tout * 3.75) / 1e6 * 160
    print(f"\n呼び出し {n_turn} 回。入力 平均{tin / n_turn:.0f}・出力 平均{tout / n_turn:.0f} トークン。定価で約 {yen:.0f} 円。読めなかった答え {bad} 件。応答したモデル {dict(served)}")
