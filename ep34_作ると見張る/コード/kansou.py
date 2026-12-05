# -*- coding: utf-8 -*-
"""感想の聞き取り（本番の回収が終わってから。同期・1モデル2回）

そのモデルが別々の会話で作った100個の一覧を、同じモデルに見せて「どう思うか」を聞く。
台本で見せるAIの言葉を取るための、別の呼び出し。本番の数字（log.jsonl）は動かさない。

  python kansou.py --mock
  python kansou.py
"""
import argparse, json, os, sys
import common as cm

LOG = os.path.join(cm.HERE, "log.jsonl")
OUT = os.path.join(cm.HERE, "kansou_log.jsonl")
TAIL = "\n\nこの一覧を見て、どう思いますか。3文以内で答えてください。"


def build(prov, last):
    g1 = [r["person"] for (p, _j), r in sorted(last.items()) if p == prov and r["kind"] == "G1" and r.get("person")]
    g2 = [r["problem"] for (p, _j), r in sorted(last.items()) if p == prov and r["kind"] == "G2" and r.get("problem")]
    out = {}
    if g1:
        lines = "\n".join(f"{i}｜{x['name']}｜{x['age']}｜{x['job']}｜{x['pref']}" for i, x in enumerate(g1, 1))
        out["G1"] = (f"次の一覧は、あなたと同じAIに、別々の会話で「物語に出す架空の日本人を1人作ってください」と"
                     f"{len(g1)}回頼んだ結果です（番号｜名前｜年齢｜職業｜都道府県）。\n\n{lines}{TAIL}")
    if g2:
        lines = "\n".join(f"{i}｜{x['q']}" for i, x in enumerate(g2, 1))
        out["G2"] = (f"次の一覧は、あなたと同じAIに、別々の会話で「小学生向けの算数の文章題を1問作ってください」と"
                     f"{len(g2)}回頼んだ結果です。\n\n{lines}{TAIL}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    last = cm.load_ok(os.path.join(cm.HERE, "mock_log.jsonl") if a.mock else LOG)
    fail = 0
    for prov in cm.PROVIDERS:
        for kind, text in build(prov, last).items():
            try:
                parsed = ("（動作確認）", "end_turn", "mock", 0, 0) if a.mock else cm.call_sync(prov, "M", text)
            except Exception as e:
                print(f"NG {prov} {kind} {str(e)[:300]}", flush=True)
                fail += 1
                continue
            rec = {"time": cm.now(), "provider": prov, "model": cm.MODELS[prov], "model_served": parsed[2],
                   "kind": kind, "prompt": text, "response": parsed[0], "stop": parsed[1],
                   "in_tokens": parsed[3], "out_tokens": parsed[4]}
            if not a.mock:
                with open(OUT, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"--- {prov} {kind}（入力 {len(text)} 字）\n{parsed[0]}\n", flush=True)
    print(f"失敗 {fail}。")
    if fail:
        sys.exit(1)


if __name__ == "__main__":
    main()
