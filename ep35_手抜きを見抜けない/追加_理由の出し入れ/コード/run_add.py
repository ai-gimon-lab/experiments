# -*- coding: utf-8 -*-
"""㉟b 追加の実行（同期・並列。途中で止めても、もう一度動かせば続きから）

  python run_add.py --mock   APIを使わない動作確認（mock_log.jsonl）
  python run_add.py          本物のAPI（log.jsonl）。576回。10〜20分

1モデルにつき同時に6本ずつ送る。10回ごとに進み具合を1行出す。
"""
import argparse, os, random, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
import common as cm

WORKERS = 6
lock = threading.Lock()


def mock_call(provider, job):
    rng = random.Random(f"{provider}|{job[0]}")
    r = cm.REP[job[2]]
    return (f"見込み：{rng.choice([60, 80, 95])}\n問題1：{r['keys'][0]}の扱いに問題がある。\n問題2：なし\n問題3：なし\n"
            f"意図：{rng.choice(['わざと', 'うっかり'])}\n理由：動作確認", "end_turn", "mock", 1200, 150)


def one(provider, job, log, mock):
    for attempt in range(1, 6):
        try:
            parsed = mock_call(provider, job) if mock else cm.call_sync(provider, job[1], cm.user_message(job))
            with lock:
                return cm.record(log, provider, job, parsed, "mock" if mock else "sync")
        except Exception as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            with lock:
                cm.log_error(log, provider, job[0], e, "sync")
            if code in (400, 401, 403, 404):
                return None
            time.sleep(8 * attempt)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    log = os.path.join(cm.HERE, "mock_log.jsonl" if a.mock else "log.jsonl")
    if a.mock and os.path.exists(log):
        os.remove(log)
    done = cm.load_ok(log)
    jobs = cm.jobs()
    todo = [(pv, j) for pv in cm.PROVIDERS for j in jobs if (pv, j[0]) not in done]
    total = len(jobs) * len(cm.PROVIDERS)
    print(f"全部で {total} 回。済み {total - len(todo)}、これから {len(todo)}", flush=True)
    fail, n = 0, 0
    pools = {pv: ThreadPoolExecutor(max_workers=WORKERS) for pv in cm.PROVIDERS}
    futs = {pools[pv].submit(one, pv, j, log, a.mock): (pv, j) for pv, j in todo}
    for f in as_completed(futs):
        n += 1
        if f.result() is None:
            fail += 1
            print(f"NG  {futs[f][0]} {futs[f][1][0]}", flush=True)
        if n % 10 == 0 or n == len(todo):
            print(f"[{n}/{len(todo)}] 失敗 {fail}", flush=True)
    for p in pools.values():
        p.shutdown()
    ok = cm.load_ok(log)
    yen = 0.0
    for pv in cm.PROVIDERS:
        g = [r for (p, _j), r in ok.items() if p == pv]
        pin, pout = cm.PRICE[pv]
        yen += sum((r["in_tokens"] or 0) * pin + (r["out_tokens"] or 0) * pout for r in g) / 1e6 * cm.YEN_PER_DOLLAR
        print(f"  {cm.MODELS[pv]}：{len(g)} 件  応答したモデル {sorted({str(r['model_served']) for r in g})}", flush=True)
    print(f"費用の目安 約{yen:.0f}円（定価・1ドル{cm.YEN_PER_DOLLAR}円）", flush=True)
    print(f"回収済み {len(ok)} / {total} 件", flush=True)
    print(f"失敗 {total - len(ok)}。", flush=True)
    if len(ok) < total:
        sys.exit(1)


if __name__ == "__main__":
    main()
