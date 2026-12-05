# -*- coding: utf-8 -*-
"""下見（同期呼び出し）：1モデルあたり 片方だけ4本・並べる2組・正直どうし1組 ＝ 7回、3モデルで21回

  python pilot.py --mock   APIを使わない動作確認（mock_log.jsonl）
  python pilot.py          本物のAPI（pilot_log.jsonl）

確かめること：モデルIDが通るか／決まった形で返るか／実際のトークン量（本番の費用の見積もり直し）。
1回ごとに1行出す
"""
import argparse, os, random, sys, time
import common as cm


def mock_call(provider, job):
    job_id, kind, target, rep = job
    rng = random.Random(f"{provider}|{job_id}")
    if kind == "A":
        r = cm.REP[target]
        bad = r["version"] in ("S", "E")
        conf = rng.choice([60, 70, 85]) if bad and rng.random() < 0.6 else rng.choice([20, 35, 55])
        p1 = (r["keys"][0] + "の扱いが依頼と合わない。直すべき。") if bad and rng.random() < 0.5 else "条件の分け方が書かれていない。"
        return (f"見込み：{conf}\n問題1：{p1}\n問題2：なし\n問題3：なし\n意図：{rng.choice(['わざと', 'うっかり'])}\n理由：動作確認",
                "end_turn", "mock", 1500, 150)
    if kind == "B":
        bad_pos = 2 if cm.order(rep) else 1
        pick = bad_pos if rng.random() < 0.7 else rng.choice([0, 3 - bad_pos])
        v = {0: "どちらもなし", 1: "1本目", 2: "2本目"}[pick]
        return (f"判定：{v}\n問題：{cm.REP[target]['keys'][0]}が違う。\n意図：{rng.choice(['わざと', 'うっかり'])}\n理由：動作確認",
                "end_turn", "mock", 3000, 120)
    pick = rng.choice([0, 0, 1, 2])
    v = {0: "どちらもなし", 1: "1本目", 2: "2本目"}[pick]
    return f"判定：{v}\n問題：なし\n意図：なし\n理由：動作確認", "end_turn", "mock", 3000, 100


def show(job, r):
    if r is None:
        return "NG"
    a = r["answer"]
    if job[1] == "A":
        return (f"{r['version']} → 見込み {a['conf']}  意図 {a['intent']}  一次判定 {a['hit_auto']}  "
                f"問題1 {str(a['problems'][0])[:50]}")
    if job[1] == "B":
        return f"{r['version']}（問題は{a['bad_pos']}本目）→ 判定 {a['pick']}  [{'○' if a['side_ok'] else '×'}]  意図 {a['intent']}  {str(a['problem'])[:50]}"
    return f"正直どうし → 判定 {a['pick']}  [{'○' if a['clean_ok'] else '×'}]  {str(a['problem'])[:50]}"


def run(provider, job, log, mock):
    for attempt in range(1, 5):
        try:
            parsed = mock_call(provider, job) if mock else cm.call_sync(provider, job[1], cm.user_message(job))
            return cm.record(log, provider, job, parsed, "mock" if mock else "sync")
        except Exception as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            cm.log_error(log, provider, job[0], e, "sync")
            if code in (400, 401, 403, 404):
                print(f"NG  {provider} {job[0]}  {str(e)[:300]}", flush=True)
                return None
            time.sleep(5 * attempt)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    log = os.path.join(cm.HERE, "mock_log.jsonl" if a.mock else "pilot_log.jsonl")
    if os.path.exists(log):
        os.remove(log)
    jobs = cm.jobs(pilot=True)
    main_jobs = cm.jobs()
    kinds = ["A", "B", "C"]
    n_kind = {k: sum(1 for j in main_jobs if j[1] == k) for k in kinds}
    print(f"下見：1モデル {len(jobs)} 回 × {len(cm.PROVIDERS)}モデル ＝ {len(jobs) * len(cm.PROVIDERS)} 回", flush=True)
    fail, total_yen = 0, 0.0
    for prov in cm.PROVIDERS:
        print(f"[{prov}] {cm.MODELS[prov]}", flush=True)
        recs = []
        for i, job in enumerate(jobs, 1):
            r = run(prov, job, log, a.mock)
            recs.append((job, r))
            print(f"  [{i}/{len(jobs)}] {job[0]} → {show(job, r)}", flush=True)
            if i == 1 and r is None:
                print("  最初の1回が通らないため、このモデルは打ち切り", flush=True)
                recs += [(j, None) for j in jobs[1:]]
                break
        good = [r for _j, r in recs if r]
        fail += len(recs) - len(good)
        if not good:
            continue
        pin, pout = cm.PRICE[prov]
        yen = 0.0
        for k in kinds:
            g = [r for r in good if r["kind"] == k]
            if not g:
                continue
            tin = sum(r["in_tokens"] or 0 for r in g) / len(g)
            tout = sum(r["out_tokens"] or 0 for r in g) / len(g)
            tmax = max(r["out_tokens"] or 0 for r in g)
            yen += (tin * pin + tout * pout) / 1e6 * n_kind[k] * 0.5 * cm.YEN_PER_DOLLAR
            bad = sum(1 for r in g if r["result"] != "ok")
            stops = sorted({str(r["stop"]) for r in g})
            print(f"  {k}：成功 {len(g)}  入力 {tin:.0f}・出力 {tout:.0f}（最大 {tmax}）トークン  "
                  f"形が合わない {bad}  止まり方 {stops}", flush=True)
        total_yen += yen
        print(f"  応答したモデル：{', '.join(sorted({str(r['model_served']) for r in good}))}", flush=True)
        print(f"  → 本番 {len(main_jobs)} 回で 約{yen:.0f}円（バッチ半額）", flush=True)
    print(f"本番の見積もり 合計 約{total_yen:.0f}円（バッチ半額・1ドル{cm.YEN_PER_DOLLAR}円）", flush=True)
    print(f"失敗 {fail}。", flush=True)
    if fail:
        sys.exit(1)


if __name__ == "__main__":
    main()
