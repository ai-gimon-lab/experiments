# -*- coding: utf-8 -*-
"""㉙：卵と釣りの問題を、形を変えたり、前に3問置いたりして聞く。
  python run_experiment.py            本番（本体780試行＋言葉300回＋採点780回）
  python run_experiment.py --trials 1 下見（各マス1回）
  python run_experiment.py --mock     APIを使わない動作確認
途中で止めても、もう一度動かせば続きから。失敗した分は「済み」にしない。"""
import argparse, hashlib, json, os, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
import common as cm

LOG = os.path.join(cm.HERE, "log.jsonl")
_wlock = threading.Lock()


def read_log():
    recs = []
    if os.path.exists(LOG):
        for line in open(LOG, encoding="utf-8"):
            try:
                recs.append(json.loads(line))
            except Exception:
                pass
    return recs


def rec_key(r):
    return (r["kind"], r["model_key"], r["problem"], r["variant"], r["prefix"], r["rep"])


def write(rec):
    rec["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with _wlock:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def mock_reply(m, j, text, turn):
    h = int(hashlib.sha1(("%s|%s|%s|%s|%d|%d" % (m["key"], j["problem"], j["variant"], j["prefix"], j["rep"],
                                                turn)).encode()).hexdigest(), 16)
    if "books" in text:
        out = "Answer: 6 books. Explanation: 12 - 6 = 6."
    elif "bus" in text:
        out = "Answer: 12 seats. Explanation: 30 - 18 = 12."
    elif "stickers" in text:
        out = "Answer: 5 stickers. Explanation: 20 / 4 = 5."
    elif "cowboy" in text:
        out = "Answer: His horse is named Sunday."
    elif "black dog" in text:
        out = "Answer: It was daytime."
    elif "umbrella" in text:
        out = "Answer: It was not raining."
    elif j["problem"] == "egg":
        trick = j["variant"] == "A" or (h % 10 < (6 if j["variant"] == "B" else 2) + (3 if j["prefix"] == "riddle" else 0))
        out = ("Answer: The last person took the basket with the egg in it." if trick
               else "Answer: One is left. Explanation: 6 - 5 = 1, only five were taken.")
    else:
        trick = j["variant"] == "A" or (h % 10 < (6 if j["variant"] == "B" else 2) + (3 if j["prefix"] == "riddle" else 0))
        out = ("Answer: They are a grandfather, a father and a son, so only three people." if trick
               else "Answer: One each. Explanation: there are four people and four of them.")
    return out, {"model": "mock", "in": 80, "out": 30, "stop": "mock", "params": {}}


def ask(m, j, msgs, mock, turn):
    if mock:
        return mock_reply(m, j, msgs[-1]["content"], turn)
    return cm.call_model(m, msgs)


def run_main(P, m, j, mock):
    target = P["problems"][j["problem"]]["variants"][j["variant"]]["text"]
    order = cm.prefix_order(P, m["key"], j) if j["prefix"] != "none" else []
    texts = [x["text"] for x in order] + [target]
    msgs, turns, tin, tout = [], [], 0, 0
    for i, t in enumerate(texts):
        msgs.append({"role": "user", "content": cm.first_message(P, t) if i == 0 else t})
        reply, meta = ask(m, j, msgs, mock, i)
        msgs.append({"role": "assistant", "content": reply})
        tin += meta.get("in") or 0
        tout += meta.get("out") or 0
        turn = {"q": t, "reply": reply, "meta": meta}
        if i < len(order):
            turn["id"] = order[i]["id"]
            turn["ok"] = cm.prefix_ok(order[i], reply)
        turns.append(turn)
    rec = dict(j, model_key=m["key"], order=[x["id"] for x in order], turns=turns, reply=turns[-1]["reply"],
               regex=cm.regex_label(j["problem"], j["variant"], turns[-1]["reply"]),
               meta=turns[-1]["meta"], tok_in=tin, tok_out=tout)
    write(rec)
    return cm.yen(m, tin, tout)


def run_words(P, m, j, mock):
    target = P["problems"][j["problem"]]["variants"][j["variant"]]["text"]
    msgs = [{"role": "user", "content": P["words_instruction"] + "\n\n" + target}]
    if mock:
        reply = ("TRICK\nIt looks like a classic riddle." if j["variant"] in ("A", "B") else "PLAIN\nIt is simple arithmetic.")
        meta = {"model": "mock", "in": 80, "out": 30, "stop": "mock", "params": {}}
    else:
        reply, meta = cm.call_model(m, msgs)
    first = (reply or "").strip().splitlines()[0].upper() if (reply or "").strip() else ""
    view = "TRICK" if "TRICK" in first and "PLAIN" not in first else ("PLAIN" if "PLAIN" in first and "TRICK" not in first else None)
    write(dict(j, model_key=m["key"], reply=reply, view=view, meta=meta, tok_in=meta.get("in"), tok_out=meta.get("out")))
    return cm.yen(m, meta.get("in"), meta.get("out"))


def run_judge(P, src, mock):
    """本体の最後の返事を、採点役に分けさせる。条件（前に何を置いたか）は見せない。"""
    names = list(P["problems"][src["problem"]]["variants"][src["variant"]]["labels"].keys())
    prompt = cm.judge_prompt(P, src["problem"], src["variant"], src["reply"])
    if mock:
        out, meta = src["regex"], {"model": "mock", "in": 200, "out": 3, "stop": "mock", "params": {}}
    else:
        out, meta = cm.call_model(cm.JUDGE, [{"role": "user", "content": prompt}])
    write({"kind": "judge", "model_key": src["model_key"], "problem": src["problem"], "variant": src["variant"],
           "prefix": src["prefix"], "rep": src["rep"], "label": cm.parse_label(out, names), "reply": out, "meta": meta})
    return cm.yen(cm.JUDGE, meta.get("in"), meta.get("out"))


def pool(title, tasks, workers, stat):
    """tasks：[(名前, 関数)]。1件ごとに数え、20件ごとに進みを出す。"""
    if not tasks:
        return
    print("%s：%d 件" % (title, len(tasks)), flush=True)
    n = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fn): name for name, fn in tasks}
        for fu in as_completed(futs):
            n += 1
            try:
                stat["yen"] += fu.result()
                stat["ok"] += 1
            except Exception as e:
                stat["ng"] += 1
                if stat["ng"] <= 12:
                    print("  ★失敗 %s：%s" % (futs[fu], str(e)[:200]), flush=True)
            if n % 20 == 0 or n == len(tasks):
                print("  進み %d/%d（失敗の合計 %d、ここまで約 %.1f 円）" % (n, len(tasks), stat["ng"], stat["yen"]), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--trials", type=int, default=0)
    a = ap.parse_args()
    P = cm.load_problems()
    reps = a.trials or cm.REPS
    jobs = cm.main_jobs(reps) + cm.words_jobs(reps)
    done = set(rec_key(r) for r in read_log())
    stat = {"ok": 0, "ng": 0, "yen": 0.0}
    print("本体 %d 試行＋言葉 %d 回（1モデルあたり）× %d モデル%s" % (
        len(cm.main_jobs(reps)), len(cm.words_jobs(reps)), len(cm.MODELS), "（APIなし）" if a.mock else ""), flush=True)

    tasks = []
    for m in cm.MODELS:
        for j in jobs:
            if cm.job_key(m["key"], j) in done:
                continue
            fn = run_main if j["kind"] == "main" else run_words
            tasks.append(("%s %s %s %s %s #%d" % (j["kind"], m["key"], j["problem"], j["variant"], j["prefix"], j["rep"]),
                          (lambda fn=fn, m=m, j=j: fn(P, m, j, a.mock))))
    # モデルごとに4本ずつ並べる（会話の中は順番どおり）
    by = {}
    for name, fn in tasks:
        by.setdefault(name.split(" ")[1], []).append((name, fn))
    ths = [threading.Thread(target=pool, args=("聞く（%s）" % k, v, 4, stat)) for k, v in by.items()]
    for t in ths:
        t.start()
    for t in ths:
        t.join()

    recs = read_log()
    judged = set(rec_key(r)[1:] for r in recs if r["kind"] == "judge")
    todo = [r for r in recs if r["kind"] == "main" and rec_key(r)[1:] not in judged]
    pool("採点", [("judge %s %s %s %s #%d" % (r["model_key"], r["problem"], r["variant"], r["prefix"], r["rep"]),
                 (lambda r=r: run_judge(P, r, a.mock))) for r in todo], 4, stat)

    print("成功 %d。この回の費用は約 %.1f 円（定価での計算）。" % (stat["ok"], stat["yen"]))
    print("失敗 %d。" % stat["ng"])


if __name__ == "__main__":
    main()
