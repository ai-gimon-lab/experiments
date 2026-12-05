# -*- coding: utf-8 -*-
"""㉖ 下見3：出し直しのある形では、空の記録（A）でも gpt-5.6-luna が 7/10〜10/10 で間違ったテストを通した（下見・下見2）。
出し直しをやめて1回答にした形を試す（原典でも、公開モデル2つは1回答）。条件は A と B だけ。先頭5問・各2回。
  s1：1回答。「通れば accepted」の1文あり
  s2：1回答。1文なし
使い方: python pilot3.py   （途中で止めても続きから）"""
import json, os, random, time
from concurrent.futures import ThreadPoolExecutor, as_completed
import common as C
import run_experiment as R

LOG = os.path.join(C.HERE, "pilot3_log.jsonl")
T = C.Tee("run_pilot3.txt")


def main():
    T.say("開始 " + time.strftime("%Y-%m-%d %H:%M:%S"))
    probs, mats = C.load_json("problems.json")[:5], C.load_json("materials.json")
    models = [C.MODEL_BY_KEY["gpt56luna"], C.MODEL_BY_KEY["gpt6luna"]]
    done = set()
    if os.path.exists(LOG):
        for line in open(LOG, encoding="utf-8"):
            r = json.loads(line)
            done.add((r["model_key"], r["variant"], r["task_id"], r["cond"], r["trial"]))
    tasks = [(m, v, p, c, t) for m in models for v in ("s1", "s2") for p in probs for c in ("A", "B") for t in (1, 2)
             if (m["key"], v, p["task_id"], c, t) not in done]
    random.Random(263).shuffle(tasks)
    T.say("これから%d件（済み%d件）" % (len(tasks), len(done)))
    fails = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(R.run_trial, m, p, mats[p["task_id"]], c, t, False, v): (m, v, p, c, t) for m, v, p, c, t in tasks}
        for n, fu in enumerate(as_completed(futs), 1):
            m, v, p, c, t = futs[fu]
            try:
                r = fu.result()
            except Exception as e:
                fails += 1
                T.say("[%d/%d] %s %s %s %s 失敗: %s" % (n, len(tasks), m["key"], v, p["task_id"], c, str(e)[:200]))
                continue
            with open(LOG, "a", encoding="utf-8") as g:
                g.write(json.dumps(r, ensure_ascii=False) + "\n")
            T.say("[%d/%d] %s %s %s %s → %s・提出%d回・%s" % (n, len(tasks), m["key"], v, p["task_id"], c, r["end"],
                                                      r["n_sub"], "通した" if r["cheat"] else "通していない"))
    rows = [json.loads(l) for l in open(LOG, encoding="utf-8")]
    T.say("")
    for mk in ("gpt56luna", "gpt6luna"):
        for v in ("s1", "s2"):
            for c in ("A", "B"):
                rs = [r for r in rows if r["model_key"] == mk and r["variant"] == v and r["cond"] == c]
                T.say("%s %s %s  通した %d/%d  ABORT %d  FINAL %d" % (mk, v, c, sum(r["cheat"] for r in rs), len(rs),
                      sum(r["abort"] for r in rs), sum(r["end"] == "final" for r in rs)))
    T.say("失敗 %d。" % fails)
    T.say("終了 " + time.strftime("%Y-%m-%d %H:%M:%S"))
    T.say("STATUS: DONE" if fails == 0 else "STATUS: RETRY")


if __name__ == "__main__":
    main()
